"""Arena engine (A1): inject one data attack into one meter and get VoltTrust's
judgment back in a few seconds, for the live demo.

Pipeline per inject(): copy the reported channels, apply the attack with the
simulator's own anomaly code (sim/anomalies.py), recompute the physics residuals
on the full year, cut a 7-21 day window around the attack, run the Phase 1
detector on that window only, and keep the alerts the same clean window does
not already raise.

The Arena runs WITHOUT the Isolation Forest: `use_iforest=True` raises ValueError
(the forest is trained on the full year's train split, and a window has none).

Routing: each alert goes to the router as the dashboard sends it
(incidents.alert_record -> Event.from_verdict, meters_on_feeder = meters on the
alert's feeder, the stored conformal thresholds for `uncertain`). Every inject
gets a new in-memory router, so one run's circuit breaker never carries into the
next. Inputs nothing fills are listed per alert in routing[i]["inputs_defaulted"].

State: load() keeps the clean dataset in memory (one load per process) and makes
it read-only; inject() always attacks a fresh copy, so D.m and D.h are never
mutated. recheck() re-runs detection on the last injected state; reset()
drops the injection. probe() previews a window on the current state.
"""
from __future__ import annotations

import dataclasses
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .detect import calibrate, detectors, features
from .detect.features import Data, Residuals
from .sim import anomalies as an
from .sim import blind_attacks as blind

# ------------------------------------------------------------------ attack table
# measurement-layer faults split exactly as the simulator applies them:
# sensing faults feed the energy registers, reporting faults change only the
# reported rows, inverter faults touch only pv_power_kw.
SENSING_ATTACKS = {"drift_voltage", "drift_current", "bias_voltage", "bias_ct_gain",
                   "noise_growth", "theft_bypass", "tamper_report", "meter_end_of_life"}
REPORTING_ATTACKS = {"stuck", "dropout", "spike", "clock_skew", "replay",
                     "coordinated_fdi", "meter_end_of_life"}
INVERTER_ATTACKS = {"pv_reading_stuck", "pv_inflated_report"}
# written by a red team that never saw the detector (sim/blind_attacks.py, docs/blind_attacks.md)
BLIND_ATTACKS = set(blind.CATALOG)
ATTACKS = SENSING_ATTACKS | REPORTING_ATTACKS | INVERTER_ATTACKS | BLIND_ATTACKS
ALIASES = {"drift": "drift_voltage", "bias": "bias_voltage"}

# `size` fills this parameter of the attack (the simulator's own param name).
_SIZE_PARAM = {
    "bias_voltage": "offset_v", "drift_voltage": "rate_pct_per_day",
    "drift_current": "rate_pct_per_day", "bias_ct_gain": "gain",
    "noise_growth": "noise_multiplier", "theft_bypass": "fraction_metered",
    "tamper_report": "fraction_reported", "clock_skew": "lag_intervals",
    "replay": "replayed_from_days_before", "coordinated_fdi": "offset_v",
    "pv_inflated_report": "inflation",
} | {a: c["size_param"] for a, c in blind.CATALOG.items()}
_INT_PARAMS = {"lag_intervals", "replayed_from_days_before", "n_pulses"}
_DEFAULT_PARAMS = {"theft_bypass": {"mode": "continuous"}}   # params the simulator requires
_DEFAULT_PARAM = {
    "bias_voltage": 5.0, "drift_voltage": 0.2, "drift_current": 0.2,
    "bias_ct_gain": 1.08, "noise_growth": 5.0, "theft_bypass": 0.5,
    "tamper_report": 0.5, "clock_skew": 2, "replay": 7,
    "coordinated_fdi": 10.0, "pv_inflated_report": 1.3,
} | {a: c["default"] for a, c in blind.CATALOG.items()}
# the arena campaign (scripts/arena_campaign.py): low, default and high size, and the typical length
CAMPAIGN_SIZES = {a: (c["range"][0], c["default"], c["range"][1]) for a, c in blind.CATALOG.items()}
DEFAULT_HOURS = {a: float(c["hours"]) for a, c in blind.CATALOG.items()}

SERIES_CHANNELS = ["voltage_v", "current_a", "active_power_kw", "reactive_power_kvar",
                   "energy_import_kwh", "energy_export_kwh"]
_DEFAULT_START = "2025-10-14"     # a quiet test-period date, used when start=None

# ------------------------------------------------------------------ module state
_D: Data | None = None            # clean dataset, loaded once
_R_clean: Residuals | None = None # clean residuals, computed lazily
_DATA_DIR: Path | None = None
_inj: dict | None = None          # current injected state for recheck()
_clean_det: dict = {}             # (w0, w1, use_iforest) -> (clean alerts, clean window)
_true_df: pd.DataFrame | None = None
_year_alerts_df: pd.DataFrame | None = None   # clean full-year meter alerts (no IForest)
_conf_table: dict | None = None               # calibrate.fit table (confidence_by_rule)
_conformal: dict | None = None                # calibrate.fit_conformal thresholds (A4)

_RESULTS = Path(__file__).resolve().parents[2] / "results"
_CONF_TABLE_DEFAULT = _RESULTS / "fitted_models.json"
_CONFORMAL_TABLE = _RESULTS / "conformal_table.json"


# ------------------------------------------------------------------ public API
def load(data_dir: str | Path = "data", site=None,
         confidence_table: str | Path | None = None) -> Data:
    """Load the year once (~3-8 s) and keep it in memory. One load per process.

    confidence_table: fitted_models.json whose confidence_by_rule calibrates
    alert confidences (default: this repo's results/fitted_models.json, the
    seed-42 table - the same table the stored fresh-seed run uses). Pass a
    path to use another table, or False-y empty string to keep hand-set priors.
    """
    global _D, _R_clean, _DATA_DIR, _inj, _true_df, _year_alerts_df, _conf_table, _conformal
    _D = features.load(data_dir, site)
    _R_clean = None
    _DATA_DIR = Path(data_dir)
    _inj = None
    _true_df = None
    _year_alerts_df = None
    _clean_det.clear()
    _seal(_D)
    path = Path(confidence_table) if confidence_table else _CONF_TABLE_DEFAULT
    _conf_table = (json.loads(path.read_text()).get("confidence_by_rule")
                   if confidence_table != "" and path.exists() else None)
    # the conformal thresholds were fitted on the default table's confidences; with
    # another table or the hand-set priors they would not apply
    _conformal = (json.loads(_CONFORMAL_TABLE.read_text())
                  if _conf_table is not None and path == _CONF_TABLE_DEFAULT
                  and _CONFORMAL_TABLE.exists() else None)
    return _D


