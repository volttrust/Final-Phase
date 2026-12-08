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


def test_only_attack_verdicts_carry_a_pattern():
    """Keyed on the detector's top alert, never on the simulator's event family."""
    inflated = twin.pattern_of("pv_inflated_report", 168.0, [_alert("M030", "pv_reading_high", 0.80)])
    assert inflated["key"] == "pv_inflated_report:pv_reading_high"
    step = {"asset": "F1-A", "verdict": "grid_event", "subtype": "mv_voltage_step", "confidence": 0.82}
    assert twin.pattern_of("tap_swell", 2.0, [step]) is None
    assert twin.pattern_of("bias_voltage", 744.0, [_alert("M021", "drift", 0.84)]) is None
    assert twin.pattern_of("stuck", 5.0, [_alert("M010", "stuck", 0.9), _alert("M010", "falsified", 0.5)]) is None


def test_injected_size_reads_the_params_cell():
    assert twin.injected_size('{"offset_v": 8.398436770294008, "current_adjusted_to_keep_power_identity": true}')         == (8.4, "V")
    assert twin.injected_size('{"mv_rise_pu": 0.061575694748812894}') == (0.06, "pu")
    assert twin.injected_size('{"inflation": 1.4804031195452172}') == (1.48, "x")
    assert twin.injected_size("{}") == (None, None)
    assert twin.injected_size(float("nan")) == (None, None)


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


import pytest  # noqa: E402

needs_data = pytest.mark.skipif(not (ROOT / "data" / "meters_true.parquet").exists(),
                                reason="regenerate data/meters_true.parquet first (web/README.md, Refresh the data)")


@pytest.fixture(scope="module")
def n1():
    return twin.load_neighborhood(twin.NEIGHBORHOODS[0])


@needs_data
def test_homes_lists_every_home_with_its_solar_details(n1):
    rows = twin.homes(twin.NEIGHBORHOODS[0], twin.DISPLAY_MOMENT, n1)
    assert len(rows) == 48
    assert len({(r["feeder"], r["pole"], r["side"]) for r in rows}) == 48
    solar = [r for r in rows if r["hasPv"]]
    assert len(solar) == 14
    assert all(r["pvExpectedKwh"] is not None and r["panelStatus"] for r in solar)
    assert all(r["pvSource"] is None and r["panelStatus"] is None for r in rows if not r["hasPv"])
    assert {r["testable"] for r in rows} <= {"ok", "no_collected_readings", "alert_already_running"}


@needs_data
def test_recorded_run_is_the_phase1_result_for_that_event(n1):
    ev = twin.pick_event(n1["events"], n1["alerts"], "coordinated_fdi")
    assert ev is not None and ev.split == "test"
    doc = twin.run_document(ev, n1, twin.ex.load_templates())
    expected = n1["alerts"][n1["alerts"].matched_event == ev.event_id]
    assert {a["alert_id"] for a in doc["alerts"]} <= set(expected.alert_id)
    assert doc["alerts"], "the Phase 1 detector caught every coordinated attack on seed 42"
    assert {a["verdict"] for a in doc["alerts"]} == {"data_quality"}
    assert all(r["tier"] for r in doc["routing"])
    assert set(doc["explanations"]) == {a["alert_id"] for a in doc["alerts"]}
    assert all(e["headline"] for e in doc["explanations"].values())
    assert doc["meta"]["meter"] in doc["meta"]["meters"]
    assert len(doc["true_series"]["t"]) == len(doc["reported_series"]["t"])
    assert doc["meta"]["start"] in doc["reported_series"]["t"]
    assert not re.search(r"M\d{3}", json.dumps(doc["pattern"]))


@needs_data
def test_recorded_supply_step_is_a_grid_event(n1):
    ev = twin.pick_event(n1["events"], n1["alerts"], "tap_swell")
    doc = twin.run_document(ev, n1, twin.ex.load_templates())
    assert {a["verdict"] for a in doc["alerts"]} == {"grid_event"}
    assert doc["pattern"] is None


@needs_data
def test_an_arena_run_with_no_alert_is_still_a_valid_run(n1):
    """An attack the detector does not see has no alerts, no routing and no pattern, not a crash."""
    series = {"t": ["2025-10-14 00:00:00"], "voltage_v": [230.0], "active_power_kw": [0.4]}
    res = {"alerts": [], "true_series": series, "reported_series": series,
           "meta": {"start": "2025-10-14 00:00:00", "window_start": "2025-10-10 00:00:00",
                    "window_end": "2025-10-17 23:45:00"}}
    doc = twin.arena_run_document(res, "M015", ["M015"], "fake_outage_alarm", "blind_fake_outage_alarm",
                                  None, None, 2.0, n1, twin.ex.load_templates())
    assert (doc["alerts"], doc["routing"], doc["explanations"], doc["pattern"]) == ([], [], {}, None)
    assert doc["meta"]["meter"] == "M015" and doc["meta"]["attack"] == "fake_outage_alarm"


FIXTURES = ROOT / "web/public/fixtures"


@pytest.mark.skipif(not list((FIXTURES / "runs/n1").glob("blind_*.json")),
                    reason="run export_twin_fixtures.py --blind first")
def test_every_blind_attack_has_a_recorded_run_in_the_menu():
    from volttrust.sim import blind_attacks
    n1_runs = json.loads((FIXTURES / "neighborhoods.json").read_text())["neighborhoods"][0]["runs"]
    refs = {r["attack"]: r for r in n1_runs}
    for attack in blind_attacks.CATALOG:
        ref = refs[attack]
        doc = json.loads((FIXTURES / ref["file"]).read_text())
        assert doc["meta"]["attack"] == attack and ref["meter"] in doc["meta"]["meters"]
        assert set(doc["explanations"]) == {a["alert_id"] for a in doc["alerts"]}
        assert len(doc["routing"]) == len(doc["alerts"])
        assert doc["meta"]["start"] in doc["reported_series"]["t"]
