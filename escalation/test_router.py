from pathlib import Path

import pytest

from router import Event, Router

POLICY = Path(__file__).with_name("policy.yaml")


@pytest.fixture
def r():
    return Router(POLICY)


@pytest.mark.parametrize("event,tier", [
    (Event("a", "data_quality", "sensor_drift", 0.95), "T1"),
    (Event("b", "data_quality", "sensor_drift", 0.75), "T2"),
    (Event("c", "data_quality", "sensor_drift", 0.50), "T3"),
    (Event("d", "data_quality", "sensor_drift", 0.20), "T0"),
    (Event("e", "grid_event", "surge", 0.95), "T2"),
    (Event("f", "grid_event", "surge", 0.60), "T3"),
    (Event("f2", "grid_event", "sag", 0.10), "T3"),
    (Event("f3", "equipment_fault", "transformer_overheat", 0.90), "T2"),
    (Event("f4", "equipment_fault", "phase_loss", 0.70), "T3"),
    (Event("f5", "data_quality", "bias", 0.99, uncertain=True), "T3"),
    (Event("f6", "data_quality", "theft", 0.99), "T3"),
    (Event("f7", "data_quality", "under_reporting", 0.99), "T3"),
    (Event("f8", "data_quality", "over_reporting", 0.95), "T1"),
    (Event("g", "data_quality", "falsified", 0.99), "T3"),
    (Event("g2", "data_quality", "replayed", 0.99), "T3"),   # B6: a replayed feed is an accusation
    (Event("h", "data_quality", "x", 0.99, novelty=0.9), "T3"),
    (Event("i", "data_quality", "x", 0.99, detectors_agree=False), "T3"),
    (Event("j", "grid_event", "outage", 0.99, proposed_action="load_shedding"), "T3"),
    (Event("k", "data_quality", "x", 0.99, customers_affected=50), "T3"),
    (Event("l", "grid_event", "overvoltage_trip", 0.5), "T4"),
    (Event("g1", "data_quality", "energy_gap", 0.97, correlated_meters=1), "T3"),
    (Event("g2", "equipment_fault", "pv_aging_inspect", 0.97), "T3"),
    (Event("u1", "data_quality", "unusual_pattern", 0.91), "T2"),    # forest alerts never act silently
    (Event("d1", "equipment_fault", "pv_soiling_likely", 0.55), "T2"),   # dust notifies the owner
    (Event("d2", "equipment_fault", "pv_soiling_likely", 0.55, correlated_meters=6), "T3"),   # ... unless a hard rule applies
])
def test_routing(r, event, tier):
    assert r.route(event).tier == tier


def test_safe_mode_sends_everything_to_human(r):
    r.policy["safe_mode"] = True
    assert r.route(Event("a", "data_quality", "sensor_drift", 0.99)).tier == "T3"


def test_circuit_breaker(r):
    limit = r.policy["circuit_breaker"]["max_auto_actions"]
    for i in range(limit):
        assert r.route(Event(f"e{i}", "data_quality", "drift", 0.95)).tier == "T1"
    assert r.route(Event("over", "data_quality", "drift", 0.95)).tier == "T3"


def test_override_needs_reason(r):
    with pytest.raises(ValueError):
        r.operator_decision("a", "op", "override")


def test_log_tamper_detected(r):
    r.route(Event("a", "data_quality", "drift", 0.95))
    r.route(Event("b", "data_quality", "drift", 0.95))
    assert r.verify_log()
    r.db.execute("UPDATE decision_log SET tier='T0' WHERE event_id='a'")
    assert not r.verify_log()


def test_latency_under_budget(r):
    d = r.route(Event("a", "data_quality", "drift", 0.95))
    assert d.latency_ms < 1000


def test_from_goal1_verdict(r):
    rec = {"event_id": "x", "assets": ["meter_017"], "verdict": "data_quality",
           "subtype": "bias", "confidence": 0.93,
           "evidence": {"rules_fired": ["voltage_peer_offset"], "neighbors_affected": 0.02}}
    assert r.route(Event.from_verdict(rec)).tier == "T1"
    rec["evidence"]["neighbors_affected"] = 0.6        # 30 of 50 meters -> human
    assert r.route(Event.from_verdict(rec)).tier == "T3"


# ---- A2: hard triggers fire from real alert records ---------------------------
BASE = {"event_id": "v", "assets": ["M017"], "verdict": "data_quality", "subtype": "bias",
        "confidence": 0.93, "evidence": {"neighbors_affected": 0.02}}