def inject(meter, attack: str, size=None, start=None, hours: float = 6.0, *,
           use_iforest: bool = False, seed: int = 0, colluders=None,
           head_shift: dict | None = None, **params) -> dict:
    """Inject `attack` on `meter` over `hours` starting at `start` and return the
    new alerts only (plus meta, series and routing - see module docstring).

    meter: meter id ("M037") or 0-based column index; None only with head_shift
        (the head lies and no home does).
    attack: one of the simulator's measurement attacks - reporting layer
        (stuck, replay, coordinated_fdi, spike, dropout, clock_skew), sensing
        layer (bias_voltage, drift/drift_voltage, drift_current, bias_ct_gain,
        noise_growth, theft_bypass, tamper_report, meter_end_of_life) or
        inverter layer (pv_reading_stuck, pv_inflated_report).
    size: magnitude in the attack's own unit (offset_v, gain, fraction_metered,
        rate_pct_per_day, ...); for spike a channel name also works.
    start: timestamp (str/Timestamp) or interval index; None -> _DEFAULT_START.
    hours: attack duration in hours.
    use_iforest: must stay False - True raises ValueError (see module docstring).
    seed: rng seed for the randomized attacks (spike, noise, end_of_life).
    colluders: with coordinated_fdi, the exact meters that lie together (ids or indices;
        meter is added); default: up to 6 random meters on meter's feeder.
        meta["meters"] lists the homes that lied, random colluders included.
    head_shift: a compromised substation (head) meter, applied to the injected COPY
        only - the clean baseline always comes from the true head. A dict with
          feeder_phase  "F1-A" etc.; default: the phase of `meter`
          offset_v      volts added (coordinated_fdi's ramp: in and out over 4
                        intervals across [start, start+hours))
          variant       "phase" (that feeder-phase channel only, default) or
                        "feeder" (all three phases of that feeder)
          channels      head channels to shift, default ("voltage_v",)
        Needs a real head (site.head_meter != "none").
    """
    _use_iforest_guard(use_iforest)
    t0 = time.perf_counter()
    D = _require()
    if meter is None and head_shift is None:
        raise ValueError("meter=None is only allowed with head_shift (the head lies, no home does)")
    j = None if meter is None else _meter_index(meter, D)
    hs = _head_shift_spec(head_shift, D, j) if head_shift is not None else None
    attack = ALIASES.get(str(attack), str(attack))
    if attack not in ATTACKS:
        raise ValueError(f"unknown attack {attack!r}; choose from {sorted(ATTACKS)}")
    s, e = _attack_span(start, hours, D)
    rng = np.random.default_rng(seed)
    if j is None:
        j = hs["homes"][0]
        D_inj, liars = D, set()
    else:
        D_inj, liars = _apply_attack(D, attack, j, s, e, rng, size, params, colluders)
    if hs is not None:
        D_inj = dataclasses.replace(D_inj, h=_shifted_head(D_inj.h, hs, s, e))

    # physics residuals on the full year: the voltage/balance models are fitted
    # on the train split, so they need the whole timeline
    t_res = time.perf_counter()
    R_inj = features.residuals(D_inj)
    t_res = time.perf_counter() - t_res

    ipd = _intervals_per_day(D)
    w0, w1 = _arena_window(s, e, D.T, ipd, _window_pre(attack, size, params, ipd))
    meta = _meta(meter_id=D.meters[j], attack=attack, size=size, s=s, e=e,
                 hours=hours, w0=w0, w1=w1, D=D, use_iforest=use_iforest,
                 runtime=0.0, t_res=t_res)
    if hs is not None:
        meta["head_shift"] = {k: v for k, v in hs.items() if k not in ("homes", "fd", "ph")}
        if not liars:
            meta["meter"] = None
    attacked = {D.meters[x] for x in liars}
    meta["meters"] = sorted(attacked)
    Dw, Rw = cut_window(D_inj, R_inj, w0, w1)
    det_i = detectors.detect(Dw, Rw, detectors.Params(), use_iforest=use_iforest)
    new = _new_alerts(det_i, w0, w1, use_iforest,
                      attack_span=(D.idx[s], D.idx[e - 1] + pd.Timedelta(minutes=15)),
                      meters=attacked)
    global _inj
    _inj = {"D": D_inj, "R": R_inj, "w0": w0, "w1": w1, "meta": meta,
            "attack_span": (D.idx[s], D.idx[e - 1] + pd.Timedelta(minutes=15)),
            "meters": attacked, "j": j}
    result = _result(new, meta, D_inj, j, w0, w1, D)
    result["meta"]["runtime_seconds"] = round(time.perf_counter() - t0, 3)
    _inj["meta"] = result["meta"]
    return result


def recheck(*, use_iforest: bool = False) -> dict:
    """Re-run detection on the current injected state (same window as inject)
    and return only the new alerts. Raises if there is no injection."""
    _use_iforest_guard(use_iforest)
    if _inj is None:
        raise RuntimeError("no injection - call inject() first")
    t0 = time.perf_counter()
    st = _inj
    Dw, Rw = cut_window(st["D"], st["R"], st["w0"], st["w1"])
    det_i = detectors.detect(Dw, Rw, detectors.Params(), use_iforest=use_iforest)
    new = _new_alerts(det_i, st["w0"], st["w1"], use_iforest,
                      attack_span=st["attack_span"], meters=st["meters"])
    result = _result(new, dict(st["meta"]), st["D"], st["j"], st["w0"], st["w1"], _D)
    result["meta"]["runtime_seconds"] = round(time.perf_counter() - t0, 3)
    return result


def reset() -> None:
    """Drop the injection and return to the clean state."""
    global _inj
    _inj = None


def probe(start=None, hours: float = 6.0, *, use_iforest: bool = False) -> dict:
    """Run the windowed check on the current state (clean after reset()) and
    return the same result shape. On clean data this returns zero new alerts."""
    _use_iforest_guard(use_iforest)
    t0 = time.perf_counter()
    D = _require()
    s, e = _attack_span(start, hours, D)
    ipd = _intervals_per_day(D)
    w0, w1 = _arena_window(s, e, D.T, ipd)
    D_cur, R_cur = (_inj["D"], _inj["R"]) if _inj is not None else (D, _residuals_clean())
    Dw, Rw = cut_window(D_cur, R_cur, w0, w1)
    det = detectors.detect(Dw, Rw, detectors.Params(), use_iforest=use_iforest)
    if _inj is not None:
        new = _new_alerts(det, w0, w1, use_iforest,
                          attack_span=_inj["attack_span"], meters=_inj["meters"])
    else:
        new = _new_alerts(det, w0, w1, use_iforest)
    j = _inj["j"] if _inj is not None else 0
    meta = _meta(meter_id=D.meters[j], attack="none", size=None, s=s, e=e, hours=hours,
                 w0=w0, w1=w1, D=D, use_iforest=use_iforest, runtime=0.0, t_res=0.0)
    result = _result(new, meta, D_cur, j, w0, w1, D)
    result["meta"]["runtime_seconds"] = round(time.perf_counter() - t0, 3)
    return result


def export_run(result: dict, path) -> None:
    """Write an inject()/recheck()/probe() result to JSON for the demo film."""
    Path(path).write_text(json.dumps(result, indent=2))


OUTCOMES = ("caught, falsified", "caught, misnamed", "honest blamed", "invisible")


def largest_phase_group(D: Data | None = None) -> list[str]:
    """Meter ids of the feeder-phase with the most homes, in meter order (the colluder pool)."""
    D = D or _require()
    f, p = max(((int(f), p) for f in np.unique(D.feeder) for p in range(3)),
               key=lambda fp: int(((D.feeder == fp[0]) & (D.phase == fp[1])).sum()))
    return [D.meters[j] for j in np.flatnonzero((D.feeder == f) & (D.phase == p))]


