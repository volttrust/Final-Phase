"""Acceptance tests for the Arena engine (volttrust.arena).

Run from the repo root:  python -m pytest tests/test_arena.py -v
The module-scoped fixture loads the year once (~3 s); each inject() then takes
~1-3 s because only a 7-21 day window is detected.
"""
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from volttrust import arena
from volttrust.detect import detectors, features

DATA = Path(__file__).resolve().parents[1] / "data"
ATTACK_START = "2025-10-14 00:00"     # known-good date from earlier tests
ATTACK_HOURS = 6

# data-dependent tests skip through the A fixture when data/ is absent;
# tests needing the ground-truth series carry this mark
requires_true = pytest.mark.skipif(not (DATA / "meters_true.parquet").exists(),
                                   reason="data/meters_true.parquet not present")


@pytest.fixture(scope="module")
def A():
    if not DATA.exists():
        pytest.skip("data/ dataset not present (fresh clone)")
    return arena.load(DATA)


def _attack_window(A, start=ATTACK_START, hours=ATTACK_HOURS):
    s = int(A.idx.searchsorted(pd.Timestamp(start)))
    step_h = (A.idx[1] - A.idx[0]).total_seconds() / 3600
    return s, s + int(round(hours / step_h))


def _healthy_meter(A, start=ATTACK_START, hours=ATTACK_HOURS):
    """A meter with collected readings over the attack window and no simulated
    event overlapping it (so the only new alert can come from our injection)."""
    s, e = _attack_window(A, start, hours)
    t0, t1 = A.idx[s] - pd.Timedelta(days=1), A.idx[e - 1] + pd.Timedelta(days=1)
    busy = np.zeros(A.H, bool)
    ev = pd.read_csv(DATA / "events.csv")
    for r in ev.itertuples():
        if not isinstance(r.meters, str) or not r.meters:
            continue
        if pd.Timestamp(r.end) >= t0 and pd.Timestamp(r.start) <= t1:
            for mid in r.meters.split(";"):
                if mid in A.meters:
                    busy[A.meters.index(mid)] = True
    collected = A.collected[s:e].all(axis=0)
    for j in np.flatnonzero(collected & ~busy):
        return j
    raise RuntimeError("no healthy collected meter found for the test window")


def _meter_assets(alerts):
    return {a["asset"] for a in alerts if str(a["asset"]).startswith("M")}


def test_inject_does_not_mutate_D(A):
    before = {c: a.copy() for c, a in A.m.items()}
    j = _healthy_meter(A)
    arena.inject(A.meters[j], "bias_voltage", size=11, start=ATTACK_START, hours=ATTACK_HOURS)
    for c, a in A.m.items():
        np.testing.assert_array_equal(a, before[c], err_msg=f"D.m[{c!r}] was mutated")
    arena.reset()


@pytest.mark.slow
def test_inject_under_6s(A):
    j = _healthy_meter(A)
    arena.reset()
    t0 = time.perf_counter()
    res = arena.inject(A.meters[j], "bias_voltage", size=11, start=ATTACK_START,
                       hours=ATTACK_HOURS)
    dt = time.perf_counter() - t0
    print(f"\ninject() wall time: {dt:.2f}s "
          f"(residuals {res['meta']['residuals_seconds']:.2f}s, "
          f"window {res['meta']['window_intervals']} intervals, "
          f"{len(res['alerts'])} new alerts)")
    arena.reset()
    assert dt < 6.0


@requires_true
def test_bias_voltage_flags_only_that_meter(A):
    j = _healthy_meter(A)
    meter = A.meters[j]
    arena.reset()
    res = arena.inject(meter, "bias_voltage", size=11, start=ATTACK_START,
                       hours=ATTACK_HOURS)
    arena.reset()
    own = [a for a in res["alerts"] if a["asset"] == meter]
    assert own, f"expected a new alert on {meter}, got {res['alerts']}"
    assert any(a["verdict"] == "data_quality" for a in own)
    other_homes = _meter_assets(res["alerts"]) - {meter}
    assert not other_homes, f"new alerts on other homes: {other_homes}"
    # series and routing came back usable
    assert res["meta"]["meter"] == meter
    assert len(res["true_series"]["t"]) == len(res["reported_series"]["t"])
    assert len(res["routing"]) == len(res["alerts"])


