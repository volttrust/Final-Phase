"""B2: confidence learns from operators. Simulated operators on the test months (Aug to Dec).

    python scripts/operator_learning.py

Incidents (B1) are routed in the order they were seen. Each is routed with the confidence learned
from the operator decisions made BEFORE it (nothing from the future). An operator answers every
incident they would see (T2: notified, T3: must decide, T4: emergency) using the true labels:
approve when most of its alerts have the right verdict, override otherwise. T1 alerts act silently,
so no operator sees them and they teach nothing. Nothing is tuned: the weight k = 10 and the cap
come from the May to Jul confidence table.

Writes results/operator_learning_report.csv (headline metrics, then one row per rule cell).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "escalation")]

import incidents as I  # noqa: E402
from explain import read_alerts, with_conformal  # noqa: E402
from router import Event, Router  # noqa: E402
from volttrust.detect import calibrate  # noqa: E402

RESULTS, DATA = ROOT / "results", ROOT / "data"
PERSON = ("T3", "T4")
SEEN_BY_OPERATOR = ("T2", "T3", "T4")
GVR = "group_voltage_rise|single"


def load():
    al = with_conformal(read_alerts(RESULTS / "alerts.csv"), RESULTS / "conformal_sets.csv")
    res = pd.read_csv(RESULTS / "event_results.csv")
    cal = json.loads((RESULTS / "fitted_models.json").read_text())["confidence_by_rule"]
    ts = pd.read_parquet(DATA / "meters.parquet", columns=["timestamp", "split"]).drop_duplicates("timestamp")
    al["split"] = al.t_start.map(dict(zip(ts.timestamp, ts.split.astype(str))))
    al["ok"] = calibrate.correct(al, res).to_numpy()
    al["incident_id"] = I.group(al)
    al["kind"] = [Event.from_verdict(I.alert_record(a)).kind for _, a in al.iterrows()]
    n_feeder = pd.read_csv(DATA / "meters.csv").feeder.value_counts().to_dict()
    return al, cal, n_feeder, len(ts[ts.split.astype(str) == "test"]) / 96


def simulate(al: pd.DataFrame, cal: dict, n_feeder: dict, operators: bool) -> tuple[pd.DataFrame, Router]:
    """Route the test incidents in order; with operators, they answer every incident they see."""
    now = [0.0]
    r = Router(ROOT / "escalation" / "policy.yaml", clock=lambda: now[0], confidence_table=cal)
    test = al[al.split == "test"]
    inc = I.table(test)
    by_id = test.set_index("alert_id")
    rows = []
    for i in inc.sort_values(["detected_at", "incident_id"]).itertuples():
        now[0] = pd.Timestamp(i.detected_at).timestamp()
        members = by_id.loc[i.alerts].reset_index()
        events = [Event.from_verdict(I.alert_record(a), meters_on_feeder=int(n_feeder.get(a.feeder, 50)))
                  for _, a in members.iterrows()]
        d = r.route_incident(i.incident_id, events, assets=i.assets)
        p = r.last_decision(i.incident_id, "ai")["payload"]
        for a in members.itertuples():
            rows.append({"alert_id": a.alert_id, "incident_id": i.incident_id, "kind": a.kind, "ok": a.ok,
                         "confidence_before": a.confidence, "confidence_stated": p["alert_confidence"][a.alert_id],
                         "tier": d.tier, "rule_fired": d.rule})
        if operators and d.tier in SEEN_BY_OPERATOR:
            now[0] += 60
            right = members.ok.mean() >= 0.5
            r.operator_decision(i.incident_id, "sim", "approve" if right else "override",
                                "" if right else "simulated operator: the true label says this verdict is wrong")
    assert r.verify_log()
    return pd.DataFrame(rows), r


def main():
    al, cal, n_feeder, days = load()
    before, _ = simulate(al, cal, n_feeder, operators=False)
    after, r = simulate(al, cal, n_feeder, operators=True)
    inc_b = before.drop_duplicates("incident_id")
    inc_a = after.drop_duplicates("incident_id")
    fb = r.operator_feedback()

    g_b, g_a = before[before.kind == GVR], after[after.kind == GVR]
    g_final = r.learned_confidence(GVR)
    head = {
        "alerts": len(after), "incidents": len(inc_a),
        "incidents_answered_by_operators": int(r.db.execute(
            "SELECT COUNT(*) FROM decision_log WHERE actor LIKE 'operator:%'").fetchone()[0]),
        # one observation per rule cell per decision (an incident can hold two rule cells)
        "rule_cell_observations": int(sum(len(v) for v in fb.values())),
        "observations_approved": int(sum(sum(v) for v in fb.values())),
        "observations_overridden": int(sum(len(v) - sum(v) for v in fb.values())),
        "ece_before": round(calibrate.ece(before.confidence_stated, before.ok), 3),
        "ece_after": round(calibrate.ece(after.confidence_stated, after.ok), 3),
        "gvr_single_alerts": len(g_a), "gvr_single_right": round(float(g_a.ok.mean()), 3),
        "gvr_single_stated_before": round(float(g_b.confidence_stated.mean()), 3),
        "gvr_single_stated_after_mean": round(float(g_a.confidence_stated.mean()), 3),
        "gvr_single_confidence_at_end": g_final["confidence"],
        "gvr_single_operator_decisions": g_final["approved"] + g_final["overridden"],
        "share_to_person_before": round(float(inc_b.tier.isin(PERSON).mean()), 3),
        "share_to_person_after": round(float(inc_a.tier.isin(PERSON).mean()), 3),
        "to_person_before": int(inc_b.tier.isin(PERSON).sum()), "to_person_after": int(inc_a.tier.isin(PERSON).sum()),
        "reviews_per_day_before": round(inc_b.tier.isin(PERSON).sum() / days, 2),
        "reviews_per_day_after": round(inc_a.tier.isin(PERSON).sum() / days, 2),
        "sent_to_person_by_override_twice": int((inc_a.rule_fired == "operators overrode this kind of alert twice").sum()),
        "largest_single_step": None,
    }
    # largest confidence change caused by one operator decision
    steps = [abs(x["new"] - x["old"]) for row in r.db.execute(
        "SELECT payload FROM decision_log WHERE actor LIKE 'operator:%'").fetchall()
             for x in json.loads(row[0]).get("learning", [])]
    head["largest_single_step"] = round(max(steps), 3) if steps else 0.0

    per = (after.assign(before=before.set_index("alert_id").confidence_stated.reindex(after.alert_id).to_numpy())
           .groupby("kind").agg(alerts=("ok", "size"), right=("ok", "mean"), stated_before=("before", "mean"),
                                stated_after_mean=("confidence_stated", "mean")).reset_index())
    per["confidence_at_end"] = per.kind.map(lambda k: (r.learned_confidence(k) or {}).get("confidence"))
    per["approved"] = per.kind.map(lambda k: sum(fb.get(k, [])))
    per["overridden"] = per.kind.map(lambda k: len(fb.get(k, [])) - sum(fb.get(k, [])))
    per["gap_before"] = (per.stated_before - per.right).abs()
    per["gap_after"] = (per.stated_after_mean - per.right).abs()
    per = per.round(3).sort_values("alerts", ascending=False)

    rows = [{"section": "headline", "name": k, "value": v} for k, v in head.items()]
    out = pd.concat([pd.DataFrame(rows), per.assign(section="per_rule_cell").rename(columns={"kind": "name"})],
                    ignore_index=True)
    out.to_csv(RESULTS / "operator_learning_report.csv", index=False)
    print(json.dumps(head, indent=1, default=float))
    print(per.to_string(index=False))


if __name__ == "__main__":
    main()
