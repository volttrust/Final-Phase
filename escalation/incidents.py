"""B1: incident grouping. Alerts from one cause on one feeder become one incident and one review.

THE GROUPING RULE
    Two alerts are in the same incident when ALL of these hold:
      1. same feeder (F1, F2). Alerts from different feeders are never merged; an alert
         with no feeder is always an incident of its own;
      2. same verdict AND same subtype (the same cause: "grid_event / sag", ...);
      3. their time windows overlap, allowing a gap of at most GAP (1 h) between the end of
         the incident so far and the start of the next alert;
      4. the alert starts at most MAX_SPAN (24 h) after the incident's first alert, so a slow
         stream of unrelated alerts (a dropout here, a dropout there) never chains into one
         incident lasting weeks.
    Alerts are taken in start order per (feeder, verdict, subtype); each joins the open
    incident when 3 and 4 hold, or opens a new one.

    Example: a voltage sag seen by 20 meters on F1 between 06:00 and 06:45 -> 1 incident.

    An uncertain alert (A4) may join an incident, but the router then gives the whole incident
    the strictest tier of its alerts, so an uncertain alert never sits in an automatic
    incident (see Router.route_incident).

IDS
    An incident is named after its first alert (earliest start, then lowest id): the incident
    of AL00221..AL00227 is "AL00221". A lone alert is its own incident with its own id, so
    links and log rows made before grouping still point to the same thing. The decision
    log row of an incident lists all its alerts.
"""
from __future__ import annotations

import pandas as pd

GAP = pd.Timedelta(hours=1)
MAX_SPAN = pd.Timedelta(hours=24)


def group(al: pd.DataFrame, gap: pd.Timedelta = GAP, max_span: pd.Timedelta = MAX_SPAN) -> pd.Series:
    """incident_id for each alert (index aligned with `al`). Needs alert_id, feeder, verdict,
    subtype, t_start, t_end."""
    inc = pd.Series(index=al.index, dtype=object)
    has_feeder = al.feeder.notna() & (al.feeder.astype(str) != "")
    inc[~has_feeder] = al.alert_id[~has_feeder]
    a = al[has_feeder].assign(_t0=pd.to_datetime(al.t_start), _t1=pd.to_datetime(al.t_end))
    for _, g in a.sort_values(["_t0", "alert_id"]).groupby(["feeder", "verdict", "subtype"], sort=False):
        members, start, end = [], None, None
        for i, r in g.iterrows():
            if members and r._t0 <= end + gap and r._t0 <= start + max_span:
                members.append(i)
                end = max(end, r._t1)
                continue
            _name(inc, al, members)
            members, start, end = [i], r._t0, r._t1
        _name(inc, al, members)
    return inc


def _name(inc: pd.Series, al: pd.DataFrame, members: list) -> None:
    if not members:
        return
    inc[members] = al.loc[members, "alert_id"].iloc[0]


def table(al: pd.DataFrame) -> pd.DataFrame:
    """One row per incident: feeder, verdict, subtype, time span, alerts, assets, lowest confidence,
    uncertain (any alert uncertain). `al` must carry incident_id."""
    unc = al.uncertain if "uncertain" in al else pd.Series(False, index=al.index)
    a = al.assign(_unc=unc.fillna(False).astype(bool))
    g = a.sort_values(["t_start", "alert_id"]).groupby("incident_id", sort=False)
    out = g.agg(feeder=("feeder", "first"), verdict=("verdict", "first"), subtype=("subtype", "first"),
                t_start=("t_start", "min"), t_end=("t_end", "max"), detected_at=("detected_at", "min"),
                lead_alert=("alert_id", "first"), alerts=("alert_id", list), assets=("asset", lambda s: sorted(set(s))),
                confidence=("confidence", "min"), uncertain=("_unc", "any"))
    out["n_alerts"] = out.alerts.map(len)
    return out.reset_index()


def merge_windows(windows: list[dict]) -> dict:
    """One data window for an incident: every asset of its alerts, earliest start to latest end."""
    w0 = windows[0]
    return {**w0, "assets": sorted({a for w in windows for a in w["assets"]}),
            "start": min(w["start"] for w in windows), "end": max(w["end"] for w in windows),
            "alerts": len(windows)}


HARD_TRIGGER_KEYS = ("uncertain", "prediction_set", "novelty", "detectors_agree",
                     "customers_affected", "kw_affected", "proposed_action")


def alert_record(a: pd.Series) -> dict:
    """The verdict record Event.from_verdict reads, from one alerts.csv row (as the dashboard
    builds it). Hard-trigger inputs are passed on when the row has them."""
    gap = a.get("gap_kw")
    rec = {"event_id": a.alert_id, "verdict": a.verdict, "subtype": a.subtype,
           "confidence": float(a.confidence), "assets": [a.asset],
           "rule": a.get("rule"), "rules_fired": list(a.rules_fired) if isinstance(a.get("rules_fired"), list) else [],
           "evidence": {"neighbors_affected": float(a.neighbors_affected),
                        "gap_kw": None if gap is None or gap != gap else float(gap)}}
    for k in HARD_TRIGGER_KEYS:
        if k in a.index:
            rec[k] = a[k]
    return rec


def route_all(al: pd.DataFrame, router, n_feeder: dict, set_time=None) -> dict:
    """Route every incident once, in the order operators would see them. set_time(seconds), if
    given, moves the router's clock to when the incident was first seen (so the circuit breaker
    counts as it would live). Returns {incident_id: tier}. `al` must carry incident_id."""
    from router import Event
    inc = table(al)
    by_id = al.set_index("alert_id")
    tiers = {}
    for i in inc.sort_values(["detected_at", "incident_id"]).itertuples():
        if set_time:
            set_time(pd.Timestamp(i.detected_at).timestamp())
        rows = by_id.loc[i.alerts].reset_index()
        events = [Event.from_verdict(alert_record(a), meters_on_feeder=int(n_feeder.get(a.feeder, 50)))
                  for _, a in rows.iterrows()]
        tiers[i.incident_id] = router.route_incident(i.incident_id, events, assets=i.assets).tier
    return tiers