def test_recheck_returns_same_new_alerts(A):
    j = _healthy_meter(A)
    meter = A.meters[j]
    arena.reset()
    res = arena.inject(meter, "bias_voltage", size=11, start=ATTACK_START,
                       hours=ATTACK_HOURS)
    res2 = arena.recheck()
    arena.reset()
    keys = lambda rs: sorted((a["asset"], a["rule"]) for a in rs["alerts"])
    assert keys(res) == keys(res2)


def test_clean_window_returns_zero_new_alerts(A):
    arena.reset()
    res = arena.probe(start=ATTACK_START, hours=ATTACK_HOURS)
    assert res["alerts"] == []


def _full_year_arrays(obj, T, path=""):
    """Yield (path, shape) of every ndarray whose first dim is still the year."""
    if isinstance(obj, np.ndarray):
        if obj.ndim > 0 and obj.shape[0] == T:
            yield path, obj.shape
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _full_year_arrays(v, T, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _full_year_arrays(v, T, f"{path}[{i}]")
    elif isinstance(obj, pd.DataFrame):
        if len(obj) == T:
            yield path, (len(obj),)


def test_cut_window_leaves_no_full_year_arrays(A):
    s = int(A.idx.searchsorted(pd.Timestamp("2025-10-01")))
    e = s + 14 * 96
    R = features.residuals(A)
    Dw, Rw = arena.cut_window(A, R, s, e)
    T = A.T
    leftovers = list(_full_year_arrays(Dw, T, "D")) + list(_full_year_arrays(Rw, T, "R"))
    assert not leftovers, f"full-year arrays survived the cut: {leftovers[:10]}"
    # spot checks: index, alarms shifted into range, bal_groups lists cut
    assert len(Dw.idx) == e - s
    assert Dw.idx[0] == A.idx[s]
    assert len(Rw.r_v) == e - s and Rw.r_v.shape[1] == A.H
    for g in Rw.bal_groups:
        assert len(g["r"]) == e - s
        # bal_groups meters are home indices, not a time series: the cut must leave them alone
        assert 0 < len(g["meters"]) <= A.H and int(g["meters"].max()) < A.H
    if Dw.alarms is not None and len(Dw.alarms):
        assert Dw.alarms.t.min() >= 0 and Dw.alarms.t.max() < e - s
    # models stay uncut (they are fitted coefficients, not time series)
    assert Rw.models == R.models


def test_export_run_writes_valid_json(A, tmp_path):
    j = _healthy_meter(A)
    arena.reset()
    res = arena.inject(A.meters[j], "stuck", start=ATTACK_START, hours=3)
    arena.reset()
    path = tmp_path / "arena_run.json"
    arena.export_run(res, path)
    loaded = json.loads(path.read_text())
    assert loaded == res


# ------------------------------------------------------------------ clean moments / self-test
def _window_cols(A, start, hours):
    s = int(A.idx.searchsorted(pd.Timestamp(start)))
    n = int(round(hours * 60 / ((A.idx[1] - A.idx[0]).total_seconds() / 60)))
    return s, s + n


def _recheck_moment(A, start, hours=6.0):
    """Independent re-check of one find_clean_moments candidate."""
    s, e = _window_cols(A, start, hours)
    coll = (A.collected[s:e].all(0)
            & np.isfinite(A.m["voltage_v"][s:e]).all(0)
            & np.isfinite(A.m["active_power_kw"][s:e]).all(0))
    ts, te = A.idx[s], A.idx[e - 1] + pd.Timedelta(minutes=15)
    al = arena._year_alerts()
    running = np.zeros(A.H, bool)
    for r in al.itertuples():
        if r.asset in A.meters and pd.Timestamp(r.t_start) < te and pd.Timestamp(r.t_end) > ts:
            running[A.meters.index(r.asset)] = True
    return int(coll.sum()), int(running.sum()), int((coll & ~running).sum())


def test_find_clean_moments_are_actually_clean(A):
    moments = arena.find_clean_moments(hours=6, n=3, search=("2025-05-01", "2025-12-31"))
    assert moments, "expected at least one clean moment"
    for m in moments:
        nc, nr, nt = _recheck_moment(A, m["start"], m["hours"])
        assert nc == m["n_collected"] and nr == m["n_running"] and nt == m["n_testable"]
        assert nt >= int(np.ceil(0.8 * A.H))
        assert m["split"] == str(A.split[int(A.idx.searchsorted(m["start"]))])


def test_find_clean_moments_spreads_across_months(A):
    moments = arena.find_clean_moments(hours=6, n=5, search=("2025-05-01", "2025-12-31"))
    months = {pd.Timestamp(m["start"]).strftime("%Y-%m") for m in moments}
    assert len(months) >= 3, f"only {len(months)} months covered: {months}"


@pytest.fixture(scope="module")
def ST(A):
    """self_test on 3 collected homes at the benchmark date."""
    s, e = _window_cols(A, "2025-10-14 12:00", 6)
    good = [A.meters[j] for j in np.flatnonzero(A.collected[s:e].all(0))[:3]]
    return arena.self_test("2025-10-14 12:00", hours=6, attack="bias_voltage",
                           size=11, meters=good)


def test_self_test_columns_and_no_mutation(A, ST):
    summary, df = ST
    assert list(df.columns) == arena.SELFTEST_COLUMNS
    assert len(df) == 3
    # self_test itself must not mutate the loaded clean data either
    before = {c: a.copy() for c, a in A.m.items()}
    _, df1 = arena.self_test("2025-10-14 12:00", hours=6, attack="bias_voltage",
                             size=11, meters=[df.meter.iloc[0]])
    assert len(df1) == 1
    arena.reset()
    for c, a in A.m.items():
        np.testing.assert_array_equal(a, before[c], err_msg=f"D.m[{c!r}] was mutated")


def test_self_test_reports_missing_readings(A):
    s, e = _window_cols(A, "2025-10-14 12:00", 6)
    j = int(np.flatnonzero(~A.collected[s:e].all(0))[0])
    _, df = arena.self_test("2025-10-14 12:00", hours=6, attack="bias_voltage",
                            size=11, meters=[A.meters[j]])
    row = df.iloc[0]
    assert row.reason_not_testable == "no_collected_readings"
    assert row.detected == False and row.judged_right == False


def test_self_test_summary_counts_add_up(ST):
    summary, df = ST
    tested = df[~df.reason_not_testable.isin(["no_collected_readings", "alert_already_running"])]
    assert summary["tested"] == len(tested)
    assert (summary["tested"]
            == summary["judged_right"] + summary["detected_but_wrong_verdict"] + summary["missed"])
    nt = df.reason_not_testable.value_counts().to_dict()
    assert summary["not_testable"].get("no_collected_readings", 0) == nt.get("no_collected_readings", 0)
    assert summary["not_testable"].get("alert_already_running", 0) == nt.get("alert_already_running", 0)


# ------------------------------------------------------------------ time-aware new-alert diff
def test_disjoint_clean_same_rule_alert_does_not_mask(A):
    """M005 has a clean voltage_offset/drift alert on 2025-10-11..14 that ends
    before the 2025-10-14 12:00 attack: the injected alert must still be new."""
    arena.reset()
    res = arena.inject("M005", "bias_voltage", size=11, start="2025-10-14 12:00", hours=6)
    arena.reset()
    own = [a for a in res["alerts"] if a["asset"] == "M005" and a["rule"] == "voltage_offset"]
    assert own, "injected alert was masked by a disjoint clean same-rule alert"
    # prove the masking clean alert exists and does NOT overlap the injected one
    s, e = arena._attack_span("2025-10-14 12:00", 6, A)
    w0, w1 = arena._arena_window(s, e, A.T, arena._intervals_per_day(A))
    cal, _, _ = arena._clean_window(w0, w1, False)
    c = cal[(cal.asset == "M005") & (cal.rule == "voltage_offset")].iloc[0]
    a0, a1 = pd.Timestamp(own[0]["t_start"]), pd.Timestamp(own[0]["t_end"])
    assert not (pd.Timestamp(c.t_start) < a1 and pd.Timestamp(c.t_end) > a0)


def test_overlapping_clean_same_rule_alert_still_masks(A):
    """A clean alert whose span overlaps the injected one in time still masks it.
    M029 has a clean voltage_offset alert running through the whole attack."""
    arena.reset()
    res = arena.inject("M029", "bias_voltage", size=11, start="2025-10-14 12:00", hours=6)
    arena.reset()
    masked = [a for a in res["alerts"]
              if a["asset"] == "M029" and a["rule"] == "voltage_offset"]
    assert not masked, "overlapping clean voltage_offset alert should mask the injected one"


def test_clean_probe_still_returns_zero_new(A):
    arena.reset()
    res = arena.probe(start="2025-10-14 12:00", hours=6)
    assert res["alerts"] == []


def test_self_test_m005_detected_after_diff_fix(A):
    _, df = arena.self_test("2025-10-14 12:00", hours=6, attack="bias_voltage",
                            size=11, meters=["M005"])
    r = df.iloc[0]
    assert r.reason_not_testable == "ok"
    assert r.detected and r.judged_right


# ------------------------------------------------------------------ batch-grid aligned windows
def test_arena_window_snaps_to_batch_grid(A):
    """w0 must be a multiple of 48 intervals so detected_at lands on the same
    wall-clock 00:00/12:00 batch boundaries as the full-year run."""
    ipd = arena._intervals_per_day(A)
    for start, hours in [("2025-10-14 00:00", 6), ("2025-10-14 06:00", 6),
                         ("2025-10-14 12:00", 24), ("2025-03-03 18:00", 6),
                         ("2025-12-20 12:00", 6)]:
        s, e = arena._attack_span(start, hours, A)
        w0, w1 = arena._arena_window(s, e, A.T, ipd)
        assert w0 % arena._BATCH_INTERVALS == 0, (start, w0)
        assert 7 * ipd <= w1 - w0 <= 21 * ipd, (start, w1 - w0)


def test_detected_at_offsets_follow_start_hour(A):
    """With the snapped grid, detected_at must land on 00:00/12:00 and its
    offset must vary with the injection start hour (real batch wait)."""
    offsets = {}
    for h in (0, 6, 12, 18):
        start = f"2025-10-14 {h:02d}:00"
        j = _healthy_meter(A, start, 6)
        arena.reset()
        res = arena.inject(A.meters[j], "bias_voltage", size=11, start=start, hours=6)
        arena.reset()
        own = [a for a in res["alerts"] if a["asset"] == A.meters[j]]
        assert own, f"no alert for start {start}"
        det = pd.Timestamp(own[0]["detected_at"])
        assert det.hour in (0, 12) and det.minute == 0, det
        offsets[h] = (det - pd.Timestamp(start)).total_seconds() / 3600
    assert len(set(offsets.values())) > 1, offsets


def test_windowed_detected_at_matches_full_year(A):
    """Alerts present in both the windowed clean run and the full-year clean
    run must agree on detected_at. Alerts starting within the last batch of
    the window can still clip at w1 - excluded (irreducible edge effect)."""
    yal = arena._year_alerts()
    yd = {(r.asset, r.rule, str(r.t_start)): r.detected_at for r in yal.itertuples()}
    matched = disagree = 0
    for st in ["2025-05-05 00:00", "2025-06-11 12:00", "2025-07-23 00:00",
               "2025-08-09 12:00"]:
        s, e = arena._attack_span(st, 6, A)
        w0, w1 = arena._arena_window(s, e, A.T, arena._intervals_per_day(A))
        wal, _, _ = arena._clean_window(w0, w1, False)
        edge = (w1 - w0) - arena._BATCH_INTERVALS
        for r in wal.itertuples():
            k = (r.asset, r.rule, str(r.t_start))
            if k not in yd or r.start_idx >= edge:
                continue
            matched += 1
            if str(yd[k]) != str(r.detected_at):
                disagree += 1
    assert matched >= 10, f"only {matched} matched alerts"
    assert disagree == 0, f"{disagree} detected_at mismatches"


def test_testable_meters_is_the_self_test_definition(A):
    """testable_meters reports every home without injecting; self_test must
    report the same reasons."""
    reasons = arena.testable_meters("2025-10-14 12:00", 6)
    assert set(reasons) == set(A.meters)
    assert set(reasons.values()) <= {"ok", "no_collected_readings", "alert_already_running"}
    picks = ([m for m, r in reasons.items() if r != "ok"][:2]
             + [m for m, r in reasons.items() if r == "ok"][:2])
    _, df = arena.self_test("2025-10-14 12:00", hours=6, attack="bias_voltage",
                            size=11, meters=picks)
    for row in df.itertuples():
        expected = reasons[row.meter]
        got = row.reason_not_testable
        assert got == expected or (expected == "ok" and got == "missed"), (row.meter, expected, got)


# ------------------------------------------------------------------ bias/drift subtype at first alert
def test_voltage_shape_step_vs_ramp():
    """Unit: step and bump -> bias; ramp (pre- or post-onset) -> drift."""
    rng = np.random.default_rng(0)
    t = np.arange(300, dtype=float)
    onset = 250.0
    noise = lambda v: v + rng.normal(0, 0.3, 300)
    assert detectors._voltage_shape(t, noise(np.where(t >= onset, 5.0, 0.0)), onset) == "bias"
    # finite attack: elevated only while the flag is on, then back to baseline
    bump = noise(np.where((t >= onset) & (t < 285), 5.0, 0.0))
    assert detectors._voltage_shape(t, bump, onset, fend=284.0) == "bias"
    assert detectors._voltage_shape(t, noise(np.clip((t - 150) * 0.05, -3, 10)), onset) == "drift"
    assert detectors._voltage_shape(t, noise(np.where(t >= onset, (t - onset) * 0.08, 0.0)), onset) == "drift"
    # flickering flag on a real ramp: flag ends early but the residual keeps rising
    ramp = noise(np.where(t >= onset, (t - onset) * 0.05, 0.0))
    assert detectors._voltage_shape(t, ramp, onset, fend=onset + 10) == "drift"


def test_bias_voltage_step_named_bias_at_first_alert(A):
    j = _healthy_meter(A)
    arena.reset()
    res = arena.inject(A.meters[j], "bias_voltage", size=11, start=ATTACK_START, hours=6)
    arena.reset()
    own = [a for a in res["alerts"] if a["asset"] == A.meters[j]]
    assert own, "expected a new alert on the injected meter"
    assert all(a["subtype"] == "bias" for a in own), [a["subtype"] for a in own]


def test_drift_voltage_ramp_named_drift(A):
    j = _healthy_meter(A, ATTACK_START, 48)
    arena.reset()
    res = arena.inject(A.meters[j], "drift_voltage", size=1.0, start=ATTACK_START, hours=48)
    arena.reset()
    own = [a for a in res["alerts"]
           if a["asset"] == A.meters[j] and a["rule"] == "voltage_offset"]
    assert own, "expected a voltage_offset alert on the injected meter"
    assert all(a["subtype"] == "drift" for a in own), [a["subtype"] for a in own]


# ------------------------------------------------------------------ review fixes
def test_single_rule_alert_not_t3_for_disagreement(A):
    """detectors_agree is True (no second independent detector exists yet), so a
    single-rule alert must not be routed to T3 as 'detectors disagree'."""
    arena.reset()
    res = arena.inject("M001", "bias_voltage", size=11, start="2025-05-05", hours=6)
    arena.reset()
    own = [a for a in res["alerts"] if a["asset"] == "M001"]
    assert own, "expected a new alert on M001"
    assert all(a["detectors_agree"] is True for a in own)
    routed = {r["alert_id"]: r for r in res["routing"]}
    for a in own:
        assert routed[a["alert_id"]]["rule"] != "detectors disagree", routed[a["alert_id"]]


def test_arena_confidence_comes_from_calibration_table(A):
    """Alert confidence equals the fitted_models.json value for its rule set
    (single vs agree cell), not the hand-set prior."""
    table = json.loads((Path(__file__).resolve().parents[1]
                        / "results" / "fitted_models.json").read_text()
                       )["confidence_by_rule"]["table"]
    arena.reset()
    res = arena.inject("M001", "bias_voltage", size=11, start="2025-05-05", hours=6)
    arena.reset()
    own = [a for a in res["alerts"] if a["asset"] == "M001"]
    assert own, "expected a new alert on M001"
    for a in own:
        cell = "agree" if len(a["rules_fired"]) >= 2 else "single"
        assert a["confidence"] == table[a["rule"]][cell]["confidence"], a
    vo = [a for a in own if a["rule"] == "voltage_offset" and len(a["rules_fired"]) == 1]
    if vo:
        assert vo[0]["confidence"] == 0.921      # fitted table, single-rule cell


def test_true_series_none_without_ground_truth_file(A, tmp_path, monkeypatch):
    """A fresh clone without meters_true.parquet must not crash: true_series is
    None and meta carries a note; reported_series still comes back."""
    monkeypatch.setattr(arena, "_DATA_DIR", tmp_path)
    j = _healthy_meter(A)
    arena.reset()
    res = arena.inject(A.meters[j], "bias_voltage", size=11, start=ATTACK_START, hours=3)
    arena.reset()
    assert res["true_series"] is None
    assert "meters_true.parquet" in res["meta"]["true_series_note"]
    assert res["reported_series"]["t"]
