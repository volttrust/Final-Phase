"""B1: incident grouping and incident routing."""
from pathlib import Path

import pandas as pd
import pytest

import incidents as I
from router import Event, Router

POLICY = Path(__file__).with_name("policy.yaml")


def _al(rows):
    """rows: (alert_id, feeder, verdict, subtype, start, minutes, asset[, uncertain])."""
    out = []
    for r in rows:
        aid, feeder, verdict, subtype, start, minutes, asset = r[:7]
        t0 = pd.Timestamp(start)
        out.append({"alert_id": aid, "feeder": feeder, "verdict": verdict, "subtype": subtype, "asset": asset,
                    "t_start": t0, "t_end": t0 + pd.Timedelta(minutes=minutes), "detected_at": t0,
                    "confidence": 0.9, "neighbors_affected": 0.0, "uncertain": r[7] if len(r) > 7 else False})
    return pd.DataFrame(out)


def test_sag_seen_by_20_meters_is_one_incident():
    al = _al([(f"AL{i:05d}", "F1", "grid_event", "sag", f"2025-08-01 06:{i:02d}", 30, f"M{i:03d}")
              for i in range(1, 21)])
    inc = I.group(al)
    assert inc.nunique() == 1 and inc.iloc[0] == "AL00001"       # named after its first alert
    t = I.table(al.assign(incident_id=inc))
    assert t.n_alerts.tolist() == [20] and len(t.assets[0]) == 20


def test_never_merges_across_feeders_causes_or_distant_times():
    al = _al([
        ("A1", "F1", "grid_event", "sag", "2025-08-01 06:00", 30, "M001"),
        ("A2", "F2", "grid_event", "sag", "2025-08-01 06:00", 30, "M030"),           # other feeder
        ("A3", "F1", "grid_event", "outage", "2025-08-01 06:00", 30, "M002"),        # other cause
        ("A4", "F1", "data_quality", "sag", "2025-08-01 06:00", 30, "M003"),         # other verdict
        ("A5", "F1", "grid_event", "sag", "2025-08-01 07:20", 30, "M004"),           # 50 min gap: joins A1
        ("A6", "F1", "grid_event", "sag", "2025-08-01 10:00", 30, "M005"),           # 2 h gap: new
        ("A7", None, "grid_event", "sag", "2025-08-01 06:00", 30, "TX"),             # no feeder: alone
    ])
    inc = dict(zip(al.alert_id, I.group(al)))
    assert inc["A5"] == inc["A1"] == "A1"
    assert len({inc[a] for a in ("A1", "A2", "A3", "A4", "A6", "A7")}) == 6


def test_an_incident_never_stretches_past_24_hours():
    # a dropout every 50 minutes for two days: chains on overlap, but is cut at 24 h
    al = _al([(f"A{i:03d}", "F1", "data_quality", "dropout",
               pd.Timestamp("2025-08-01") + pd.Timedelta(minutes=50 * i), 30, "M001") for i in range(60)])
    t = I.table(al.assign(incident_id=I.group(al)))
    assert len(t) >= 2
    assert ((t.t_start - t.t_start.groupby(t.incident_id).transform("min")) <= pd.Timedelta(hours=24)).all()
    assert (al.assign(i=I.group(al)).groupby("i").t_start.agg(lambda s: s.max() - s.min())
            <= pd.Timedelta(hours=24)).all()


def _ev(i, conf=0.97, **kw):
    return Event(f"A{i}", "data_quality", "dropout", conf, **kw)


def test_incident_takes_the_strictest_tier_and_logs_one_row_listing_its_alerts():
    r = Router(POLICY)
    alone = [r.decide(_ev(i))[0] for i in (1, 2)]
    assert alone == ["T1", "T1"]                       # each alone would be automatic
    events = [_ev(1), _ev(2), _ev(3, uncertain=True)]
    d = r.route_incident("A1", events, assets=["M001", "M002", "M003"])
    assert (d.tier, d.rule) == ("T3", "conformal set uncertain")
    rows = r.history("A1")
    assert len(rows) == 1 and r.db.execute("SELECT COUNT(*) FROM decision_log").fetchone()[0] == 1
    p = rows[0]["payload"]
    assert p["alerts"] == ["A1", "A2", "A3"] and p["uncertain_alerts"] == ["A3"]
    assert p["alert_tiers"] == {"A1": "T1", "A2": "T1", "A3": "T3"}
    assert r.verify_log()


def test_uncertain_alert_never_in_an_automatic_incident():
    r = Router(POLICY)
    for n in range(1, 6):
        events = [_ev(i) for i in range(n)] + [_ev(99, uncertain=True)]
        assert r.route_incident(f"I{n}", events, assets=["M001"]).tier in ("T3", "T4")


def test_safety_event_in_an_incident_stays_an_emergency():
    r = Router(POLICY)
    d = r.route_incident("I", [_ev(1), Event("A2", "grid_event", "overvoltage_trip", 0.99)], assets=["M001", "M002"])
    assert d.tier == "T4"


def test_five_meters_in_one_incident_go_to_a_person():
    r = Router(POLICY)
    events = [_ev(i) for i in range(5)]
    assert r.route_incident("I4", events[:4], assets=[f"M00{i}" for i in range(4)]).tier == "T1"
    d = r.route_incident("I5", events, assets=[f"M00{i}" for i in range(5)])
    assert (d.tier, d.rule) == ("T3", "correlated anomalies")


def test_operator_decides_the_incident_once_and_the_chain_holds():
    r = Router(POLICY)
    r.route_incident("A1", [_ev(1, conf=0.5), _ev(2, conf=0.5)], assets=["M001", "M002"])
    assert r.operator_decision("A1", "op1", "override", "both readings fine after site visit") == "override"
    h = r.history("A1")
    assert [x["actor"] for x in h] == ["ai", "operator:op1"]
    assert h[1]["payload"]["alerts"] == ["A1", "A2"] and h[1]["payload"]["incident"] is True
    assert r.verify_log()
    # tampering with the incident's alert list breaks the chain
    r.db.execute("UPDATE decision_log SET payload = replace(payload, '\"A2\"', '\"A9\"') WHERE id = 1")
    assert not r.verify_log()


def test_empty_incident_is_refused():
    with pytest.raises(ValueError):
        Router(POLICY).route_incident("I", [])


def test_merge_windows_covers_every_alert():
    w = I.merge_windows([{"alert_asset": "M001", "feeder": "F1", "phase": "A", "assets": ["M001", "M002"],
                          "start": "2025-08-01 06:00:00", "end": "2025-08-02 06:00:00"},
                         {"alert_asset": "M003", "feeder": "F1", "phase": "A", "assets": ["M003"],
                          "start": "2025-08-01 05:00:00", "end": "2025-08-02 09:00:00"}])
    assert w["assets"] == ["M001", "M002", "M003"]
    assert (w["start"], w["end"]) == ("2025-08-01 05:00:00", "2025-08-02 09:00:00")


@pytest.mark.skipif(not (Path(__file__).parents[1] / "results" / "incidents_report.csv").exists(),
                    reason="no report yet")
def test_report_shows_no_real_problem_lost():
    rep = pd.read_csv(Path(__file__).parents[1] / "results" / "incidents_report.csv")
    t = rep[rep.months == "test"].set_index("metric").value
    assert t["event_recall_after"] == t["event_recall_before"]
    assert int(t["events_that_lost_their_person"]) == 0
    assert int(t["uncertain_alerts_in_automatic_incident"]) == 0
    assert int(t["incidents_spanning_two_feeders"]) == 0