@pytest.mark.parametrize("extra,rule", [
    ({"uncertain": True}, "conformal set uncertain"),
    ({"prediction_set": ["data_quality", "equipment_fault"]}, "conformal set uncertain"),
    ({"novelty": 0.9}, "novel pattern"),
    ({"detectors_agree": False}, "detectors disagree"),
    ({"detectors_agree": "False"}, "detectors disagree"),           # as read back from a CSV
    ({"customers_affected": 40}, "impact above auto limit"),
    ({"evidence": {"neighbors_affected": 0.02, "gap_kw": -80.0}}, "impact above auto limit"),
    ({"kw_affected": 120.0}, "impact above auto limit"),
    ({"proposed_action": "isolate_section"}, "physical grid action"),
])
def test_from_verdict_fills_every_hard_trigger_field(r, extra, rule):
    d = r.route(Event.from_verdict({**BASE, **extra}))
    assert (d.tier, d.rule) == ("T3", rule)


def test_from_verdict_missing_inputs_use_safe_defaults(r):
    nan = float("nan")       # what a pandas row holds for a column Detection has not filled yet
    e = Event.from_verdict({**BASE, "novelty": nan, "detectors_agree": None, "kw_affected": nan})
    assert (e.uncertain, e.novelty, e.detectors_agree, e.kw_affected, e.proposed_action) == \
        (False, 0.0, True, 0.0, "flag_reading")
    assert e.customers_affected == 1
    assert r.route(e).tier == "T1"


# ---- A2: timeouts and undo window are enforced and logged --------------------
class Clock:
    def __init__(self):
        self.t = 1_700_000_000.0

    def __call__(self):
        return self.t


def test_unanswered_t3_falls_back_to_safe_default_after_timeout():
    clk = Clock()
    r = Router(POLICY, clock=clk)
    r.route(Event("g", "grid_event", "surge", 0.60))            # T3, 5 min timeout
    r.route(Event("q", "data_quality", "drift", 0.50))          # T3, 60 min timeout
    r.route(Event("a", "grid_event", "surge", 0.60))            # T3, answered in time
    r.operator_decision("a", "op1", "approve")
    clk.t += 4 * 60
    assert r.expire_timeouts() == []
    clk.t += 2 * 60                                             # 6 min: grid event expired
    assert r.expire_timeouts() == ["g"]
    last = r.history("g")[-1]
    assert (last["actor"], last["rule"]) == ("system", "timeout: safe default")
    assert last["payload"]["action"] == r.policy["timeout_safe_action"]
    assert r.expire_timeouts() == []                            # logged once only
    clk.t += 60 * 60
    assert r.expire_timeouts() == ["q"]
    assert [x["actor"] for x in r.history("a")] == ["ai", "operator:op1"]
    assert r.verify_log()


def test_undo_refused_after_window_and_logged():
    clk = Clock()
    r = Router(POLICY, clock=clk)
    r.route(Event("s1", "equipment_fault", "pv_soiling", 0.55))    # T2, owner notified
    r.route(Event("s2", "equipment_fault", "pv_soiling", 0.55))
    clk.t += 10 * 60
    assert r.operator_decision("s1", "op1", "undo", "owner already cleaned") == "undo"
    clk.t += 6 * 60                                                # 16 min after s2 acted
    assert r.operator_decision("s2", "op1", "undo", "owner already cleaned") == "undo_refused"
    row = r.history("s2")[-1]
    assert row["rule"] == "undo_refused" and row["payload"]["minutes_since_action"] == 16.0
    assert r.verify_log()


# ---- A2: circuit breaker counts from the SQLite log, survives a new Router ---
def test_circuit_breaker_survives_a_new_router(tmp_path):
    db = tmp_path / "log.sqlite"
    limit = Router(POLICY, db).policy["circuit_breaker"]["max_auto_actions"]
    for i in range(limit):     # a new router per decision, like each dashboard rerun
        assert Router(POLICY, db).route(Event(f"e{i}", "data_quality", "drift", 0.95)).tier == "T1"
    d = Router(POLICY, db).route(Event("over", "data_quality", "drift", 0.95))
    assert (d.tier, d.rule) == ("T3", "automation circuit breaker")
    assert Router(POLICY, db).verify_log()


def test_circuit_breaker_window_expires():
    clk = Clock()
    r = Router(POLICY, clock=clk)
    cb = r.policy["circuit_breaker"]
    for i in range(cb["max_auto_actions"]):
        r.route(Event(f"e{i}", "data_quality", "drift", 0.95))
    assert r.route(Event("over", "data_quality", "drift", 0.95)).tier == "T3"
    clk.t += cb["window_minutes"] * 60 + 1
    assert r.auto_actions_in_window() == 0
    assert r.route(Event("later", "data_quality", "drift", 0.95)).tier == "T1"


# ---- what each decision records ----------------------------------------------
VERSIONS = {"calibration_version": "2026-10-13 table:abcd1234", "detector_version": "volttrust 0.1.0 detect:x"}
WINDOW = {"alert_asset": "M037", "feeder": "F2", "phase": "A", "assets": ["M036", "M037"],
          "start": "2025-05-09 06:00:00", "end": "2025-05-10 12:00:00"}


