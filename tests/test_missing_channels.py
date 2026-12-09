"""A meter whose 15-minute profile lacks channels (no voltage, no current: an energy-only profile)
is judged on the channels it does send."""
import dataclasses

import numpy as np
import pytest

from volttrust.detect import detectors, features
from volttrust.detect.detectors import Params

nan = np.nan
NO_VOLTAGE = ("voltage_v", "voltage_min_v", "voltage_max_v", "current_a")
# rules that read power, energy, PV or pushed alarms: an energy-only meter raises them on the same readings
SAME_WITHOUT_VOLTAGE = ("dropout", "stuck", "tamper_alarm", "night_leakage", "register_jump",
                        "pv_inverter_trip", "pv_reading_stuck", "pv_over_report", "pv_underperform")
VOLTAGE_RULES = ("voltage_spike", "voltage_offset", "group_voltage_drop", "group_voltage_rise",
                 "power_identity", "power_identity_persist")


def _without(D, channels):
    return dataclasses.replace(D, m={c: np.full_like(v, nan) if c in channels else v for c, v in D.m.items()})


@pytest.fixture(scope="module")
def full(small_dir):
    D = features.load(small_dir)
    return D, features.residuals(D)


@pytest.fixture(scope="module")
def energy_only(full):
    D = _without(full[0], NO_VOLTAGE)
    return D, features.residuals(D)


def _readings(**cols):
    """(T, H) channels from per-meter columns; every channel not given is NaN."""
    H = len(next(iter(cols.values())))
    m = {c: np.full((2, H), nan) for c in features.CHANNELS}
    for c, v in cols.items():
        m[c] = np.array(v, float).T
    return m


def test_a_reading_is_missing_only_when_the_meter_sent_no_channel():
    m = _readings(voltage_v=[(nan, nan), (230, 230), (nan, nan), (nan, nan)],
                  energy_import_kwh=[(nan, nan), (nan, nan), (12.5, 12.6), (nan, nan)],
                  pv_power_kw=[(nan, nan), (nan, nan), (nan, nan), (1.2, 1.2)])   # the inverter, not the meter
    assert detectors.missing_readings(m)[1].tolist() == [True, False, False, True]


@pytest.mark.parametrize("V, P, Q, e_imp, e_exp, want", [
    (230.0, 0.0, 0.0, (5.0, 5.0), (0.0, 0.0), True),     # voltage decides where the meter sends it
    (0.0, 0.0, 0.0, (5.0, 5.0), (0.0, 0.0), False),      # outage
    (nan, 0.4, 0.1, (5.0, 5.1), (0.0, 0.0), True),       # no voltage: power flows
    (nan, 0.0, 0.05, (5.0, 5.0), (0.0, 0.0), True),      # reactive power alone
    (nan, 0.0, 0.0, (5.0, 5.0), (0.0, 0.0), False),      # nothing flows
    (nan, nan, nan, (5.0, 5.2), (0.0, 0.0), True),       # registers only: import advanced
    (nan, nan, nan, (5.0, 5.0), (1.0, 1.1), True),       # registers only: export advanced
    (nan, nan, nan, (5.0, 5.0), (1.0, 1.0), False),      # registers still
    (nan, nan, nan, (nan, nan), (nan, nan), False),      # sent nothing
])
def test_powered_from_voltage_else_power_else_registers(V, P, Q, e_imp, e_exp, want):
    m = _readings(voltage_v=[(V, V)], active_power_kw=[(P, P)], reactive_power_kvar=[(Q, Q)],
                  energy_import_kwh=[e_imp], energy_export_kwh=[e_exp])
    assert detectors.powered(m)[1, 0] == want


@pytest.mark.filterwarnings("ignore:All-NaN slice:RuntimeWarning")   # nights and lost batches, as in detect()
def test_meter_without_voltage_keeps_its_power_energy_and_pv_flags(full, energy_only):
    f_full, _ = detectors.meter_flags(*full, Params())
    f_eo, _ = detectors.meter_flags(*energy_only, Params())
    assert all(f_full[r].any() for r in ("dropout", "stuck", "register_jump", "pv_inverter_trip"))
    for rule in SAME_WITHOUT_VOLTAGE:
        assert np.array_equal(f_eo[rule], f_full[rule]), rule
    for rule in VOLTAGE_RULES:
        assert not f_eo[rule].any(), rule


def test_forest_without_usable_rows_is_skipped_and_reported(energy_only):
    det = detectors.detect(*energy_only)                     # the forest is on by default
    assert det.iforest["used"] is False and det.iforest["usable_train_rows"] == 0
    assert not det.flags["iforest"].any()


def test_forest_runs_when_meters_send_every_signal(full):
    flag, score, forest, status = detectors.isolation_forest(*full, Params())
    assert status["used"] and forest is not None
    assert status["usable_train_rows"] >= status["rows_needed"]
