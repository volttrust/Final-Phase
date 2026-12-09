"""Export the digital twin's data files from the Phase 1 VoltTrust code and results (main branch only).

    PYTHONPATH=src python scripts/export_twin_fixtures.py
    PYTHONPATH=src python scripts/export_twin_fixtures.py --upstream   # also the shared supply step (Task 13)
    PYTHONPATH=src python scripts/export_twin_fixtures.py --vote       # also 'the vote' on data_net/n1

Writes web/public/fixtures/: neighborhoods.json and runs/<neighborhood>/<run>.json, and with --upstream
also upstream_event.json. Each run is a problem the simulator injected in that neighborhood's year and
the Phase 1 detector caught: its alerts (results/.../alerts.csv), the Phase 1 router's tier and the
app/templates.yaml wording. This script formats, it never judges.

Live attacks (Ayoub's Arena engine) and the cleaned line (Majd's A3) are added once their branches have
been reviewed and merged; the web app's data shapes already have room for them.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "app", ROOT / "escalation"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import explain as ex   # noqa: E402  app/explain.py
import incidents       # noqa: E402  escalation/incidents.py
import router as esc   # noqa: E402  escalation/router.py

NEIGHBORHOODS = [
    {"id": "n1", "label": "Neighborhood 1", "seed": 42, "data": "data", "results": "results"},
    {"id": "n2", "label": "Neighborhood 2", "seed": 2026, "data": "data_2026", "results": "results/fresh_seed_2026"},
    {"id": "n3", "label": "Neighborhood 3", "seed": 7, "data": "data_seed7", "results": "results/seed7"},
]
# run id -> injected problem type in events.csv; the first test-month event of that type with alerts is used
RUNS = [
    ("grid_step", "tap_swell"),
    ("bias", "bias_voltage"),
    ("collude", "coordinated_fdi"),
    ("frozen", "stuck"),
    ("solar_inflated", "pv_inflated_report"),
]
DISPLAY_MOMENT = pd.Timestamp("2025-10-14 12:00")   # the day the home cards describe
PAD = pd.Timedelta(days=1)
CAP_HOURS = 72.0                                    # long events (biases last weeks) are shown for 3 days
SERIES_KEEP = ("voltage_v", "active_power_kw")
READ_COLS = ["timestamp", "meter_id", "feeder", "phase", "voltage_v", "voltage_min_v", "voltage_max_v",
             "current_a", "active_power_kw", "reactive_power_kvar", "power_factor",
             "energy_import_kwh", "energy_export_kwh", "pv_power_kw"]
LANG = "en"
POLICY = ROOT / "escalation" / "policy.yaml"


# Phase 1 detector subtypes (src/volttrust/detect/detectors.py) that name an attack, not a grid event or a broken meter
ATTACK_SUBTYPES = ("falsified", "pv_reading_high")
# events.csv params key of each injected size -> its unit (an injection input, not a verdict)
SIZE_PARAMS = {"offset_v": "V", "mv_rise_pu": "pu", "inflation": "x"}


def pattern_of(attack: str, hours: float, alerts: list[dict]) -> dict | None:
    """What a confirmed attack teaches other neighborhoods: its shape, never readings, meters or times.
    Only runs whose top alert is an attack verdict carry one; approving a grid event or a data problem
    confirms nothing."""
    if not alerts:
        return None
    top = max(alerts, key=lambda a: a["confidence"])
    if top["subtype"] not in ATTACK_SUBTYPES:
        return None
    return {"key": f"{attack}:{top['subtype']}", "attack": attack, "verdict": top["verdict"],
            "subtype": top["subtype"],
            "nMeters": len({a["asset"] for a in alerts if str(a["asset"]).startswith("M")}),
            "hours": round(float(hours), 1)}


def injected_size(params: str) -> tuple[float | None, str | None]:
    """The injected size and its unit from an events.csv params cell; (None, None) when the type has none."""
    p = json.loads(params) if isinstance(params, str) and params else {}
    for key, unit in SIZE_PARAMS.items():
        if key in p:
            return round(float(p[key]), 2), unit
    return None, None


def alert_dict(a: pd.Series) -> dict:
    """One alerts.csv row (as read by app/explain.read_alerts) in plain JSON types."""
    return {"alert_id": str(a.alert_id), "asset": str(a.asset),
            "feeder": a.feeder if isinstance(a.feeder, str) else None,
            "phase": a.phase if isinstance(a.phase, str) else None,
            "rule": str(a.rule), "subtype": str(a.subtype), "verdict": str(a.verdict),
            "confidence": float(a.confidence), "t_start": str(a.t_start), "t_end": str(a.t_end),
            "detected_at": str(a.detected_at) if pd.notna(a.detected_at) else None,
            "rules_fired": list(a.rules_fired) if isinstance(a.rules_fired, list) else [str(a.rule)],
            "neighbors_affected": float(a.neighbors_affected) if pd.notna(a.neighbors_affected) else 0.0}


def display_window(start: pd.Timestamp, end: pd.Timestamp, cap_hours: float = CAP_HOURS) -> pd.DatetimeIndex:
    """15-minute times shown for an event: a day before, at most `cap_hours` of the event, a day after."""
    shown_end = min(end, start + pd.Timedelta(hours=cap_hours))
    return pd.date_range(start - PAD, shown_end + PAD, freq="15min", inclusive="left")


def series_for(frame: pd.DataFrame, idx: pd.DatetimeIndex) -> dict:
    """One home's readings (frame indexed by timestamp) on the display times; missing readings stay null."""
    f = frame.reindex(idx)
    return {"t": [str(t) for t in idx],
            **{c: [None if pd.isna(v) else round(float(v), 4) for v in f[c]] for c in SERIES_KEEP}}


