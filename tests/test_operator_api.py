"""The operator desk behind the twin's Operator view (app/operator_api.py)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "escalation")]
import operator_api as ops  # noqa: E402

INCIDENT = "AL00223"   # the incident the dashboard's own decision test uses


def test_tier_reason_words_router_rules():
    T = ops.load_templates()
    assert ops.tier_reason("confidence 0.91 >= 0.85", T, "en") != "confidence 0.91 >= 0.85"
    assert ops.tier_reason("a rule nobody wrote", T, "en") == "a rule nobody wrote"


@pytest.fixture(scope="module")
def desk(tmp_path_factory):
    if not (ROOT / "results" / "alerts.csv").exists():
        pytest.skip("no results")
    return ops.OperatorDesk(ROOT / "data", ROOT / "results", tmp_path_factory.mktemp("state"))


@pytest.fixture
def fresh(desk, tmp_path):
    """The loaded desk on an empty decision log, so tests never share a log or touch app/state."""
    desk.state_dir = tmp_path
    return desk


def test_queue_lists_every_incident_newest_first(desk):
    q = desk.queue()
    rows = q["incidents"]
    assert len(rows) == len(desk.incidents)
    assert q["nAlerts"] == len(desk.alerts)
    detected = [r["detectedAt"] for r in rows if r["detectedAt"]]
    assert detected == sorted(detected, reverse=True)
    row = next(r for r in rows if r["id"] == INCIDENT)
    assert row["headline"] and row["verdict"] in ("grid_event", "equipment_fault", "data_quality")
    assert set(row["meters"]) <= set(row["assets"])
    json.dumps(q, allow_nan=False)   # the server sends strict JSON


def test_opening_an_incident_routes_and_logs_it_once(fresh):
    from router import TIERS
    first = fresh.incident(INCIDENT)
    again = fresh.incident(INCIDENT)
    assert first["routing"]["tier"] in TIERS
    assert [r["actor"] for r in again["history"]["rows"]] == ["ai"]
    assert again["history"]["logOk"] is True
    assert (fresh.state_dir / "snapshots" / f"{INCIDENT}.csv.gz").exists()


def test_incident_carries_what_the_dashboard_shows(fresh):
    d = fresh.incident(INCIDENT)
    f = d["focus"]
    assert f["explanation"]["headline"] and f["explanation"]["saw"]
    assert f["evidence"] and {"rule", "measured", "allowed"} <= set(f["evidence"][0])
    s = f["signal"]
    assert s["t"] and s["series"] and s["unit"]
    assert all(len(v) == len(s["t"]) for v in s["series"].values())
    assert s["span"][0] in s["t"] and s["span"][1] in s["t"]   # the shaded span sits on chart times
    json.dumps(d, allow_nan=False)


def test_override_needs_a_reason_and_lands_in_the_chained_log(fresh):
    fresh.incident(INCIDENT)
    with pytest.raises(ops.Refused):
        fresh.decide(INCIDENT, "op-demo", "override", "  ")
    out = fresh.decide(INCIDENT, "op-demo", "override", "meter replaced yesterday")
    assert out["logged"] == "override"
    rows = out["history"]["rows"]
    assert [r["actor"] for r in rows] == ["ai", "operator:op-demo"]
    assert rows[1]["reason"] == "meter replaced yesterday"
    assert out["history"]["logOk"] is True
    json.dumps(out, allow_nan=False)


def test_deciding_before_opening_routes_first(fresh):
    out = fresh.decide(INCIDENT, "op-demo", "approve")
    assert [r["actor"] for r in out["history"]["rows"]] == ["ai", "operator:op-demo"]


def test_unknown_incident_choice_or_operator_is_refused(fresh):
    with pytest.raises(ops.UnknownIncident):
        fresh.incident("AL99999")
    with pytest.raises(ops.Refused):
        fresh.decide(INCIDENT, "op-demo", "delete")
    with pytest.raises(ops.Refused):
        fresh.decide(INCIDENT, "", "approve")


class FakeDesk:
    """Answers like OperatorDesk without loading a year."""

    def __init__(self):
        self.calls = []

    def queue(self):
        return {"incidents": [], "nAlerts": 0}

    def incident(self, incident_id, alert_id=None):
        self.calls.append(("incident", incident_id, alert_id))
        if incident_id != INCIDENT:
            raise ops.UnknownIncident(incident_id)
        return {"id": incident_id}

    def decide(self, incident_id, operator, choice, reason=""):
        self.calls.append(("decide", incident_id, operator, choice, reason))
        if choice == "override" and not reason:
            raise ops.Refused("Write a reason before overriding.")
        return {"logged": choice}


class FakeDesks(ops.Desks):
    """Desks with fake desks already in place; nothing is read from disk."""

    def __init__(self, ready=("n1",), errors=None):
        super().__init__({"n1": {"label": "Neighborhood 1"}, "n2": {"label": "Neighborhood 2"}})
        self.desks = {nid: FakeDesk() for nid in ready}
        self.errors = dict(errors or {})


def call(desks, method, path, body=None):
    return ops.respond(desks, method, path, b"" if body is None else json.dumps(body).encode())


def test_status_lists_each_neighborhood():
    status, body = call(FakeDesks(errors={"n2": "FileNotFoundError: meters.parquet"}), "GET", "/ops/status")
    assert status == 200
    assert body["neighborhoods"] == [
        {"id": "n1", "label": "Neighborhood 1", "ready": True, "error": None},
        {"id": "n2", "label": "Neighborhood 2", "ready": False, "error": "FileNotFoundError: meters.parquet"}]


def test_queue_waits_for_its_neighborhood():
    assert call(FakeDesks(), "GET", "/ops/n1/queue") == (200, {"incidents": [], "nAlerts": 0})
    status, body = call(FakeDesks(), "GET", "/ops/n2/queue")
    assert (status, body["error"]) == (503, "Neighborhood 2 is still loading.")
    assert call(FakeDesks(), "GET", "/ops/n9/queue")[0] == 404


def test_incident_passes_the_focused_alert():
    desks = FakeDesks()
    assert call(desks, "GET", f"/ops/n1/incidents/{INCIDENT}?alert=AL00224")[0] == 200
    assert desks.desks["n1"].calls == [("incident", INCIDENT, "AL00224")]
    assert call(desks, "GET", "/ops/n1/incidents/AL99999")[0] == 404


def test_decisions_and_refusals():
    desks = FakeDesks()
    path = f"/ops/n1/incidents/{INCIDENT}/decision"
    ok = call(desks, "POST", path, {"operator": "op-demo", "choice": "approve", "reason": ""})
    assert ok == (200, {"logged": "approve"})
    status, body = call(desks, "POST", path, {"operator": "op-demo", "choice": "override"})
    assert (status, body["error"]) == (400, "Write a reason before overriding.")
    assert ops.respond(desks, "POST", path, b"not json")[0] == 400
    assert call(desks, "POST", path, ["a list"])[0] == 400
    assert call(desks, "GET", path)[0] == 404
