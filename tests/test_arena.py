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
from volttrust.sim import blind_attacks

DATA = Path(__file__).resolve().parents[1] / "data"
ATTACK_START = "2025-10-14 00:00"     # known-good date from earlier tests
ATTACK_HOURS = 6

# data-dependent tests skip through the A fixture when data/ is absent;
# tests needing the ground-truth series carry this mark
requires_true = pytest.mark.skipif(not (DATA / "meters_true.parquet").exists(),
                                   reason="data/meters_true.parquet not present")


@pytest.fixture(scope="module")
def A(sim_data_dir):
    return arena.load(sim_data_dir)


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


# ------------------------------------------------------------------ head_shift + clean-state guard
HS_START, HS_PHASE = "2025-05-01 00:00", "F1-A"
HS_K4 = ["M008", "M012", "M015", "M023"]          # a 4-home subset of F1-A (seed 42)


def _hs(offset_v=11.0, variant="phase"):
    return {"feeder_phase": HS_PHASE, "offset_v": offset_v, "variant": variant}


def _alert_key(res):
    return sorted((a["asset"], a["rule"], a["verdict"], str(a["t_start"]), str(a["t_end"]))
                  for a in res["alerts"])


def _f1a(D):
    return [D.meters[j] for j in range(D.H) if D.feeder[j] == 0 and D.phase[j] == 0]


@pytest.mark.slow
def test_head_shift_is_order_independent(sim_data_dir):
    """A hacked-head result does not depend on what ran before it - in particular on another
    hacked-head inject that would have seeded the lazy clean baseline."""
    try:
        arena.load(sim_data_dir)
        first = _alert_key(arena.inject(HS_K4[0], "coordinated_fdi", size=11.0, start=HS_START,
                                        hours=6.0, colluders=HS_K4, head_shift=_hs()))
        arena.load(sim_data_dir)
        arena.inject(HS_K4[0], "coordinated_fdi", size=3.0, start=HS_START, hours=6.0,
                     colluders=HS_K4, head_shift=_hs(3.0))           # seeds the baseline cache
        arena.inject("M015", "bias_voltage", size=11.0, start=HS_START, hours=6.0)
        second = _alert_key(arena.inject(HS_K4[0], "coordinated_fdi", size=11.0, start=HS_START,
                                         hours=6.0, colluders=HS_K4, head_shift=_hs()))
        assert first == second and len(first) > 0
    finally:
        arena.load(sim_data_dir)


@pytest.mark.slow
def test_inject_never_mutates_D_m_or_D_h(A):
    D = arena._require()
    m0 = {c: (id(a), a.copy()) for c, a in D.m.items()}
    h0 = {c: (id(a), a.copy()) for c, a in D.h.items()}
    arena.inject(HS_K4[0], "coordinated_fdi", size=11.0, start=HS_START, hours=6.0, colluders=HS_K4,
                 head_shift=_hs(variant="feeder") | {"channels": ("voltage_v", "voltage_min_v")})
    arena.inject(None, "coordinated_fdi", start=HS_START, hours=6.0, head_shift=_hs())
    arena.inject(HS_K4[0], "coordinated_fdi", size=-9.0, start=HS_START, hours=6.0, colluders=HS_K4)
    arena.reset()
    for part, ref in (("m", m0), ("h", h0)):
        chans = getattr(D, part)
        assert set(chans) == set(ref)
        for c, (i, a) in ref.items():
            assert id(chans[c]) == i
            np.testing.assert_array_equal(chans[c], a)


@pytest.mark.slow
def test_lying_head_alone_blames_honest_homes_and_whole_phase_lie_is_invisible(A):
    """Head +11 V on F1-A and no home lying: the honest homes look wrong against it.
    Head +11 V and all 8 F1-A homes +11 V: everything agrees, nothing is seen."""
    D = arena._require()
    r0 = arena.inject(None, "coordinated_fdi", start=HS_START, hours=6.0, head_shift=_hs())
    assert arena.outcome(r0, []) == "honest blamed"
    assert r0["meta"]["meter"] is None and r0["meta"]["head_shift"]["offset_v"] == 11.0
    phase8 = _f1a(D)
    assert len(phase8) == 8
    r8 = arena.inject(phase8[0], "coordinated_fdi", size=11.0, start=HS_START, hours=6.0,
                      colluders=phase8, head_shift=_hs())
    arena.reset()
    assert arena.outcome(r8, phase8) == "invisible"