def load_neighborhood(nb: dict) -> dict:
    """Everything the export reads for one neighborhood, loaded once (the year's readings take a few seconds)."""
    d, r = ROOT / nb["data"], ROOT / nb["results"]
    site = json.loads((r / "summary.json").read_text())["site"]
    data = ex.Data(pd.read_parquet(d / "meters.parquet", columns=READ_COLS),
                   pd.read_parquet(d / "feeder_head.parquet"), pd.read_csv(d / "meters.csv"),
                   pd.read_csv(d / "alarms.csv", parse_dates=["timestamp"]), site)
    return {"data": data, "alerts": ex.with_conformal(ex.read_alerts(r / "alerts.csv"), r / "conformal_sets.csv"),
            "events": pd.read_csv(d / "events.csv", parse_dates=["start", "end"]),
            "true": pd.read_parquet(d / "meters_true.parquet",
                                    columns=["timestamp", "meter_id", *SERIES_KEEP, "pv_power_kw"]),
            "context": pd.read_parquet(d / "context.parquet"),
            "topology": json.loads((d / "topology.json").read_text())}


def testable_at(nbd: dict, meter: str, moment: pd.Timestamp, hours: float = 6.0) -> str:
    """Same meaning as the Arena engine's testable_meters: readings present, no alert already open."""
    t1 = moment + pd.Timedelta(hours=hours)
    rd = nbd["data"].readings
    own = rd[(rd.meter_id == meter) & (rd.timestamp >= moment) & (rd.timestamp < t1)]
    if len(own) < hours * 4 or own.voltage_v.isna().any():
        return "no_collected_readings"
    al = nbd["alerts"]
    if ((al.asset == meter) & (al.t_start < t1) & (al.t_end > moment)).any():
        return "alert_already_running"
    return "ok"


def homes(nb: dict, moment: pd.Timestamp, nbd: dict) -> list[dict]:
    """Every home with what the twin's home card shows. Appliances and habits are left out on purpose."""
    meters = nbd["data"].meters
    day0 = moment.normalize()
    day1 = day0 + pd.Timedelta(days=1)
    ctx = nbd["context"]
    ref_kwh_per_kwp = float(ctx[(ctx.timestamp >= day0) & (ctx.timestamp < day1)].ref_pv_kw_per_kwp.sum() * 0.25)
    tr = nbd["true"]
    pv_kwh = tr[(tr.timestamp >= day0) & (tr.timestamp < day1)].groupby("meter_id", observed=True).pv_power_kw.sum(min_count=1) * 0.25
    al = nbd["alerts"]
    pv_al = al[al.rule.astype(str).str.startswith("pv_") & (al.t_start < day1) & (al.t_end > day0)]
    out = []
    for _, grp in meters.groupby(["feeder", "pole"], sort=False):
        for side, r in enumerate(grp.itertuples(index=False)):
            pv = bool(r.has_pv)
            status = pv_al[pv_al.asset == r.meter_id]
            today = float(pv_kwh.get(r.meter_id, np.nan)) if pv else np.nan
            out.append({
                "meterId": r.meter_id, "feeder": r.feeder, "pole": int(r.pole), "side": side,
                "phase": r.phase, "meterModel": r.meter_model, "hasPv": pv, "pvKwp": float(r.pv_kwp),
                "pvSource": r.pv_source if pv and isinstance(r.pv_source, str) else None,
                "pvTodayKwh": round(today, 1) if pv and np.isfinite(today) else None,
                "pvExpectedKwh": round(float(r.pv_kwp) * ref_kwh_per_kwp, 1) if pv else None,
                "panelStatus": (str(status.subtype.iloc[0]) if len(status) else "ok") if pv else None,
                "testable": testable_at(nbd, r.meter_id, moment),
            })
    return out


