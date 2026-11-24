"""B1: incident grouping. Reviews per day and share sent to a person, alert by alert vs incident by
incident, on the test months (Aug to Dec) and on the whole year.

    python scripts/incidents_report.py

Reads results/alerts.csv, results/conformal_sets.csv (A4, if present), results/event_results.csv and
the split of each timestamp from data/meters.parquet (read only). Writes:
    results/incidents.csv          alert_id -> incident_id
    results/incidents_report.csv   the numbers, one row per metric
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "escalation")]

import incidents as I  # noqa: E402
from explain import read_alerts, with_conformal  # noqa: E402
from router import Event, Router  # noqa: E402

RESULTS, DATA = ROOT / "results", ROOT / "data"
PERSON = ("T3", "T4")


def main():
    al = with_conformal(read_alerts(RESULTS / "alerts.csv"), RESULTS / "conformal_sets.csv")
    res = pd.read_csv(RESULTS / "event_results.csv")
    ts = pd.read_parquet(DATA / "meters.parquet", columns=["timestamp", "split"]).drop_duplicates("timestamp")
    split_of = dict(zip(ts.timestamp, ts.split.astype(str)))
    days = {sp: (ts.split.astype(str) == sp).sum() / 96 for sp in ("val", "test")}
    days["all_year"] = len(ts) / 96
    n_feeder = pd.read_csv(DATA / "meters.csv").feeder.value_counts().to_dict()

    al["split"] = al.t_start.map(split_of)
    al["incident_id"] = I.group(al)
    inc = I.table(al)
    inc["split"] = inc.lead_alert.map(al.set_index("alert_id").split)

    def ev(a):
        return Event.from_verdict(I.alert_record(a), meters_on_feeder=int(n_feeder.get(a.feeder, 50)))

    # before: every alert routed on its own; after: every incident routed once (clock = when seen)
    now = [0.0]
    r = Router(ROOT / "escalation" / "policy.yaml", clock=lambda: now[0])
    tier_alert = {}
    for _, a in al.sort_values("detected_at").iterrows():
        now[0] = a.detected_at.timestamp()
        tier_alert[a.alert_id] = r.route(ev(a)).tier
    al["tier_before"] = al.alert_id.map(tier_alert)

    r = Router(ROOT / "escalation" / "policy.yaml", clock=lambda: now[0])
    by_id = al.set_index("alert_id")
    tier_inc = {}
    for i in inc.sort_values("detected_at").itertuples():
        now[0] = i.detected_at.timestamp()
        rows = by_id.loc[i.alerts].reset_index()
        tier_inc[i.incident_id] = r.route_incident(i.incident_id, [ev(a) for _, a in rows.iterrows()],
                                                   assets=i.assets).tier
    inc["tier"] = inc.incident_id.map(tier_inc)
    al["tier_after"] = al.incident_id.map(tier_inc)
    assert r.verify_log()

    ev_split = dict(zip(res.event_id, res.split))
    rep = {}
    for name, sel_a, sel_i in (("test", al.split == "test", inc.split == "test"),
                               ("all_year", al.split.notna() | True, inc.split.notna() | True)):
        a, i, d = al[sel_a], inc[sel_i], days[name]
        to_p_a, to_p_i = a.tier_before.isin(PERSON), i.tier.isin(PERSON)
        # no real problem lost: every detected event still has an alert in some incident, and an
        # event that reached a person before still reaches one after
        r_ev = res if name == "all_year" else res[res.split == "test"]
        r_ev = r_ev[r_ev.split != "train"] if name == "all_year" else r_ev
        m = a[a.matched_event.notna()]
        seen_before = set(m.matched_event)
        seen_after = set(m[m.incident_id.isin(set(i.incident_id))].matched_event)
        person_before = set(m[m.tier_before.isin(PERSON)].matched_event)
        person_after = set(m[m.tier_after.isin(PERSON)].matched_event)
        mixed = (m.groupby("incident_id").matched_event.nunique() > 1).sum()
        det = r_ev.event_id.isin(seen_before)
        rep[name] = {
            "days": round(d, 1), "alerts": int(len(a)), "incidents": int(len(i)),
            "alerts_per_incident": round(len(a) / max(len(i), 1), 2),
            "largest_incident_alerts": int(i.n_alerts.max()),
            "queue_items_per_day_before": round(len(a) / d, 2), "queue_items_per_day_after": round(len(i) / d, 2),
            "reviews_per_day_before": round(to_p_a.sum() / d, 2), "reviews_per_day_after": round(to_p_i.sum() / d, 2),
            "to_person_before": int(to_p_a.sum()), "to_person_after_incidents": int(to_p_i.sum()),
            "share_to_person_before": round(float(to_p_a.mean()), 3),
            "share_to_person_after_incidents": round(float(to_p_i.mean()), 3),
            "alerts_covered_by_a_person_after": int(a.tier_after.isin(PERSON).sum()),
            "alerts_made_stricter_by_grouping": int((a.tier_after.map(STRICT) > a.tier_before.map(STRICT)).sum()),
            "alerts_made_less_strict_by_grouping": int((a.tier_after.map(STRICT) < a.tier_before.map(STRICT)).sum()),
            "uncertain_alerts": int(a.uncertain.sum()),
            "uncertain_alerts_in_automatic_incident": int((a.uncertain & ~a.tier_after.isin(PERSON)).sum()),
            "incidents_spanning_two_feeders": int((a.groupby("incident_id").feeder.nunique() > 1).sum()),
            "event_recall_before": round(float(det.mean()), 3),
            "event_recall_after": round(float(r_ev.event_id.isin(seen_after).mean()), 3),
            "events_detected_before": len(seen_before), "events_detected_after": len(seen_after),
            "events_reaching_a_person_before": len(person_before),
            "events_reaching_a_person_after": len(person_after),
            "events_that_lost_their_person": len(person_before - person_after),
            "incidents_holding_two_or_more_real_events": int(mixed),
        }
    tiers = pd.concat([al[al.split == "test"].tier_before.value_counts().rename("alerts_before"),
                       inc[inc.split == "test"].tier.value_counts().rename("incidents_after")], axis=1).fillna(0)
    rows = [{"months": m, "metric": k, "value": v} for m, d in rep.items() for k, v in d.items()]
    rows += [{"months": "test", "metric": f"tier_{t}", "value": f"{int(r.alerts_before)} alerts -> {int(r.incidents_after)} incidents"}
             for t, r in tiers.sort_index().iterrows()]
    pd.DataFrame(rows).to_csv(RESULTS / "incidents_report.csv", index=False)
    al[["alert_id", "incident_id"]].to_csv(RESULTS / "incidents.csv", index=False)
    print(json.dumps(rep, indent=1, default=float))
    print(tiers)
    big = inc[inc.split == "test"].sort_values("n_alerts", ascending=False).head(5)
    print(big[["incident_id", "feeder", "verdict", "subtype", "t_start", "t_end", "n_alerts", "tier"]].to_string(index=False))


STRICT = {"T0": 0, "T1": 1, "T2": 2, "T3": 3, "T4": 4}

if __name__ == "__main__":
    main()
