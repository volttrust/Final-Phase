"""A4: split conformal "I don't know" verdict (volttrust.detect.calibrate)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from volttrust.detect import calibrate as C

ROOT = Path(__file__).resolve().parents[1]
CAL = {"table": {}}     # empty table: other rules fall back to their hand-set confidence


def _alerts(rows):
    """rows: (rule, verdict, confidence, rules_fired, true verdict or None, split)."""
    al = pd.DataFrame([{"alert_id": f"A{i}", "rule": r, "verdict": v, "confidence": c, "rules_fired": f,
                        "matched_event": None if t is None else f"E{i}", "start_idx": i}
                       for i, (r, v, c, f, t, _) in enumerate(rows)])
    res = pd.DataFrame({"event_id": [f"E{i}" for i, row in enumerate(rows) if row[4]],
                        "verdict": [row[4] for row in rows if row[4]]})
    split = np.array([row[5] for row in rows])
    return al, res, split


def test_scores_sum_to_one_and_follow_other_fired_rules():
    al, _, _ = _alerts([("group_voltage_drop", "equipment_fault", 0.6,
                         ["group_voltage_drop", "voltage_offset"], None, "val")])
    p = C.verdict_scores(al, CAL)[0]
    assert p.sum() == pytest.approx(1)
    g, e, d = (p[C.VERDICTS.index(v)] for v in C.VERDICTS)
    assert e == pytest.approx(0.6)
    assert d > g          # voltage_offset (a data rule) also fired: data_quality is the likelier other verdict


def test_quantile_is_the_finite_sample_conformal_one():
    s = np.arange(1, 20) / 20          # 19 scores
    assert C._quantile(s, 0.1) == pytest.approx(s[17])    # ceil(20 * 0.9) = 18th smallest
    assert C._quantile(s[:5], 0.1) == float("inf")        # too few to promise 90 %


def test_fit_uses_only_the_window_and_flags_the_rule_that_mixes_verdicts():
    rows = []
    # a reliable rule: always right
    rows += [("dropout", "data_quality", 0.97, ["dropout"], "data_quality", "val")] * 30
    # a rule that is right only 70 % of the time in the validation months
    rows += [("head_mv_step", "grid_event", 0.8, ["head_mv_step"], "grid_event", "val")] * 21
    rows += [("head_mv_step", "grid_event", 0.8, ["head_mv_step"], "data_quality", "val")] * 9
    # test months: all wrong. They must not change the fit.
    rows += [("dropout", "data_quality", 0.97, ["dropout"], "grid_event", "test")] * 30
    al, res, split = _alerts(rows)
    conf = C.fit_conformal(al, res, split, CAL, window="val")
    assert conf["calibration_alerts"] == 60
    assert conf["mistakes"]["head_mv_step"] == {"data_quality": 9}
    out = C.apply_conformal(al, CAL, conf)
    assert not out[out.rule == "dropout"].uncertain.any()
    mv = out[out.rule == "head_mv_step"]
    assert mv.uncertain.all() and set(mv.prediction_set.iloc[0]) == {"grid_event", "data_quality"}
    # coverage on the validation months reaches the target
    rep = C.conformal_report(out, res, split, ("val",))
    assert rep["coverage"] >= 0.9
    assert rep["accuracy_not_uncertain"] == 1.0
    # the test months were not used: the same fit, with the test rows removed, gives the same thresholds
    keep = split == "val"
    al2, res2, split2 = _alerts([r for r, k in zip(rows, keep) if k])
    assert C.fit_conformal(al2, res2, split2, CAL, window="val")["thresholds"] == conf["thresholds"]


def test_set_is_never_empty_and_always_holds_the_alert_verdict():
    rows = [("dropout", "data_quality", 0.97, ["dropout"], "data_quality", "val")] * 30
    rows += [("iforest", "data_quality", 0.3, ["iforest"], None, "test")]      # very low confidence
    al, res, split = _alerts(rows)
    out = C.apply_conformal(al, CAL, C.fit_conformal(al, res, split, CAL))
    assert all(len(s) >= 1 and v in s for s, v in zip(out.prediction_set, out.verdict))


def test_ece_is_unchanged_by_the_conformal_step():
    """A4 adds a set, it does not move the stated confidence."""
    rows = [("dropout", "data_quality", 0.9, ["dropout"], "data_quality", "val")] * 20
    al, res, split = _alerts(rows)
    out = C.apply_conformal(al, CAL, C.fit_conformal(al, res, split, CAL))
    assert (out.confidence == al.confidence).all()


@pytest.mark.skipif(not (ROOT / "results" / "conformal_report.csv").exists(), reason="no report yet")
def test_report_meets_coverage_and_leaves_calibration_as_the_detector_stated_it():
    """Seed 42's own calibration error is 0.083, just over the 0.08 target (README results table);
    the target is met once confidence learns from operators."""
    rep = pd.read_csv(ROOT / "results" / "conformal_report.csv")
    test = rep[rep.months == "test"].set_index("metric").value
    assert float(test["coverage"]) >= 0.9
    summary = json.loads((ROOT / "results" / "summary.json").read_text())
    assert float(test["ece_all"]) == pytest.approx(summary["confidence"]["test_months"]["ece_after"], abs=1e-3)
    learn = pd.read_csv(ROOT / "results" / "operator_learning_report.csv")
    learned = learn[learn.section == "headline"].set_index("name").value
    assert float(learned["ece_after"]) <= 0.08
    t = json.loads((ROOT / "results" / "conformal_table.json").read_text())
    assert t["window"] == "val" and t["target_coverage"] == 0.9