def pick_event(events: pd.DataFrame, alerts: pd.DataFrame, anomaly_type: str) -> pd.Series | None:
    """The first test-month event of this type that the Phase 1 detector raised an alert for."""
    cands = events[(events.anomaly_type == anomaly_type) & (events.split == "test")].sort_values("start")
    caught = set(alerts.matched_event.dropna())
    for _, ev in cands.iterrows():
        if ev.event_id in caught:
            return ev
    return None


def route(rows: pd.DataFrame, meters: pd.DataFrame) -> list[dict]:
    """Tier per alert, each sent to the router as the operator dashboard sends it (incidents.alert_record ->
    Event.from_verdict, meters_on_feeder = meters on the alert's feeder). A fresh router per run, so the
    automation circuit breaker of one run never carries into the next."""
    r = esc.Router(POLICY, ":memory:")
    n_feeder = meters.feeder.value_counts().to_dict()
    rows = rows.assign(neighbors_affected=pd.to_numeric(rows.neighbors_affected, errors="coerce"))
    out = []
    for _, a in rows.iterrows():
        ev = esc.Event.from_verdict(incidents.alert_record(a), meters_on_feeder=int(n_feeder.get(a.feeder, 0)))
        d = r.route(ev)
        out.append({"alert_id": str(a.alert_id), "tier": d.tier, "rule": d.rule,
                    "tier_description": esc.TIERS.get(d.tier, "")})
    return out


def run_document(ev: pd.Series, nbd: dict, templates: dict) -> dict:
    """One recorded run: the event's Phase 1 alerts in the display window, routed and worded."""
    meters = [m for m in str(ev.meters).split(";") if m]
    home = meters[0]
    idx = display_window(ev.start, ev.end)
    al = nbd["alerts"]
    rows = al[(al.matched_event == ev.event_id) & (al.t_start <= idx[-1]) & (al.t_end > idx[0])]
    rd, tr = nbd["data"].readings, nbd["true"]
    in_window = lambda df: df[(df.meter_id == home) & (df.timestamp >= idx[0]) & (df.timestamp <= idx[-1])]  # noqa: E731
    alerts = [alert_dict(r) for _, r in rows.iterrows()]
    expl, evid = {}, {}
    for _, r in rows.iterrows():
        e = ex.explain(r, nbd["data"], LANG, templates, al)
        expl[str(r.alert_id)] = {k: e[k] for k in ("headline", "saw", "why", "check")} | {"notes": e["notes"]}
        evid[str(r.alert_id)] = ex.evidence(r, nbd["data"], LANG, templates)
    hours = (ev.end - ev.start).total_seconds() / 3600
    size, unit = injected_size(ev.params)
    return {"meta": {"meter": home, "meters": meters, "attack": str(ev.anomaly_type), "eventId": str(ev.event_id),
                     "size": size, "unit": unit,
                     "start": str(ev.start), "hours": min(hours, CAP_HOURS), "durationHours": round(hours, 1),
                     "window_start": str(idx[0]), "window_end": str(idx[-1]), "recorded": True},
            "alerts": alerts, "routing": route(rows, nbd["data"].meters),
            "true_series": series_for(in_window(tr).set_index("timestamp"), idx),
            "reported_series": series_for(in_window(rd).set_index("timestamp"), idx),
            "cleaned_series": None,
            "explanations": expl, "evidence": evid,
            "pattern": pattern_of(str(ev.anomaly_type), hours, alerts)}


