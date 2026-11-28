"""B2: confidence learns from operators."""
from pathlib import Path

import pandas as pd
import pytest

from router import Event, Router

POLICY = Path(__file__).with_name("policy.yaml")
# same shape as fitted_models.json "confidence_by_rule"
TABLE = {"k": 10, "cap": 0.97, "table": {
    "group_voltage_rise": {"single": {"n": 1, "correct": 0, "prior": 0.8, "confidence": 0.727},
                           "agree": {"n": 2, "correct": 2, "prior": 0.84, "confidence": 0.867}},
    "dropout": {"single": {"n": 105, "correct": 105, "prior": 0.97, "confidence": 0.97},
                "agree": {"n": 0, "correct": 0, "prior": 0.97, "confidence": 0.97}}}}


def router(db=":memory:"):
    return Router(POLICY, db, confidence_table=TABLE)


def ev(i, rule="group_voltage_rise", n_rules=1, subtype="drift", conf=0.727):
    return Event(f"A{i}", "data_quality", subtype, conf, rule=rule, n_rules=n_rules)


def decide(r, i, choice, **kw):
    r.route(ev(i, **kw))
    return r.operator_decision(f"A{i}", "op1", choice, "" if choice == "approve" else "not what happened")


def test_kind_is_rule_and_cell():
    assert ev(1).kind == "group_voltage_rise|single"
    assert ev(1, n_rules=3).kind == "group_voltage_rise|agree"
    assert Event("x", "data_quality", "bias", 0.9).kind == ""
    e = Event.from_verdict({"event_id": "x", "verdict": "data_quality", "confidence": 0.9, "rule": "dropout",
                            "evidence": {"rules_fired": ["dropout", "stuck"]}})
    assert e.kind == "dropout|agree"
    assert Event.from_verdict({"event_id": "y", "verdict": "data_quality", "confidence": 0.9, "rule": "dropout",
                               "rules_fired": "['dropout']"}).kind == "dropout|single"   # read back from a CSV


def test_one_override_moves_confidence_gradually_and_is_explained():
    r = router()
    decide(r, 1, "override")
    lc = r.learned_confidence("group_voltage_rise|single")
    assert lc["confidence"] == pytest.approx((0 + 0 + 10 * 0.8) / (1 + 1 + 10), abs=1e-3)    # 0.727 -> 0.667
    x = r.last_decision("A1")["payload"]["learning"][0]
    assert (x["old"], x["new"]) == (0.727, 0.667)
    assert x["old"] - x["new"] <= 1 / (1 + 10 + 1) + 1e-9            # never a jump: at most 1/(n+k+1)
    assert "0.727 -> 0.667" in x["why"] and "overrode" in x["why"]
    assert r.verify_log()


def test_many_decisions_pull_confidence_toward_reality():
    r = router()
    for i in range(40):                     # the rule is right 58 % of the time
        decide(r, i, "approve" if i % 12 < 7 else "override")
    c = r.learned_confidence("group_voltage_rise|single")["confidence"]
    assert 0.58 <= c < 0.65                 # from 0.727 toward 0.58, still pulled a little by the prior


def test_well_measured_rule_barely_moves():
    r = router()
    decide(r, 1, "override", rule="dropout", subtype="dropout", conf=0.97)
    assert r.learned_confidence("dropout|single")["confidence"] > 0.95       # 105 alerts behind it


def test_counts_survive_a_restart(tmp_path):
    db = tmp_path / "log.sqlite"
    decide(router(db), 1, "override")
    r2 = router(db)                          # a dashboard refresh builds a new router
    lc = r2.learned_confidence("group_voltage_rise|single")
    assert (lc["approved"], lc["overridden"], lc["confidence"]) == (0, 1, 0.667)


def test_overridden_twice_sends_the_next_similar_alert_to_a_person():
    r = router()
    decide(r, 1, "override")
    assert r.decide(ev(9))[1] != "operators overrode this kind of alert twice"     # once is not enough
    decide(r, 2, "override")
    assert r.last_decision("A2")["payload"]["learning"][0]["next_goes_to_person"] is True
    assert r.decide(ev(3))[:2] == ("T3", "operators overrode this kind of alert twice")
    # the same rule in its other cell, or another rule, is not affected
    assert r.decide(ev(4, n_rules=2))[1] != "operators overrode this kind of alert twice"
    # an approval in between resets it
    decide(r, 5, "approve")
    assert r.decide(ev(6))[1] != "operators overrode this kind of alert twice"


def test_an_incident_counts_once_not_once_per_alert():
    r = router()
    r.route_incident("I1", [ev(i) for i in range(24)], assets=["M001"])
    r.operator_decision("I1", "op1", "override", "no voltage rise, sensor checked")
    lc = r.learned_confidence("group_voltage_rise|single")
    assert lc["overridden"] == 1 and lc["confidence"] == 0.667


def test_a_changed_mind_replaces_the_earlier_decision():
    r = router()
    decide(r, 1, "approve")
    r.operator_decision("A1", "op1", "override", "looked again: wrong verdict")
    lc = r.learned_confidence("group_voltage_rise|single")
    assert (lc["approved"], lc["overridden"]) == (0, 1)


def test_escalate_and_undo_teach_nothing():
    r = router()
    r.route(ev(1))
    r.operator_decision("A1", "op1", "escalate")
    assert r.learned_confidence("group_voltage_rise|single")["approved"] == 0
    assert r.operator_feedback() == {}


def test_routing_uses_the_learned_confidence():
    r = router()
    decide(r, 1, "approve")
    r.route(ev(2))
    used = r.last_decision("A2", "ai")["payload"]["alert_confidence"]["A2"]
    assert used == r.learned_confidence("group_voltage_rise|single")["confidence"] != 0.727


def test_without_a_table_confidence_stays_but_overrides_still_count():
    r = Router(POLICY)
    for i in (1, 2):
        r.route(ev(i, conf=0.95))
        r.operator_decision(f"A{i}", "op1", "override", "wrong")
    assert r.learned_confidence("group_voltage_rise|single") is None
    assert r.last_decision("A2", "ai")["payload"]["alert_confidence"]["A2"] == 0.95
    assert r.decide(ev(3, conf=0.95))[:2] == ("T3", "operators overrode this kind of alert twice")
    assert r.verify_log()


REPORT = Path(__file__).parents[1] / "results" / "operator_learning_report.csv"


@pytest.mark.skipif(not REPORT.exists(), reason="no report yet")
def test_report_keeps_calibration_under_target_and_pulls_the_bad_rule_down():
    rep = pd.read_csv(REPORT)
    h = rep[rep.section == "headline"].set_index("name").value.astype(float)
    assert h["ece_after"] <= 0.08
    assert h["gvr_single_stated_after_mean"] < h["gvr_single_stated_before"]
    assert h["largest_single_step"] <= 1 / 11 + 1e-9