def _falsified_homes(D):
    """Homes whose reported voltage the last inject() changed."""
    v0, v1 = D.m["voltage_v"], arena._inj["D"].m["voltage_v"]
    return sorted(D.meters[j] for j in range(D.H) if not np.array_equal(v0[:, j], v1[:, j], equal_nan=True))


@pytest.mark.slow
@pytest.mark.parametrize("meter, start, colluders, head_shift", [
    ("M005", "2025-10-14 10:00", None, None),      # colluders drawn at random on M005's feeder
    (HS_K4[0], HS_START, HS_K4, None),
    (None, HS_START, None, _hs()),                  # the head lies, no home does
])
def test_attacked_meters_are_the_homes_the_attack_falsified(A, meter, start, colluders, head_shift):
    """The homes a later alert counts as attacked, and meta['meters'], are exactly the homes
    whose readings were falsified - random colluders included."""
    D = arena._require()
    res = arena.inject(meter, "coordinated_fdi", size=11.0, start=start, hours=6.0,
                       colluders=colluders, head_shift=head_shift)
    try:
        falsified = _falsified_homes(D)
        assert sorted(arena._inj["meters"]) == falsified
        assert res["meta"].get("meters") == falsified
    finally:
        arena.reset()


BLIND_START, BLIND_HOURS = "2025-10-14 05:00", 48.0


REGISTERS = ("energy_import_kwh", "energy_export_kwh")


def _changed_cells(D, Di, channels=None):
    """(T, H) where the injected copy differs from the clean data: readings, collection or alarms."""
    out = np.zeros((D.T, D.H), bool)
    for c in channels or D.m:
        a, b = D.m[c], Di.m[c]
        out |= ~((a == b) | (np.isnan(a) & np.isnan(b)))
    out |= Di.collected != D.collected
    key = lambda al: {(int(r.t), int(r.meter), r.alarm) for r in al.dropna(subset=["meter"]).itertuples()}  # noqa: E731
    for t, j, _ in key(Di.alarms) - key(D.alarms):
        out[t, j] = True
    return out


@pytest.mark.slow
@pytest.mark.parametrize("attack", sorted(blind_attacks.CATALOG))
def test_blind_attack_changes_only_its_home_inside_the_span(A, attack):
    """Registers of a sensing fault are left out: they keep their offset after it (next test)."""
    D = arena._require()
    res = arena.inject("M015", attack, start=BLIND_START, hours=BLIND_HOURS)
    try:
        sensing = blind_attacks.CATALOG[attack]["layer"] == "sensing"
        changed = _changed_cells(D, arena._inj["D"], [c for c in D.m if not (sensing and c in REGISTERS)])
        s, e = arena._attack_span(BLIND_START, BLIND_HOURS, D)
        rows, cols = np.nonzero(changed)
        assert len(rows), f"{attack} changed nothing"
        assert set(cols.tolist()) == {D.meters.index("M015")}
        assert rows.min() >= s and rows.max() < e
        assert res["meta"]["meters"] == ["M015"]
    finally:
        arena.reset()


@pytest.mark.slow
@pytest.mark.parametrize("attack", ["theft_bypass", "bias_ct_gain", "neutral_diversion"])
def test_a_sensing_fault_keeps_its_register_offset_after_it_ends(A, attack):
    """The meter integrates what it measured, so when the fault ends its register goes on from the lower
    count. Snapping back to the true count would be a register jump the attack never caused."""
    D = arena._require()
    j = D.meters.index("M015")
    res = arena.inject("M015", attack, start=BLIND_START, hours=BLIND_HOURS)
    try:
        s, e = arena._attack_span(BLIND_START, BLIND_HOURS, D)
        diff = arena._inj["D"].m["energy_import_kwh"][e:, j] - D.m["energy_import_kwh"][e:, j]
        diff = diff[np.isfinite(diff)]
        assert diff.size and np.allclose(diff, diff[0]) and diff[0] != 0
        assert not [a for a in res["alerts"] if a["asset"] == "M015" and a["rule"] == "register_jump"]
    finally:
        arena.reset()