def export_neighborhood(nb: dict, moment: pd.Timestamp, out: Path, templates: dict) -> dict:
    nbd = load_neighborhood(nb)
    runs = []
    for run_id, anomaly in RUNS:
        ev = pick_event(nbd["events"], nbd["alerts"], anomaly)
        if ev is None:
            print(f"{nb['id']}: no caught test-month {anomaly} event; {run_id} skipped")
            continue
        doc = run_document(ev, nbd, templates)
        rel = f"runs/{nb['id']}/{run_id}.json"
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(json.dumps(doc, allow_nan=False))
        runs.append({"id": run_id, "meter": doc["meta"]["meter"], "meters": doc["meta"]["meters"],
                     "attack": anomaly, "start": doc["meta"]["start"], "hours": doc["meta"]["durationHours"],
                     "size": doc["meta"]["size"], "unit": doc["meta"]["unit"],
                     "file": rel})
        print(f"{nb['id']} {run_id}: {ev.event_id} on {doc['meta']['meter']}, {len(doc['alerts'])} alerts")
    al = nbd["alerts"]
    return {"id": nb["id"], "label": nb["label"], "seed": nb["seed"],
            "transformerKva": float(nbd["topology"].get("transformer_kva", 100.0)), "moment": str(moment),
            "openAlerts": int(((al.t_start <= moment) & (al.t_end > moment)).sum()),
            "homes": homes(nb, moment, nbd), "runs": runs}


UPSTREAM = {"hours": 2.0, "rise_pu": 0.046}   # about +11 V at the homes, like the real step of 21 Aug 2025
# no-step detector runs with the current code; results/seed7 already is one
UPSTREAM_BASELINES = {"n1": "results/upstream_baseline_n1", "n2": "results/upstream_baseline_n2", "n3": "results/seed7"}


def export_upstream(moment: pd.Timestamp, templates: dict) -> dict:
    """The same supply step, simulated through each neighborhood's physics and judged by the full Phase 1
    detector run (the same command as Task 1). The event is the difference against a no-step run: alerts that
    start in the step window and are absent from the no-step run. Cached runs are reused, never re-made."""
    import os
    import subprocess

    from volttrust.sim import simulate as sim
    from volttrust.sim.config import SimConfig

    def detect(data: str, res: str) -> None:
        if (ROOT / res / "alerts.csv").exists():
            print(f"reusing {res}")
            return
        subprocess.run([sys.executable, "-m", "volttrust.detect.run", "--data", data, "--out", res,
                        "--confidence-table", "results/fitted_models.json"],
                       check=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})

    t0 = moment
    t1 = moment + pd.Timedelta(hours=UPSTREAM["hours"])
    doc = {"start": str(moment), "hours": UPSTREAM["hours"], "risePu": UPSTREAM["rise_pu"], "neighborhoods": {}}
    for nb in NEIGHBORHOODS:
        var = f"{nb['data']}_upstream"
        res = f"results/upstream_{nb['id']}"
        step = {"start": str(moment), **UPSTREAM}
        if (ROOT / res / "alerts.csv").exists():
            cached = json.loads((ROOT / var / "config.json").read_text()).get("forced_supply_step")
            if cached != step:
                sys.exit(f"{var} was simulated with forced_supply_step={cached}, but this export asks for {step}. "
                         f"Delete {var}/ and {res}/ and run again.")
            print(f"reusing {var}")
        else:
            cfg = SimConfig.from_json(ROOT / nb["data"] / "config.json")
            cfg.forced_supply_step = step
            sim.write(sim.simulate(cfg, verbose=False), ROOT / var)
        detect(var, res)
        base = UPSTREAM_BASELINES[nb["id"]]
        detect(nb["data"], base)
        # load_neighborhood also reads the variant's meters_true.parquet, which sim.write writes alongside
        nbd = load_neighborhood({**nb, "data": var, "results": res})
        al = nbd["alerts"]
        # caused by the step = starts in its window and has no twin (same asset, rule, start) in the no-step run
        bl = ex.read_alerts(ROOT / base / "alerts.csv")
        before = set(zip(bl.asset, bl.rule, bl.t_start))
        rows = al[(al.t_start >= t0) & (al.t_start < t1)]
        rows = rows[[k not in before for k in zip(rows.asset, rows.rule, rows.t_start)]]
        alerts = [alert_dict(r) for _, r in rows.iterrows()]
        expl = {}
        for _, r in rows.iterrows():
            e = ex.explain(r, nbd["data"], LANG, templates, al)
            expl[str(r.alert_id)] = {k: e[k] for k in ("headline", "saw", "why", "check")} | {"notes": e["notes"]}
        doc["neighborhoods"][nb["id"]] = {"alerts": alerts, "routing": route(rows, nbd["data"].meters),
                                          "explanations": expl}
        print(f"{nb['id']} upstream: {len(alerts)} alerts, verdicts {sorted({a['verdict'] for a in alerts})}")
    return doc