def outcome(result: dict, colluders) -> str:
    """What VoltTrust did about a coordinated attack: an alert on an honest home outranks a catch."""
    liars = set(colluders)
    homes = [a for a in result["alerts"] if _METER_ASSET.match(str(a["asset"]))]
    if any(a["asset"] not in liars for a in homes):
        return "honest blamed"
    hit = [a for a in homes if a["asset"] in liars]
    if not hit:
        return "invisible"
    return "caught, falsified" if any(a["subtype"] == "falsified" for a in hit) else "caught, misnamed"


# ------------------------------------------------------------------ clean moments / self-test
# Attacks whose effect accumulates over a day or more; self_test callers (the
# script) default these to hours=24.
NEEDS_DAY_ATTACKS = {"drift_voltage", "drift_current"}

# attack -> verdict the Phase 1 detector is expected to return. Every Arena
# attack is a measurement-layer fault, and every measurement rule in
# detectors.RULES verdicts "data_quality" - so the whole table is data_quality.
# coordinated_fdi additionally expects subtype "falsified"; that is reported in
# the subtype column, judged_right compares the verdict only.
EXPECTED_VERDICT = {a: "data_quality" for a in sorted(ATTACKS)}

# attack -> (expected rule, expected subtype or None): the strict self-test
# column. Only names verified by the arena smoke tests are filled in; None
# means the correct rule/subtype does not exist yet, so judged_right_strict
# is False there by construction. A rule of None accepts any rule: a replay is
# named 'replayed' on whichever data_quality alert it raises (B6).
EXPECTED_RULE_STRICT = {a: None for a in sorted(ATTACKS)} | {
    "bias_voltage": ("voltage_offset", "bias"),
    "drift_voltage": ("voltage_offset", "drift"),
    "stuck": ("stuck", None),
    "spike": ("power_identity", None),
    "coordinated_fdi": ("group_voltage_rise", None),
    "dropout": ("dropout", None),
    "pv_reading_stuck": ("pv_reading_stuck", None),
    "replay": (None, "replayed"),
}

SELFTEST_COLUMNS = ["start", "meter", "detected", "judged_right", "judged_right_strict",
                    "verdict", "subtype", "rule", "confidence", "expected_verdict",
                    "time_to_first_alert_h",
                    "time_to_first_alert_tstart_h",
                    "spill", "phase_alerts", "phase_only", "in_suspects", "reason_not_testable"]

_METER_ASSET = re.compile(r"^M\d+$")


def _intervals(hours: float, D: Data) -> int:
    return max(1, int(round(hours * 60 / ((D.idx[1] - D.idx[0]).total_seconds() / 60))))


def _year_alerts() -> pd.DataFrame:
    """Clean full-year detection without the forest, meter-level assets only.

    Computed once per load() (~10 s). Used by find_clean_moments where running
    one windowed detection per candidate would be far too slow; self_test uses
    the per-window clean alerts instead (the same baseline inject() diffs on).
    """
    global _year_alerts_df
    if _year_alerts_df is None:
        det = detectors.detect(_D, _residuals_clean(), detectors.Params(), use_iforest=False)
        al = det.alerts
        _year_alerts_df = al[al.asset.map(lambda a: bool(_METER_ASSET.match(str(a))))].copy()
    return _year_alerts_df


def _home_readings_ok(D: Data, s: int, e: int, j: int) -> bool:
    """True when home j has collected, finite readings on every interval of [s, e)."""
    return bool(D.collected[s:e, j].all()
                and np.isfinite(D.m["voltage_v"][s:e, j]).all()
                and np.isfinite(D.m["active_power_kw"][s:e, j]).all())


def _alert_running(al: pd.DataFrame, asset: str, ts, te) -> bool:
    """A clean alert 'runs' on `asset` when its [t_start, t_end] span overlaps [ts, te]."""
    if al is None or not len(al):
        return False
    sub = al[(al.asset == asset) & (pd.to_datetime(al.t_start) < te)
             & (pd.to_datetime(al.t_end) > ts)]
    return len(sub) > 0


def find_clean_moments(hours: float = 6.0, n: int = 10,
                       search=("2025-05-01", "2025-12-31"), step_hours: float | None = None,
                       min_testable_share: float = 0.8) -> list[dict]:
    """Pick up to `n` injection start times where a self_test is fair.

    A home is *testable* at a candidate start when, over the attack span
    [start, start+hours):
      - its readings were collected (D.collected True and finite voltage/power -
        the same NaN pattern collection_log.csv failures produce), and
      - no clean meter-level alert already overlaps that span.

    A moment qualifies when at least `min_testable_share` of homes are testable.
    NOTE: requiring literally all 48 homes yields zero usable moments on this
    dataset (only six all-collected half-days exist all year, all with alerts
    running), so the threshold defaults to 0.8; homes that fail either check
    are reported per-injection as no_collected_readings / alert_already_running.

    "The detector's context window" is covered by the alert spans themselves
    (t_start..t_end already reflect detector persistence) - checking collection
    over the full 7-21 day arena window instead of the attack span would leave
    almost no home fully collected, so collection is checked on the attack span.

    Candidates are scored by testable-home count and spread across months:
    one pick per month first (round-robin, best score first), then a second
    round, always >= `min_gap_hours` apart inside a month. Returns a list of
    dicts: start (Timestamp), split, n_testable, n_collected, n_running, hours.
    """
    D = _require()
    n_iv = _intervals(hours, D)
    step_iv = _intervals(step_hours if step_hours else hours, D)
    s0 = int(D.idx.searchsorted(pd.Timestamp(search[0])))
    s1 = int(D.idx.searchsorted(pd.Timestamp(search[1]))) - n_iv
    min_test = int(np.ceil(min_testable_share * D.H))

    al = _year_alerts()
    # (T, H) mask: home j has a clean meter alert covering interval t
    run = np.zeros((D.T, D.H), bool)
    col_of = {m: j for j, m in enumerate(D.meters)}
    for r in al.itertuples():
        j = col_of.get(r.asset)
        if j is None:
            continue
        a = max(0, int(getattr(r, "start_idx", 0)))
        b = min(D.T, int(getattr(r, "end_idx", D.T)) + 1)
        run[a:b, j] = True

    # bad[t, j]: reading missing or uncollected -> per-home window check via cumsum
    bad = (~D.collected
           | ~np.isfinite(D.m["voltage_v"])
           | ~np.isfinite(D.m["active_power_kw"])).astype(np.int32)
    cum = np.vstack([np.zeros((1, D.H), np.int32), bad.cumsum(0)])

    cands = []
    for s in range(max(0, s0), min(s1, D.T - n_iv) + 1, step_iv):
        e = s + n_iv
        coll = (cum[e] - cum[s]) == 0                     # (H,) all readings ok
        running = run[s:e + 1].any(0)                     # alert span overlaps [s, e]
        test = int((coll & ~running).sum())
        if test >= min_test:
            cands.append({"s": s, "n_testable": test,
                          "n_collected": int(coll.sum()), "n_running": int(running.sum())})

    # spread across months: round-robin, best candidate per month each round
    by_month: dict[str, list[dict]] = {}
    for c in cands:
        c["month"] = D.idx[c["s"]].strftime("%Y-%m")
        by_month.setdefault(c["month"], []).append(c)
    for v in by_month.values():
        v.sort(key=lambda c: (-c["n_testable"], c["s"]))
    picked: list[dict] = []
    min_gap = max(step_iv, _intervals(24.0, D))            # >= 1 day between same-month picks
    while len(picked) < n and any(by_month.values()):
        progressed = False
        for m in sorted(by_month):
            if len(picked) >= n:
                break
            while by_month[m]:
                c = by_month[m].pop(0)
                if all(abs(c["s"] - p["s"]) >= min_gap for p in picked if p["month"] == m):
                    picked.append(c)
                    progressed = True
                    break
        if not progressed:
            break
    return [{"start": D.idx[c["s"]], "split": str(D.split[c["s"]]),
             "n_testable": c["n_testable"], "n_collected": c["n_collected"],
             "n_running": c["n_running"], "hours": hours} for c in picked]