def test_every_row_records_versions_window_and_snapshot(tmp_path):
    from router import SnapshotStore
    r = Router(POLICY, versions=VERSIONS)
    ref = SnapshotStore(tmp_path).save("a", b"timestamp,meter_id,voltage_v\n2025-05-10,M037,231.0\n")
    r.route(Event("a", "data_quality", "drift", 0.95), data_window=WINDOW, snapshot_ref=ref)
    r.operator_decision("a", "op1", "approve")
    rows = r.history("a")
    assert [x["actor"] for x in rows] == ["ai", "operator:op1"]
    for x in rows:   # the operator row points at the same readings the AI routed on
        p = x["payload"]
        assert p["calibration_version"] == VERSIONS["calibration_version"]
        assert p["detector_version"] == VERSIONS["detector_version"]
        assert p["data_window"] == WINDOW
        assert p["snapshot_ref"]["sha256"] == ref["sha256"]
    assert r.verify_log()


def test_deleting_a_snapshot_keeps_the_chain_and_tampering_is_caught(tmp_path):
    from router import SnapshotStore
    store = SnapshotStore(tmp_path)
    r = Router(POLICY, versions=VERSIONS)
    ref = store.save("a", b"x,y\n1,2\n")
    r.route(Event("a", "data_quality", "drift", 0.95), data_window=WINDOW, snapshot_ref=ref)
    assert store.load(ref) == b"x,y\n1,2\n"
    Path(ref["path"]).write_bytes(Path(store.save("b", b"x,y\n1,3\n")["path"]).read_bytes())
    with pytest.raises(ValueError):          # edited readings no longer match the log
        store.load(ref)
    Path(ref["path"]).unlink()               # 1-year retention: raw readings go, the chain stays
    assert r.verify_log()


def test_log_refuses_anything_but_meter_numbers():
    r = Router(POLICY)
    with pytest.raises(ValueError):
        r.route(Event("a", "data_quality", "drift", 0.95),
                data_window={**WINDOW, "assets": ["Mohamed Ben Ali, Rue 12"]})


# ---- A4: the conformal "I don't know" verdict -------------------------------------
@pytest.mark.parametrize("extra,uncertain", [
    ({"uncertain": "True"}, True),                                       # as read back from a CSV
    ({"uncertain": "False"}, False),                                     # bool("False") would be True
    ({"uncertain": False, "prediction_set": "grid_event;data_quality"}, True),
    ({"prediction_set": "['data_quality', 'equipment_fault']"}, True),
    ({"prediction_set": "data_quality"}, False),                         # one verdict: sure
    ({"prediction_set": ["data_quality"]}, False),
    ({"uncertain": float("nan")}, False),                                # missing input: safe default
])
def test_from_verdict_reads_conformal_set_from_csv(extra, uncertain):
    assert Event.from_verdict({**BASE, **extra}).uncertain is uncertain


def test_uncertain_alert_goes_to_a_person_even_when_confident(r):
    sure = r.route(Event.from_verdict({**BASE, "event_id": "s", "confidence": 0.97,
                                       "prediction_set": ["data_quality"], "uncertain": False}))
    unsure = r.route(Event.from_verdict({**BASE, "event_id": "u", "confidence": 0.97,
                                         "prediction_set": ["grid_event", "data_quality"], "uncertain": True}))
    assert sure.tier == "T1"
    assert (unsure.tier, unsure.rule) == ("T3", "conformal set uncertain")


def test_uncertain_reason_reads_more_than_one_verdict_in_both_languages():
    import yaml
    t = yaml.safe_load((Path(__file__).parents[1] / "app" / "templates.yaml").read_text(encoding="utf-8"))
    assert t["router_reasons"]["conformal set uncertain"] == {
        "en": "more than one verdict possible", "fr": "plusieurs verdicts possibles"}


def test_two_writers_on_one_log_never_fork_the_chain(tmp_path):
    """Streamlit and the twin's console are two processes on one log: a row written by one between the
    other's read of the last hash and its insert must not leave two rows chained to the same parent."""
    import threading

    db = tmp_path / "decision_log.sqlite"
    a = Router(POLICY, db)
    a.log("seed", "ai", "T1", "seed", {})
    errors = []

    def rival():   # its own connection, as the other process has
        try:
            Router(POLICY, db).log("from-b", "ai", "T1", "b", {})
        except Exception as e:
            errors.append(e)

    other = threading.Thread(target=rival)

    def clock_with_a_rival_write():
        # Router.log asks the time after it has read the last hash: let the other writer in right here
        other.start()
        other.join(timeout=1.0)
        return 1.0

    a.clock = clock_with_a_rival_write
    a.log("from-a", "ai", "T1", "a", {})
    other.join()
    assert not errors
    assert len(a.history("from-b")) == 1
    assert a.verify_log()
