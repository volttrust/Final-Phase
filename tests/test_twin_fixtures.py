"""The twin's fixture export: helpers first, data checks in Task 3."""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import export_twin_fixtures as twin  # noqa: E402


def _alert(asset, subtype, confidence):
    return {"asset": asset, "verdict": "data_quality", "subtype": subtype, "confidence": confidence}


def test_pattern_keeps_the_shape_and_no_meter_numbers():
    alerts = [_alert("M013", "falsified", 0.87), _alert("M021", "falsified", 0.73), _alert("F1-A", "energy_gap", 0.70)]
    p = twin.pattern_of("coordinated_fdi", 8.0, alerts)
    assert p == {"key": "coordinated_fdi:falsified", "attack": "coordinated_fdi", "verdict": "data_quality",
                 "subtype": "falsified", "nMeters": 2, "hours": 8.0}
    assert not re.search(r"M\d{3}", json.dumps(p))


def test_pattern_is_none_without_alerts():
    assert twin.pattern_of("stuck", 6.0, []) is None


def test_alert_dict_is_plain_json():
    row = pd.Series({"alert_id": "AL01285", "asset": "F1-A", "feeder": "F1", "phase": np.nan, "rule": "head_mv_step",
                     "subtype": "mv_voltage_step", "verdict": "grid_event", "confidence": np.float64(0.82),
                     "t_start": pd.Timestamp("2025-08-21 10:00"), "t_end": pd.Timestamp("2025-08-21 12:00"),
                     "detected_at": pd.NaT, "rules_fired": ["head_mv_step"], "neighbors_affected": 1.0})
    d = twin.alert_dict(row)
    assert d["phase"] is None and d["detected_at"] is None
    assert d["t_start"] == "2025-08-21 10:00:00"
    assert json.loads(json.dumps(d)) == d


def test_display_window_pads_a_day_and_caps_long_events():
    start = pd.Timestamp("2025-09-25 10:45")
    idx = twin.display_window(start, start + pd.Timedelta(days=37))
    assert idx[0] == start - pd.Timedelta(days=1)
    assert idx[-1] == start + pd.Timedelta(hours=72 + 24) - pd.Timedelta(minutes=15)
    assert (idx[1] - idx[0]) == pd.Timedelta(minutes=15)


def test_series_for_keeps_gaps_as_null():
    idx = pd.date_range("2025-10-14 12:00", periods=3, freq="15min")
    frame = pd.DataFrame({"voltage_v": [230.0, 231.5], "active_power_kw": [1.0, 1.2]}, index=idx[[0, 2]])
    s = twin.series_for(frame, idx)
    assert s == {"t": [str(t) for t in idx], "voltage_v": [230.0, None, 231.5], "active_power_kw": [1.0, None, 1.2]}