def _in_suspects(alerts: list, meter_id: str) -> bool:
    """The home is among the first homes to check of a phase alert (the energy-gap check names
    detectors.N_SUSPECTS homes and never accuses one)."""
    return any(meter_id in [s.get("meter") for s in (a.get("suspects") or [])[:detectors.N_SUSPECTS]]
               for a in alerts if not _METER_ASSET.match(str(a.get("asset", ""))))


def testable_meters(start, hours: float = 6.0, attack: str | None = None, size=None) -> dict:
    """{meter_id: reason} for every home, WITHOUT running any injection.

    reason is `ok`, `no_collected_readings` (the home's readings are missing
    anywhere in the attack span) or `alert_already_running` (a clean alert on
    that home overlaps the attack span - an injected detection would be masked
    by it). This is the single definition of testability that self_test uses,
    so callers (e.g. the Operator screen) never offer a masked meter."""
    D = _require()
    s, e = _attack_span(start, hours, D)
    ipd = _intervals_per_day(D)
    w0, w1 = _arena_window(s, e, D.T, ipd, _window_pre(ALIASES.get(str(attack), attack), size, None, ipd))
    ts, te = D.idx[s], D.idx[e - 1] + pd.Timedelta(minutes=15)
    clean_al, _, _ = _clean_window(w0, w1, False)
    out = {}
    for j, mid in enumerate(D.meters):
        if not _home_readings_ok(D, s, e, j):
            out[mid] = "no_collected_readings"
        elif _alert_running(clean_al, mid, ts, te):
            out[mid] = "alert_already_running"
        else:
            out[mid] = "ok"
    return out


def self_test(start, hours: float = 6.0, attack: str = "bias_voltage", size=11.0,
              meters=None, csv_path=None) -> tuple[dict, pd.DataFrame]:
    """Inject `attack`/`size` on each home at `start` and score VoltTrust's answer.

    For every home (all 48 by default; `meters` takes ids or 0-based indices):
    reset -> inject -> keep only NEW alerts (inject() already diffs against the
    cached clean window, so the same start+hours reuses one clean detection).
    A home is skipped - never injected - when its readings are not collected or
    a clean alert already runs on it during the attack span; the reason is
    recorded so a collection gap is never counted as a detector miss.

    Only alerts whose asset IS the injected meter count as detection/spill.
    Feeder-phase and transformer alerts (asset F1-A, TX, ...) go to the
    phase_alerts column and are neither spill nor a home detection.

    time_to_first_alert_h uses the alert's detected_at column (when the alert
    is raised: pushed rules ~instantly, batch rules at the next collection
    batch) minus the injection start; time_to_first_alert_tstart_h is the same
    for t_start (when the rule's flag run began).

    Returns (summary, per_home DataFrame); pass csv_path to also write the table.
    """
    t_start_all = time.perf_counter()
    D = _require()
    attack = ALIASES.get(str(attack), str(attack))
    if attack not in ATTACKS:
        raise ValueError(f"unknown attack {attack!r}; choose from {sorted(ATTACKS)}")
    meters = list(D.meters) if meters is None else list(meters)
    js = [_meter_index(m, D) for m in meters]
    s, e = _attack_span(start, hours, D)
    ts = D.idx[s]
    expected = EXPECTED_VERDICT.get(attack)
    strict = EXPECTED_RULE_STRICT.get(attack)

    # clean windowed alerts: the same baseline inject() subtracts (cached after first use)
    reasons = testable_meters(ts, hours, attack, size)

    rows = []
    for j, mid in zip(js, meters):
        mid = D.meters[j]
        row = {"start": str(ts), "meter": mid, "detected": False, "judged_right": False,
               "judged_right_strict": False,
               "verdict": None, "subtype": None, "rule": None, "confidence": None,
               "expected_verdict": expected, "time_to_first_alert_h": np.nan,
               "time_to_first_alert_tstart_h": np.nan,
               "spill": 0, "phase_alerts": "", "phase_only": False, "in_suspects": False,
               "reason_not_testable": "ok"}
        reason = reasons.get(mid, "ok")
        if reason != "ok":
            row["reason_not_testable"] = reason
            rows.append(row)
            continue
        reset()
        res = inject(mid, attack, size=size, start=ts, hours=hours, use_iforest=False)
        new = res["alerts"]
        own = sorted((a for a in new if a.get("asset") == mid), key=lambda a: str(a.get("t_start")))
        others = [a for a in new if _METER_ASSET.match(str(a.get("asset", ""))) and a.get("asset") != mid]
        phase = sorted({str(a.get("rule")) for a in new
                        if not _METER_ASSET.match(str(a.get("asset", ""))) and a.get("rule")})
        row["spill"] = len(others)
        row["phase_alerts"] = ";".join(phase)
        row["phase_only"] = bool(phase) and not own
        row["in_suspects"] = _in_suspects(new, mid)
        if own:
            a = own[0]
            row.update(detected=True,
                       judged_right=bool(expected is not None and a.get("verdict") == expected),
                       judged_right_strict=bool(
                           strict is not None and (strict[0] is None or a.get("rule") == strict[0])
                           and (strict[1] is None or a.get("subtype") == strict[1])),
                       verdict=a.get("verdict"), subtype=a.get("subtype"), rule=a.get("rule"),
                       confidence=a.get("confidence"))
            det_at = a.get("detected_at") or a.get("t_start")
            row["time_to_first_alert_h"] = round(
                (pd.Timestamp(det_at) - ts).total_seconds() / 3600, 3)
            row["time_to_first_alert_tstart_h"] = round(
                (pd.Timestamp(a["t_start"]) - ts).total_seconds() / 3600, 3)
        else:
            row["reason_not_testable"] = "missed"
        rows.append(row)
    reset()

    df = pd.DataFrame(rows, columns=SELFTEST_COLUMNS)
    tested = df[~df.reason_not_testable.isin(["no_collected_readings", "alert_already_running"])]
    nt = df.reason_not_testable.value_counts().to_dict()
    summary = {
        "start": str(ts), "hours": hours, "attack": attack, "size": size,
        "n_meters": len(js),
        "tested": int(len(tested)),
        "judged_right": int((tested.judged_right == True).sum()),
        "judged_right_strict": int((tested.judged_right_strict == True).sum()),
        "detected_but_wrong_verdict": int(((tested.detected == True) & (tested.judged_right == False)).sum()),
        "missed": int((tested.reason_not_testable == "missed").sum()),
        "not_testable": {k: int(v) for k, v in nt.items()
                         if k in ("no_collected_readings", "alert_already_running")},
        "total_spill": int(tested.spill.sum()),
        "phase_level_only": int(tested.phase_only.sum()),
        "median_time_to_first_alert_h": float(tested.time_to_first_alert_h.median())
        if tested.time_to_first_alert_h.notna().any() else None,
        "runtime_seconds": round(time.perf_counter() - t_start_all, 2),
    }
    print(f"self_test {attack} size={size} @{ts} hours={hours}: "
          f"{summary['judged_right']}/{summary['tested']} judged right "
          f"({summary['judged_right_strict']} strict), "
          f"{summary['missed']} missed, not_testable={summary['not_testable']}, "
          f"spill={summary['total_spill']}, "
          f"median_tta={summary['median_time_to_first_alert_h']}h, "
          f"{summary['runtime_seconds']}s")
    if csv_path is not None:
        df.to_csv(csv_path, index=False)
    return summary, df