@pytest.mark.slow
def test_read_loss_drops_whole_collection_batches(A):
    """The head-end loses whole 12-hour batches (00:00 and 12:00 edges), never part of one."""
    D = arena._require()
    j = D.meters.index("M015")
    arena.inject("M015", "load_correlated_read_loss", start=BLIND_START, hours=72.0)
    try:
        lost = D.collected[:, j] & ~arena._inj["D"].collected[:, j]
        edges = np.flatnonzero(np.diff(np.r_[0, lost.astype(np.int8), 0]))
        assert len(edges) >= 2
        assert all(int(x) % 48 == 0 for x in edges)
        assert np.isnan(arena._inj["D"].m["voltage_v"][lost, j]).all()
    finally:
        arena.reset()


def test_a_home_counts_as_found_at_the_phase_when_it_is_among_the_three_to_check():
    phase = {"asset": "F1-A", "rule": "balance_gap_phase",
             "suspects": [{"meter": m} for m in ("M008", "M015", "M023", "M031")]}
    home = {"asset": "M015", "rule": "stuck", "suspects": [{"meter": "M015"}]}
    assert arena._in_suspects([phase], "M015")
    assert not arena._in_suspects([phase], "M031")            # fourth on the list: not checked first
    assert not arena._in_suspects([home], "M015")             # only phase alerts name homes to check
    assert not arena._in_suspects([{"asset": "F1-A", "rule": "balance_gap_phase"}], "M015")


def test_campaign_takes_blind_sizes_and_hours_from_the_catalogue():
    for attack, c in blind_attacks.CATALOG.items():
        assert attack in arena.ATTACKS
        assert arena.CAMPAIGN_SIZES[attack] == (c["range"][0], c["default"], c["range"][1])
        assert arena.DEFAULT_HOURS[attack] == float(c["hours"])
        assert arena.EXPECTED_VERDICT[attack] == "data_quality"


def test_outside_mutation_of_loaded_state_is_rejected(A):
    """The loaded D.h / D.m cannot change behind the Arena's back: in-place writes raise,
    and a replaced channel makes the next Arena call refuse."""
    D = arena._require()
    with pytest.raises(ValueError):
        D.h["voltage_v"][0, 0, 0] += 1.0
    with pytest.raises(ValueError):
        D.m["voltage_v"][0, 0] += 1.0
    saved = D.h["voltage_v"]
    D.h["voltage_v"] = saved.copy()
    try:
        with pytest.raises(RuntimeError, match="changed after load"):
            arena.inject("M015", "bias_voltage", size=11.0, start=HS_START, hours=6.0)
    finally:
        D.h["voltage_v"] = saved                   # same object again -> seal intact
    arena.inject("M015", "bias_voltage", size=11.0, start=HS_START, hours=6.0)
    arena.reset()


def test_head_shift_validation(A):
    with pytest.raises(ValueError, match="only allowed with head_shift"):
        arena.inject(None, "coordinated_fdi", start=HS_START)
    with pytest.raises(ValueError, match="variant"):
        arena.inject(None, "coordinated_fdi", start=HS_START, head_shift=_hs(variant="all"))
    with pytest.raises(ValueError, match="needs feeder_phase"):
        arena.inject(None, "coordinated_fdi", start=HS_START, head_shift={"offset_v": 3.0})
    with pytest.raises(ValueError, match="unknown head_shift keys"):
        arena.inject(None, "coordinated_fdi", start=HS_START, head_shift=_hs() | {"size": 1})


