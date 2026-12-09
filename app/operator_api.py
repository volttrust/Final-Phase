"""The operator desk behind the twin's Operator view.

The alert queue, explanations, routing and hash-chained decision log of app/dashboard.py, as
JSON-ready dicts. scripts/arena_server.py serves them under /ops/; `respond` maps one request to a
desk call. The Streamlit dashboard imports route_once and tier_reason from here, so both screens
route and word decisions with the same code while both exist.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "escalation", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from volttrust import provenance  # noqa: E402
import incidents  # noqa: E402
from explain import (Data, band, evidence, explain, headline_only, load_templates,  # noqa: E402
                     owner_message, read_alerts, signal_frame, with_conformal)
from router import Event, Router, SnapshotStore  # noqa: E402

POLICY = ROOT / "escalation" / "policy.yaml"
READ_COLS = ["timestamp", "meter_id", "feeder", "phase", "voltage_v", "voltage_min_v", "voltage_max_v",
             "current_a", "active_power_kw", "reactive_power_kvar", "power_factor",
             "energy_import_kwh", "energy_export_kwh", "pv_power_kw"]


def route_once(r: Router, inc: pd.Series, members: pd.DataFrame, d: Data, reason: str, snapshots: Path) -> dict:
    """B1: the AI decision for this incident, routed and logged once (one row listing all its
    alerts) the first time it is opened, with the data window of all its alerts and a snapshot
    of the raw readings."""
    last = r.last_decision(inc.incident_id, "ai")
    if last and (last["payload"].get("incident") or inc.n_alerts == 1):
        return last
    win = incidents.merge_windows([provenance.data_window(a, d.meters) for _, a in members.iterrows()])
    snap = provenance.snapshot_bytes(provenance.snapshot_frame(win, d.readings, d.head))
    ref = SnapshotStore(snapshots).save(inc.incident_id, snap)
    n_feeder = int((d.meters.feeder == inc.feeder).sum())
    # hard-trigger inputs are passed on when the alert rows have them (incidents.alert_record);
    # Event.from_verdict keeps a safe default for any that are missing
    events = [Event.from_verdict(incidents.alert_record(a), meters_on_feeder=n_feeder, reasons=[reason])
              for _, a in members.iterrows()]
    r.route_incident(inc.incident_id, events, assets=list(inc.assets), data_window=win, snapshot_ref=ref)
    return r.last_decision(inc.incident_id, "ai")


def tier_reason(rule: str, T: dict, lang: str) -> str:
    rr = T["router_reasons"]
    if rule.endswith("; never silent"):
        return tier_reason(rule.removesuffix("; never silent"), T, lang) + (" ; " if lang == "fr" else "; ") + rr["never silent"][lang]
    if rule in rr:
        return rr[rule][lang]
    m = re.match(r"confidence ([\d.]+) >= ([\d.]+)", rule)
    if m:
        c, b = m.groups()
        s = rr["confidence_at_least"][lang].format(c=c, b=b)
        return s.replace(".", ",") if lang == "fr" else s
    m = re.match(r"confidence ([\d.]+) below", rule)
    if m:
        s = rr["confidence_below"][lang].format(c=m.group(1))
        return s.replace(".", ",") if lang == "fr" else s
    return rule