VOTE = {"colluders": 5, "offset_v": 11.0, "hours": 6.0}
VOTE_DATA = {"n1": "data_net/n1", "n2": "data_net/n2", "n3": "data_net/n3"}
VOTE_RESULTS = {"none": "results/network/year/n1_none", "network": "results/network/year/n1_network"}
VOTE_MIN_READINGS = 0.95   # an attack on a meter that reports nothing changes nothing


def network_fields(r: pd.Series) -> dict:
    if not isinstance(r.get("network_reference"), str):
        return {}
    return {"network_reference": str(r["network_reference"]), "network_moved": bool(r["network_moved"]),
            "network_peers": int(r["network_peers"])}


def arena_run_document(res: dict, meter: str, meters: list[str], attack: str, event_id: str, size, unit,
                       hours: float, nbd: dict, templates: dict, head: str | None = None) -> dict:
    """One Arena run in the twin's run shape, worded and routed like a recorded run."""
    al = pd.DataFrame(res["alerts"])
    for c in ("t_start", "t_end", "detected_at"):
        if c in al:
            al[c] = pd.to_datetime(al[c])
    alerts = [alert_dict(r) | network_fields(r) for _, r in al.iterrows()]
    expl, evid = {}, {}
    for _, r in al.iterrows():
        e = ex.explain(r, nbd["data"], LANG, templates, al)
        expl[str(r.alert_id)] = {k: e[k] for k in ("headline", "saw", "why", "check")} | {"notes": e["notes"]}
        evid[str(r.alert_id)] = ex.evidence(r, nbd["data"], LANG, templates)
    m = res["meta"]
    meta = {"meter": meter, "meters": meters, "attack": attack, "eventId": event_id,
            "size": size, "unit": unit, "start": m["start"], "hours": hours,
            "durationHours": hours, "window_start": m["window_start"], "window_end": m["window_end"],
            "recorded": True} | ({"head": head} if head is not None else {})
    return {"meta": meta, "alerts": alerts, "routing": route(al, nbd["data"].meters) if len(al) else [],
            "true_series": res["true_series"], "reported_series": res["reported_series"],
            "cleaned_series": None, "explanations": expl, "evidence": evid,
            "pattern": pattern_of(attack, hours, alerts)}


def witness_series(peers: list[Path], t: list[str]) -> dict:
    from volttrust.network import witness
    vals = witness.read_peers(peers, pd.DatetimeIndex(pd.to_datetime(t)))
    return {"t": t, **{p.name: [None if not np.isfinite(x) else round(float(x), 5) for x in v]
                       for p, v in zip(peers, vals)}}