def test_use_iforest_true_is_refused(A):
    for call in (lambda: arena.inject("M015", "bias_voltage", use_iforest=True),
                 lambda: arena.probe(use_iforest=True)):
        with pytest.raises(ValueError, match="Isolation Forest"):
            call()


# ---------------------------------------------------------------- B6: replay
def test_replay_window_reaches_the_copied_day_other_windows_unchanged():
    ipd, T = 96, 365 * 96
    s, e = 200 * ipd + 17, 201 * ipd + 17                 # 24 h attack, off the batch grid
    plain = arena._arena_window(s, e, T, ipd)
    for a in ("bias_voltage", "coordinated_fdi", "stuck", "clock_skew"):
        assert arena._arena_window(s, e, T, ipd, arena._window_pre(a, None, None, ipd)) == plain
    w0, w1 = arena._arena_window(s, e, T, ipd, arena._window_pre("replay", 7, None, ipd))
    assert w0 <= s - 7 * ipd and w0 % arena._BATCH_INTERVALS == 0
    assert w1 == plain[1] and w1 - w0 <= 21 * ipd


@pytest.mark.parametrize("lag_days", [8, 19, 20, 30, 60])
def test_replay_window_holds_the_attack_whatever_the_lag(lag_days):
    ipd, T = 96, 365 * 96
    s, e = 280 * ipd + 40, 280 * ipd + 64                 # 6 h attack, off the batch grid
    w0, w1 = arena._arena_window(s, e, T, ipd, arena._window_pre("replay", lag_days, None, ipd))
    assert w0 <= s and e <= w1


def test_replay_lag_beyond_the_detector_reach_does_not_stretch_the_window():
    """The detector compares lags of 1..replay_max_days only: history further back is never read."""
    ipd, T = 96, 365 * 96
    s, e = 280 * ipd + 40, 280 * ipd + 64
    reach = detectors.Params().replay_max_days
    at_reach = arena._arena_window(s, e, T, ipd, arena._window_pre("replay", reach, None, ipd))
    for lag_days in (reach + 1, 14, 30):
        assert arena._arena_window(s, e, T, ipd, arena._window_pre("replay", lag_days, None, ipd)) == at_reach


def test_injected_replay_is_named_replayed_with_evidence_in_en_fr(A, sim_data_dir):
    """A day copied from a week earlier: the new alerts on the home are data_quality, one is
    named 'replayed' with its B6 evidence, and the EN/FR template states the facts."""
    start = "2025-06-11 00:00"
    ok = [m for m, r in arena.testable_meters(start, 24.0, "replay", 7).items() if r == "ok"]
    assert ok
    r = arena.inject(ok[0], "replay", size=7, start=start, hours=24.0)
    arena.reset()
    mine = [a for a in r["alerts"] if a["asset"] == ok[0]]
    assert mine and all(a["verdict"] == "data_quality" for a in mine)
    rep = [a for a in mine if a["subtype"] == "replayed"]
    assert rep
    a = rep[0]
    assert a["replayed_meter"] == ok[0] and a["replay_lag_days"] == 7
    t0 = pd.Timestamp(start)
    assert t0 <= pd.Timestamp(a["replay_start"]) < t0 + pd.Timedelta(hours=24)
    assert all("replay_start" not in x for x in r["alerts"] if x["subtype"] != "replayed")
    tier = {d["alert_id"]: d["tier"] for d in r["routing"]}[a["alert_id"]]
    assert tier == "T3"                                     # accusatory: always a person

    import sys
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "app")]
    import explain as X
    T = X.load_templates()
    row = pd.Series({**a, **{k: pd.Timestamp(a[k]) for k in ("t_start", "t_end", "detected_at")}})
    assert X.template_key(row) == "replayed"
    cols = ["timestamp", "meter_id", "feeder", "phase", "voltage_v", "voltage_min_v", "current_a",
            "active_power_kw", "reactive_power_kvar", "energy_import_kwh", "pv_power_kw"]
    d = X.Data(pd.read_parquet(sim_data_dir / "meters.parquet", columns=cols),
               pd.read_parquet(sim_data_dir / "feeder_head.parquet"),
               pd.read_csv(sim_data_dir / "meters.csv"),
               pd.read_csv(sim_data_dir / "alarms.csv", parse_dates=["timestamp"]), {"batch_hours": 12})
    lag_txt = {"en": "7 days earlier", "fr": "7 jours plus tôt"}
    for lang in ("en", "fr"):
        out = X.explain(row, d, lang, T)
        text = " ".join(out[k] for k in ("headline", "saw"))
        assert ok[0] in out["headline"] and lag_txt[lang] in out["saw"], (lang, out)
        assert pd.Timestamp(a["replay_start"]).strftime("%Y-%m-%d %H:%M") in out["saw"]
        assert "n/a" not in text and "None" not in text, (lang, text)


