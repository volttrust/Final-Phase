"""Export the digital twin's data files from the Phase 1 VoltTrust code and results (main branch only).

    PYTHONPATH=src python scripts/export_twin_fixtures.py
    PYTHONPATH=src python scripts/export_twin_fixtures.py --upstream   # also the shared supply step (Task 13)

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
METERS_PER_FEEDER = 24


def pattern_of(attack: str, hours: float, alerts: list[dict]) -> dict | None:
    """What a confirmed attack teaches other neighborhoods: its shape, never readings, meters or times."""
    if not alerts:
        return None
    top = max(alerts, key=lambda a: a["confidence"])
    return {"key": f"{attack}:{top['subtype']}", "attack": attack, "verdict": top["verdict"],
            "subtype": top["subtype"],
            "nMeters": len({a["asset"] for a in alerts if str(a["asset"]).startswith("M")}),
            "hours": round(float(hours), 1)}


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