def export_vote(out: Path, templates: dict) -> dict:
    """'The vote': 5 of the largest phase's meters report +11 V together on n1, alone and with n2, n3."""
    from volttrust import arena
    from volttrust.detect.site import Site
    data, peers = ROOT / VOTE_DATA["n1"], [ROOT / VOTE_DATA["n2"], ROOT / VOTE_DATA["n3"]]
    D = arena.load(data, Site())
    moment = arena.find_clean_moments(hours=VOTE["hours"], n=1, search=("2025-08-01", "2025-12-31"))[0]["start"]
    s, e = arena._attack_span(moment, VOTE["hours"], D)
    for m in arena.largest_phase_group()[:VOTE["colluders"]]:
        share = float(np.isfinite(D.m["voltage_v"][s:e, D.meters.index(m)]).mean())
        if share < VOTE_MIN_READINGS:
            sys.exit(f"vote moment {moment}: colluder {m} reports {share:.0%} of the attack window")
    outcomes = {}
    for head, name in (("none", "vote_alone"), ("network", "vote_network")):
        site = Site(head_meter=head, peers=tuple(str(p) for p in peers) if head == "network" else ())
        arena.load(data, site, confidence_table=ROOT / VOTE_RESULTS[head] / "fitted_models.json")
        liars = arena.largest_phase_group()[:VOTE["colluders"]]
        res = arena.inject(liars[0], "coordinated_fdi", size=VOTE["offset_v"], start=moment,
                           hours=VOTE["hours"], colluders=liars)
        nbd = load_neighborhood({"data": VOTE_DATA["n1"], "results": VOTE_RESULTS[head]})
        doc = arena_run_document(res, liars[0], liars, "coordinated_fdi", f"vote-{head}", VOTE["offset_v"], "V",
                                 VOTE["hours"], nbd, templates, head=head)
        if head == "network":
            doc["witness"] = witness_series(peers, doc["reported_series"]["t"])
        (out / "runs/n1").mkdir(parents=True, exist_ok=True)
        (out / f"runs/n1/{name}.json").write_text(json.dumps(doc, allow_nan=False))
        outcomes[head] = arena.outcome(res, liars)
    rec = {"moment": str(moment), "colluders": liars, **outcomes}
    (ROOT / "results/network/vote_outcome.json").write_text(json.dumps(rec, indent=2))
    return rec


BLIND_MAX_HOURS = 72.0   # as scripts/arena_campaign.py: past 3 days almost no home has every batch collected


def export_blind(out: Path, templates: dict) -> list[dict]:
    """One recorded Arena run per blind red-team attack (sim/blind_attacks.py) on n1, at its default size,
    all on one home that is testable at every attack's moment, so selecting it offers the whole group."""
    from volttrust import arena
    from volttrust.sim import blind_attacks as blind
    nb = NEIGHBORHOODS[0]
    arena.load(ROOT / nb["data"])
    nbd = load_neighborhood(nb)
    plan = {}
    for attack, c in blind.CATALOG.items():
        hours = min(float(c["hours"]), BLIND_MAX_HOURS)
        moment = arena.find_clean_moments(hours=hours, n=1, search=("2025-08-01", "2025-12-31"),
                                          min_testable_share=0.8 if hours <= 24 else 0.4)[0]["start"]
        ok = {m for m, why in arena.testable_meters(moment, hours, attack).items() if why == "ok"}
        plan[attack] = (hours, moment, ok)
    shared = set.intersection(*(ok for _, _, ok in plan.values()))
    refs = []
    for attack, (hours, moment, ok) in plan.items():
        meter = min(shared or ok)
        res = arena.inject(meter, attack, start=moment, hours=hours)
        arena.reset()
        run_id = f"blind_{attack}"
        doc = arena_run_document(res, meter, res["meta"]["meters"], attack, run_id, None, None, hours, nbd, templates)
        rel = f"runs/{nb['id']}/{run_id}.json"
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(json.dumps(doc, allow_nan=False))
        refs.append({"id": run_id, "meter": meter, "meters": doc["meta"]["meters"], "attack": attack,
                     "start": doc["meta"]["start"], "hours": hours, "size": None, "unit": None, "file": rel})
        print(f"{nb['id']} {run_id}: {meter} at {moment}, {len(doc['alerts'])} alerts")
    return refs


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "web" / "public" / "fixtures"))
    ap.add_argument("--upstream", action="store_true", help="also simulate the shared supply step")
    ap.add_argument("--vote", action="store_true",
                    help="also export 'the vote' (needs data_net/ and results/network/year/)")
    ap.add_argument("--blind", action="store_true",
                    help="also record one Arena run per blind red-team attack on n1 for the attack menu")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    templates = ex.load_templates()
    nbs = [export_neighborhood(nb, DISPLAY_MOMENT, out, templates) for nb in NEIGHBORHOODS]
    if a.blind:
        nbs[0]["runs"] += export_blind(out, templates)
    (out / "neighborhoods.json").write_text(
        json.dumps({"moment": str(DISPLAY_MOMENT), "neighborhoods": nbs}, indent=1, allow_nan=False))
    if a.upstream:
        (out / "upstream_event.json").write_text(json.dumps(export_upstream(DISPLAY_MOMENT, templates), indent=1,
                                                              allow_nan=False))
    if a.vote:
        print(export_vote(out, templates))


if __name__ == "__main__":
    main()