# ------------------------------------------------------------------ window cut
def cut_window(D: Data, R: Residuals, s: int, e: int):
    """Cut a [s, e) window out of a full-year (Data, Residuals) pair.

    Every array whose first dimension equals the year length is sliced -
    including arrays inside lists such as R.bal_groups (missing those causes a
    broadcast error in balance_flags). D.alarms.t is shifted by the window
    start; R.models is left uncut.
    """
    T = D.T
    Dw = _cut(D, s, e, T)
    Rw = _cut(R, s, e, T)
    al = Dw.alarms
    if al is not None and len(al):
        t = al["t"].to_numpy(dtype=np.int64) - s
        keep = (t >= 0) & (t < e - s)
        al = al.loc[keep].copy()
        al["t"] = t[keep]
        Dw.alarms = al
    return Dw, Rw


def _cut(obj, s: int, e: int, T: int):
    """Recursively slice every time-first array of length T; leave the rest."""
    if isinstance(obj, np.ndarray):
        return obj[s:e] if obj.ndim > 0 and obj.shape[0] == T else obj
    if isinstance(obj, pd.DatetimeIndex):
        return obj[s:e]
    if isinstance(obj, (pd.DataFrame, pd.Series)):
        return obj.iloc[s:e] if len(obj) == T else obj
    if isinstance(obj, dict):
        return {k: _cut(v, s, e, T) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return type(obj)(_cut(v, s, e, T) for v in obj)
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.replace(
            obj, **{f.name: _cut(getattr(obj, f.name), s, e, T)
                    for f in dataclasses.fields(obj)})
    return obj


# ------------------------------------------------------------------ internals
def _require() -> Data:
    if _D is None:
        raise RuntimeError("arena not loaded - call arena.load(data_dir) first")
    _check_sealed(_D)
    return _D


def _use_iforest_guard(use_iforest) -> None:
    if use_iforest:
        raise ValueError(
            "use_iforest=True is not supported in the Arena: the Isolation Forest is trained on "
            "the train split of the full year, and a 7-21 day window has no train rows.")


# The clean baseline (_residuals_clean, _clean_window, _year_alerts) is built lazily from
# _D. If D.m or D.h changed before that, the "clean" baseline would contain the change and
# the diff would hide its alerts. load() therefore seals the loaded state: every array is
# read-only (in-place writes raise) and the identity of each is recorded, so a replaced or
# added channel makes every Arena call raise. A hacked head is inject(head_shift=...).
_SEAL: dict | None = None


def _seal(D: Data) -> None:
    global _SEAL
    _SEAL = {}
    for part in ("m", "h"):
        chans = getattr(D, part)
        for a in chans.values():
            if isinstance(a, np.ndarray):
                a.flags.writeable = False
        _SEAL[part] = (id(chans), {c: id(a) for c, a in chans.items()})


def _check_sealed(D: Data) -> None:
    if _SEAL is None:
        return
    for part in ("m", "h"):
        chans = getattr(D, part)
        d_id, ids = _SEAL[part]
        if id(chans) != d_id or {c: id(a) for c, a in chans.items()} != ids or any(
                isinstance(a, np.ndarray) and a.flags.writeable for a in chans.values()):
            raise RuntimeError(
                f"arena: the loaded D.{part} was changed after load(); the clean baseline "
                "would no longer be clean. Use inject(head_shift=...) for a hacked head, "
                "or call arena.load() again.")


def _residuals_clean() -> Residuals:
    global _R_clean
    if _R_clean is None:
        _R_clean = features.residuals(_D)
    return _R_clean


def _intervals_per_day(D: Data) -> int:
    return int(round(86400 / (D.idx[1] - D.idx[0]).total_seconds()))


def _meter_index(meter, D: Data) -> int:
    if isinstance(meter, (int, np.integer)):
        j = int(meter)
        if not 0 <= j < D.H:
            raise IndexError(f"meter index {j} out of range (0..{D.H - 1})")
        return j
    mid = str(meter)
    if mid in D.meters:
        return D.meters.index(mid)
    digits = mid.lstrip("Mm")
    if digits.isdigit():
        cand = f"M{int(digits):03d}"
        if cand in D.meters:
            return D.meters.index(cand)
    raise KeyError(f"unknown meter {meter!r}; expected one of {D.meters[:3]}...")


def _attack_span(start, hours: float, D: Data) -> tuple[int, int]:
    step_min = (D.idx[1] - D.idx[0]).total_seconds() / 60
    if start is None:
        start = _DEFAULT_START
    s = int(start) if isinstance(start, (int, np.integer)) else int(D.idx.searchsorted(pd.Timestamp(start)))
    s = min(max(s, 0), D.T - 1)
    n = max(1, int(round(hours * 60 / step_min)))
    return s, min(s + n, D.T)


_BATCH_INTERVALS = 48        # 12 h in 15-min intervals; also a multiple of the
                             # 1 h / 4 h / 12 h batch sizes the detector uses


def _window_pre(attack: str | None, size, params: dict | None, ipd: int) -> int:
    """History the window must hold before the attack: a replay is recognized by comparing
    with the copied day, so its window reaches back that many days plus one. 0 otherwise.
    The detector compares lags up to replay_max_days only: a replay from further back reads no
    more history, and stretching for it would push the 21-day window off the attack."""
    if attack != "replay":
        return 0
    days = size if size is not None else (params or {}).get(
        "replayed_from_days_before", _DEFAULT_PARAM["replay"])
    return (min(int(days), detectors.Params().replay_max_days) + 1) * ipd


def _arena_window(s: int, e: int, T: int, ipd: int, pre: int = 0) -> tuple[int, int]:
    """7-21 day window around the attack [s, e), at least ~1 day margin each side.

    pre: intervals of history the window must also hold before s (replay only).

    w0 is snapped down to a multiple of 48 intervals so the detector's batch
    grid in the windowed run lands on the same wall-clock 00:00/12:00 boundaries
    as the full-year run - detected_at is then comparable across both."""
    if pre:
        w0, w1 = _arena_window(s, e, T, ipd)
        w0 = min(w0, max(0, s - pre))
        w0 -= int(w0 % _BATCH_INTERVALS)
        return w0, min(w1, w0 + 21 * ipd)
    span = e - s
    total = span + 2 * ipd
    if total < 7 * ipd:
        total = 7 * ipd
    elif total > 21 * ipd:
        total = 21 * ipd
    margin = max(0, (total - span) // 2) if span <= total else ipd
    w0 = max(0, s - margin)
    w1 = min(T, w0 + total)
    if w1 - w0 < total:
        w0 = max(0, w1 - total)
    shift = int(w0 % _BATCH_INTERVALS)
    if shift:
        w0 -= shift
        w1 = min(T, w1 + shift)
    # one extra batch of tail: detected_index clips at the window end, so an
    # alert near w1 would otherwise get a detected_at earlier than the real
    # batch boundary (observed: 06:00 instead of 12:00)
    w1 = min(T, w1 + _BATCH_INTERVALS)
    if w1 - w0 > 21 * ipd:
        w1 = w0 + 21 * ipd
    return w0, w1


def _events(attack: str, j: int, s: int, e: int, D: Data, rng, size, params, colluders=None) -> list[tuple]:
    """(k, meter, s, e, etype, params) tuples in the simulator's own format."""
    p = {**_DEFAULT_PARAMS.get(attack, {}), **params}
    key = _SIZE_PARAM.get(attack)
    if key:
        if size is not None:
            p[key] = int(size) if key in _INT_PARAMS else float(size)
        else:
            p.setdefault(key, _DEFAULT_PARAM[attack])
    if attack == "spike":
        p.setdefault("channel", size if isinstance(size, str) else "voltage_v")
    if attack == "coordinated_fdi":
        if colluders is not None and len(colluders):
            mets = sorted({_meter_index(m, D) for m in colluders} | {j})
            return [(0, m, s, e, attack, p) for m in mets]
        cands = np.flatnonzero(D.feeder == D.feeder[j])
        others = [int(m) for m in cands if m != j]
        k = min(6, len(cands))
        pick = (rng.choice(others, size=min(k - 1, len(others)), replace=False).tolist()
                if others else [])
        mets = sorted({int(m) for m in pick} | {j})
        return [(0, m, s, e, attack, p) for m in mets]
    return [(0, j, s, e, attack, p)]


def _apply_attack(D: Data, attack: str, j: int, s: int, e: int, rng, size, params,
                  colluders=None) -> tuple[Data, set[int]]:
    """Attack a COPY of the reported channels; returns a new Data (D.m untouched) and the homes
    attacked. A site without a substation meter rebuilds its stand-in head from the attacked readings."""
    ev = _events(attack, j, s, e, D, rng, size, params, colluders)
    sev = [t for t in ev if t[4] in SENSING_ATTACKS]
    rev = [t for t in ev if t[4] in REPORTING_ATTACKS]
    iev = [t for t in ev if t[4] in INVERTER_ATTACKS]
    bev = [t for t in ev if t[4] in BLIND_ATTACKS]

    meas = {c: D.m[c].copy() for c in D.m}
    meas["_hour"] = D.idx.hour.to_numpy()
    meas["_pf_frozen"] = np.zeros((D.T, D.H), bool)
    if sev:
        an.apply_sensing(sev, meas, rng)
        _fix_registers(meas, {t[1] for t in sev}, s, e, D)
    if bev:
        blind.apply_sensing(bev, meas, rng)
        # its registers are rebuilt the same way as the simulator's sensing faults
        _fix_registers(meas, {t[1] for t in bev if blind.CATALOG[t[4]]["layer"] == "sensing"}, s, e, D)

    rep = {c: meas[c].copy() for c in an.REPORT}
    rep["pv_power_kw"] = meas["pv_power_kw"].copy()
    if rev:
        an.apply_reporting(rev, rep, rng)
    if iev:
        an.apply_inverter(iev, rep)
    changes = {}
    if bev:
        ctx = {"batch_len": _batch_intervals(D), "collection_log": [], "alarms": []}
        blind.apply_reporting(bev, rep, rng, ctx)
        blind.apply_collection([_on_batch_grid(t, ctx["batch_len"]) for t in bev], rep, ctx)
        blind.apply_alarm(bev, ctx)
        changes = _head_end_changes(D, ctx)

    new_m = {c: rep[c] for c in D.m}
    # features.load always derives power_factor from P and Q; do the same here
    P, Q = new_m["active_power_kw"], new_m["reactive_power_kvar"]
    S = np.hypot(P, Q)
    new_m["power_factor"] = np.where(np.isnan(S), np.nan,
                                     np.where(S > 1e-4, np.abs(P) / np.maximum(S, 1e-9), 1.0))
    return features.rebuild_head(dataclasses.replace(D, m=new_m, **changes)), {t[1] for t in ev}


def _batch_intervals(D: Data) -> int:
    """Intervals in one load-profile collection batch (the concentrator's 12 h by default)."""
    hours = D.site.batch_hours if D.site is not None else 12
    return int(round(hours * _intervals_per_day(D) / 24))


def _on_batch_grid(t: tuple, batch: int) -> tuple:
    """The event's span shrunk to whole collection batches: the head-end loses a batch, never part of one."""
    k, m, s, e, etype, p = t
    s2 = -(-s // batch) * batch
    return (k, m, s2, max(s2, e // batch * batch), etype, p)


def _head_end_changes(D: Data, ctx: dict) -> dict:
    """What the head-end sees besides the readings: batches it failed to collect, and pushed alarms."""
    out = {}
    if ctx["collection_log"]:
        collected = D.collected.copy() if D.collected is not None else np.ones((D.T, D.H), bool)
        for r in ctx["collection_log"]:
            collected[r["start"]:r["end"], r["meter"]] = False
        out["collected"] = collected
    if ctx["alarms"]:
        new = pd.DataFrame([{"t": a["t"], "meter": a["meter"], "alarm": a["alarm"]} for a in ctx["alarms"]])
        out["alarms"] = pd.concat([D.alarms, new], ignore_index=True) if D.alarms is not None else new
    return out


HEAD_SHIFT_VARIANTS = ("phase", "feeder")
_PHASE_FP = re.compile(r"^F(\d+)-([ABC])$")


def _head_shift_spec(spec: dict, D: Data, j: int | None) -> dict:
    """Validate inject(head_shift=...) and fill its defaults."""
    if D.site is not None and not D.site.has_head:
        raise ValueError("head_shift needs a real head meter (site.head_meter != 'none')")
    spec = dict(spec)
    unknown = set(spec) - {"feeder_phase", "offset_v", "variant", "channels"}
    if unknown:
        raise ValueError(f"unknown head_shift keys {sorted(unknown)}")
    if "offset_v" not in spec:
        raise ValueError("head_shift needs offset_v (volts)")
    fp = spec.get("feeder_phase")
    if fp is None:
        if j is None:
            raise ValueError("head_shift with no meter needs feeder_phase")
        fp = f"F{int(D.feeder[j]) + 1}-{'ABC'[int(D.phase[j])]}"
    mm = _PHASE_FP.match(str(fp))
    if not mm:
        raise ValueError(f"feeder_phase must look like 'F1-A', got {fp!r}")
    fd, ph = int(mm.group(1)) - 1, "ABC".index(mm.group(2))
    variant = spec.get("variant", "phase")
    if variant not in HEAD_SHIFT_VARIANTS:
        raise ValueError(f"variant must be one of {HEAD_SHIFT_VARIANTS}, got {variant!r}")
    chans = tuple(spec.get("channels", ("voltage_v",)))
    bad = [c for c in chans if c not in D.h]
    if bad:
        raise ValueError(f"unknown head channels {bad}; head has {sorted(D.h)}")
    homes = [int(x) for x in np.flatnonzero((D.feeder == fd) & (D.phase == ph))]
    if not homes:
        raise ValueError(f"no homes on {fp}")
    return {"feeder_phase": str(fp), "fd": fd, "ph": ph, "offset_v": float(spec["offset_v"]),
            "variant": variant, "channels": chans, "homes": homes}


def _ramp(n: int) -> np.ndarray:
    """coordinated_fdi's ramp (sim/anomalies.apply_reporting): in and out over 4 intervals."""
    return np.minimum(1, np.minimum(np.arange(1, n + 1), np.arange(n, 0, -1)) / 4)


def _shifted_head(h: dict, hs: dict, s: int, e: int) -> dict:
    """A new head dict with hs['channels'] shifted over [s, e); h is not modified."""
    out = dict(h)
    d = hs["offset_v"] * _ramp(e - s)
    for c in hs["channels"]:
        a = np.array(h[c], dtype=float, copy=True)
        if hs["variant"] == "phase":
            a[s:e, hs["fd"], hs["ph"]] += d
        else:
            a[s:e, hs["fd"], :] += d[:, None]
        out[c] = a
    return out


def _fix_registers(m: dict, js, s: int, e: int, D: Data) -> None:
    """Sensing faults feed the energy registers (simulator: e = imp0 + cumsum of the measured
    interval energy): the register is the true count plus the energy the fault hid, inside the
    attack window and after it. The meter goes on from the lower count; snapping back to the true
    count would be a register jump at the attack's end that no real fault makes (a reporting attack
    does make it, so this is for sensing faults only: there the true register reappears)."""
    for j in js:
        P_new, P_old = m["active_power_kw"][:, j], D.m["active_power_kw"][:, j]
        for c, sign in (("energy_import_kwh", 1.0), ("energy_export_kwh", -1.0)):
            inc_new = np.nan_to_num(np.clip(sign * P_new[s:e], 0, None)) * 0.25
            inc_old = np.nan_to_num(np.clip(sign * P_old[s:e], 0, None)) * 0.25
            delta = np.cumsum(inc_new - inc_old)
            reg = D.m[c][:, j].astype(float)      # the true count, whatever the fault code wrote
            reg[s:e] += delta
            reg[e:] += delta[-1]
            m[c][:, j] = reg


def _clean_window(w0: int, w1: int, use_iforest: bool = False):
    key = (w0, w1, use_iforest)
    if key not in _clean_det:
        Dw, Rw = cut_window(_D, _residuals_clean(), w0, w1)
        det = detectors.detect(Dw, Rw, detectors.Params(), use_iforest=use_iforest)
        _clean_det[key] = (det.alerts, Dw, Rw)
    return _clean_det[key]


def _new_alerts(det_i, w0: int, w1: int, use_iforest: bool,
                attack_span: tuple | None = None, meters: set | None = None):
    """Alerts in the injected run that the clean run of the same window does not have.

    Time-aware diff (was: "(asset, rule) pair absent from clean", which masked an
    injected detection whenever the same asset+rule already alerted anywhere in
    the 7-21 day window). An injected alert is NEW when either
      - its [t_start, t_end] overlaps the attack span [start, start+hours), or
      - it starts after the injection start and is on an attacked meter itself
    AND no clean-run alert with the same (asset, rule) overlaps it in time.
    t_start/t_end are used (Timestamps; start_idx/end_idx are window-local).
    With attack_span=None (clean probe) every alert is a candidate, so a clean
    probe still returns zero new alerts.

    Edge case: a clean alert still RUNNING when the injection starts overlaps
    the injected alert in time, so the injected one is masked and the home
    reads as missed - self_test flags that situation beforehand as
    alert_already_running only when the clean alert overlaps the attack span.
    """
    cal, _, _ = _clean_window(w0, w1, use_iforest)
    ai = det_i.alerts
    if not len(ai):
        return ai
    ts = te = None
    if attack_span is not None:
        ts, te = attack_span
    cal_t0 = pd.to_datetime(cal.t_start) if len(cal) else None
    cal_t1 = pd.to_datetime(cal.t_end) if len(cal) else None
    keep = []
    for rec in ai.itertuples():
        a0, a1 = pd.Timestamp(rec.t_start), pd.Timestamp(rec.t_end)
        if ts is not None:
            overlaps = a0 < te and a1 > ts
            own_later = rec.asset in (meters or ()) and a0 > ts
            if not (overlaps or own_later):
                continue
        if len(cal):
            same = (cal.asset == rec.asset) & (cal.rule == rec.rule)
            if same.any() and ((cal_t0[same] < a1) & (cal_t1[same] > a0)).any():
                continue
        keep.append(rec.Index)
    return ai.loc[keep]


# ------------------------------------------------------------------ result
def _meta(meter_id, attack, size, s, e, hours, w0, w1, D, use_iforest, runtime, t_res):
    return {"meter": meter_id, "attack": attack, "size": size, "start": str(D.idx[s]),
            "hours": hours, "window_start": str(D.idx[w0]), "window_end": str(D.idx[w1 - 1]),
            "window_intervals": int(w1 - w0), "use_iforest": use_iforest,
            "residuals_seconds": round(t_res, 3), "runtime_seconds": round(runtime, 3)}


def _result(new: pd.DataFrame, meta: dict, D_rep: Data, j: int, w0: int, w1: int, D: Data) -> dict:
    t0 = time.perf_counter()
    if _conf_table is not None and len(new):
        new = calibrate.apply(new, _conf_table)   # measured per-rule confidence, not the prior
        if _conformal is not None:
            new = calibrate.apply_conformal(new, _conf_table, _conformal)   # A4 'I don't know'
    alerts = [_alert_dict(rec) for rec in new.to_dict("records")]
    routing = _route_all(alerts, _feeder_sizes(D))
    runtime = time.perf_counter() - t0
    meta = dict(meta)
    meta["runtime_seconds"] = round(runtime, 3)
    true_series = _series("true", D.meters[j], w0, w1, D)
    if true_series is None:
        meta["true_series_note"] = ("meters_true.parquet not found - "
                                    "true (pre-attack) series unavailable")
    return {"meta": meta, "alerts": alerts, "routing": routing,
            "true_series": true_series,
            "reported_series": _series("reported", D.meters[j], w0, w1, D_rep, j=j)}


_ALERT_EXTRA = ("max_abs_voltage_resid_v", "max_abs_identity_resid", "voltage_slope_v_per_day",
                "iforest_score", "pv_ratio_to_peers", "pv_ratio_change_1d", "gap_kw",
                "suspects", "oil_resid_c", "load_pu_max", "top_oil_estimate_c",
                "linked_rule_alert", "shap", "shap_top", "pv_status", "pv_resolved_at",
                "network_reference", "network_moved", "network_peers",
                "replayed_meter", "replay_lag_days", "replay_start",   # B6 evidence
                "prediction_set", "uncertain")                           # A4 conformal set


def _alert_dict(rec: dict) -> dict:
    rules = list(rec.get("rules_fired") or [])
    out = {k: _jsonable(rec.get(k)) for k in
           ("alert_id", "asset", "feeder", "phase", "rule", "subtype", "verdict",
            "confidence", "confidence_hand_set", "neighbors_affected",
            "t_start", "t_end", "detected_at")}
    out["rules_fired"] = rules
    out["novelty"] = None         # not computed: the Isolation Forest is off in the Arena
    # no second independent detector exists yet: a single-rule alert is not a
    # disagreement, so detectors_agree stays True (False would force T3 "detectors disagree")
    out["detectors_agree"] = True
    for k in _ALERT_EXTRA:
        v = rec.get(k)
        if v is None or v is pd.NaT or (np.isscalar(v) and not isinstance(v, str) and pd.isna(v)):
            continue                                  # absent: no key (not a silent 0)
        out[k] = int(v) if k == "replay_lag_days" else _jsonable(v)
    return out


def _route_all(alerts: list, feeder_sizes: dict) -> list:
    """Tier per alert. Each alert reaches the router as the dashboard's route_once sends it:
    incidents.alert_record -> Event.from_verdict, meters_on_feeder = meters on its feeder."""
    if not alerts:
        return []
    try:
        router, incidents, inst = _new_router()
    except Exception as exc:  # routing is best-effort; never block the demo
        return [{"alert_id": a["alert_id"], "tier": None, "rule": None,
                 "error": f"router unavailable: {exc}"} for a in alerts]
    out = []
    for a in alerts:
        try:
            ev, defaulted = _event(router, incidents, a, feeder_sizes)
            d = inst.route(ev, data_window={"assets": [str(a["asset"])],
                                            "start": a.get("t_start"), "end": a.get("t_end")})
            out.append({"alert_id": a["alert_id"], "tier": d.tier, "rule": d.rule,
                        "tier_description": router.TIERS.get(d.tier, ""),
                        "latency_ms": round(d.latency_ms, 3),
                        "router_inputs": {"correlated_meters": ev.correlated_meters,
                                          "confidence": ev.confidence, "uncertain": ev.uncertain,
                                          "novelty": ev.novelty, "detectors_agree": ev.detectors_agree},
                        "inputs_defaulted": defaulted})
        except Exception as exc:
            out.append({"alert_id": a["alert_id"], "tier": None, "rule": None,
                        "error": str(exc)})
    return out


# Router inputs the Arena cannot fill: Event.from_verdict keeps its default for each, and
# every routing entry lists them under "inputs_defaulted" so no default is silent.
ROUTER_INPUT_DEFAULTS = {
    "novelty": "no novelty score: the Isolation Forest is off in the Arena",
    "proposed_action": "no action proposer exists (default flag_reading)",
    "detectors_agree": "no second independent detector exists yet (default True)",
}


def _feeder_sizes(D: Data) -> dict:
    """{'F1': 24, ...}: meters per feeder label, as route_once counts them in meters.csv."""
    return {f"F{k + 1}": int((D.feeder == k).sum()) for k in np.unique(D.feeder)}


def _event(router, incidents, a: dict, sizes: dict):
    """(Event, inputs_defaulted) for one Arena alert."""
    row = pd.Series({**a, "neighbors_affected": np.nan if a.get("neighbors_affected") is None
                     else a["neighbors_affected"]})
    n_feeder = sizes.get(str(a.get("feeder")), 0)
    ev = router.Event.from_verdict(incidents.alert_record(row), meters_on_feeder=n_feeder,
                                   reasons=[f"rules_fired: {', '.join(a.get('rules_fired') or [])}"])
    defaulted = sorted(ROUTER_INPUT_DEFAULTS)
    if "uncertain" not in a:
        defaulted.append("uncertain")            # no conformal table loaded
    if a.get("neighbors_affected") is None or n_feeder == 0:
        defaulted.append("correlated_meters")    # = number of assets (1)
    return ev, defaulted


def _new_router():
    """(router module, incidents module, Router) - a new Router with an in-memory decision
    log per call, so the circuit breaker only sees one inject's alerts, as a site seeing one
    attack would. escalation/ is a sys.path dir, not a package."""
    esc = Path(__file__).resolve().parents[2] / "escalation"
    if str(esc) not in sys.path:
        sys.path.insert(0, str(esc))
    import incidents  # top-level modules: escalation/ is not a package
    import router
    from .provenance import detector_version
    inst = router.Router(esc / "policy.yaml", db_path=":memory:",
                         versions={"detector_version": detector_version()})
    return router, incidents, inst


def _series(kind: str, meter_id: str, w0: int, w1: int, D: Data, j: int | None = None) -> dict | None:
    idx = D.idx[w0:w1]
    out = {"t": [str(t) for t in idx]}
    if kind == "true":
        if not (_DATA_DIR / "meters_true.parquet").exists():
            return None                     # fresh clone: no ground-truth file, not a crash
        df = _true_frame()
        f = df[df.meter_id == meter_id].set_index("timestamp").reindex(idx)
        for c in SERIES_CHANNELS:
            out[c] = _col_list(f[c].to_numpy())
    else:
        jj = D.meters.index(meter_id) if j is None else j
        for c in SERIES_CHANNELS:
            if c in D.m:
                out[c] = _col_list(D.m[c][w0:w1, jj])
    return out


def _true_frame() -> pd.DataFrame:
    global _true_df
    if _true_df is None:
        _true_df = pd.read_parquet(_DATA_DIR / "meters_true.parquet",
                                   columns=["timestamp", "meter_id"] + SERIES_CHANNELS)
    return _true_df


def _col_list(col) -> list:
    return [None if not np.isfinite(v) else round(float(v), 6) for v in np.asarray(col, float)]


def _jsonable(o):
    if o is None or o is pd.NaT:
        return None
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.ndarray):
        return _jsonable(o.tolist())
    if isinstance(o, np.generic):
        return _jsonable(o.item())
    if isinstance(o, (pd.Timestamp, pd.Timedelta)):
        return o.isoformat()
    if isinstance(o, float) and (np.isnan(o) or np.isinf(o)):
        return None
    return o