# ---------------------------------------------------------- routing
def _confident_alerts(n, tag):
    return [{"alert_id": f"{tag}{i}", "asset": "M001", "feeder": "F1", "verdict": "data_quality",
             "subtype": "bias", "rule": "voltage_offset", "confidence": 0.95,
             "rules_fired": ["voltage_offset"], "detectors_agree": True,
             "t_start": "2025-06-01 00:00:00", "t_end": "2025-06-01 06:00:00"} for i in range(n)]


def test_each_routing_call_has_its_own_circuit_breaker():
    """Two batches of 15 confident alerts (breaker: 20 automatic actions per 10 min): the second
    batch is untouched by the first, as a site seeing one attack would route it."""
    first = [d["tier"] for d in arena._route_all(_confident_alerts(15, "a"), {"F1": 24})]
    second = [d["tier"] for d in arena._route_all(_confident_alerts(15, "b"), {"F1": 24})]
    assert first == second == ["T1"] * 15


def _routing_alert(**kw):
    a = {"alert_id": "AL1", "asset": "M001", "feeder": "F1", "phase": "B",
         "verdict": "grid_event", "subtype": "undervoltage", "rule": "group_voltage_drop",
         "rules_fired": ["group_voltage_drop"], "confidence": 0.9, "neighbors_affected": 0.417,
         "t_start": "2025-06-01 00:00:00", "t_end": "2025-06-01 06:00:00"}
    return a | kw


def test_correlated_meters_come_from_neighbours_times_feeder_size():
    r = arena._route_all([_routing_alert()], {"F1": 24})[0]
    assert r["router_inputs"]["correlated_meters"] == 10          # round(0.417 * 24)
    assert (r["tier"], r["rule"]) == ("T3", "correlated anomalies")
    assert "correlated_meters" not in r["inputs_defaulted"]


def test_missing_neighbours_is_a_listed_default_not_a_silent_zero():
    r = arena._route_all([_routing_alert(neighbors_affected=None)], {"F1": 24})[0]
    assert r["router_inputs"]["correlated_meters"] == 1           # the alert's own asset
    assert "correlated_meters" in r["inputs_defaulted"]


def test_conformal_uncertain_reaches_the_router():
    """A4: an alert whose conformal set holds two verdicts is routed as uncertain, as on the
    dashboard; without a set, 'uncertain' is listed as defaulted."""
    sure = _routing_alert(verdict="data_quality", subtype="bias", rule="voltage_offset",
                          rules_fired=["voltage_offset"], neighbors_affected=0.0, confidence=0.95)
    unsure = sure | {"alert_id": "AL2", "prediction_set": ["data_quality", "grid_event"],
                     "uncertain": True}
    r_sure, r_unsure = arena._route_all([sure, unsure], {"F1": 24})
    assert r_sure["router_inputs"]["uncertain"] is False and "uncertain" in r_sure["inputs_defaulted"]
    assert r_unsure["router_inputs"]["uncertain"] is True
    assert "uncertain" not in r_unsure["inputs_defaulted"]
    assert r_sure["tier"] == "T1" and r_unsure["tier"] != "T1"


def test_alert_novelty_is_none_not_a_fake_zero():
    assert arena._alert_dict(_routing_alert())["novelty"] is None
