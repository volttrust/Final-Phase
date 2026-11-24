"""A3: trusted data stream (volttrust.detect.clean)."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from volttrust.detect import clean as C

ROOT = Path(__file__).resolve().parents[1]
T, H = 40, 2


def _grid():
    """Two homes, 40 intervals; home M001 has a +6 V voltage sensor bias in rows 10..19."""
    rng = np.random.default_rng(0)
    v_true = 230 + rng.normal(0, 0.2, (T, H))
    p = 0.8 + 0.1 * np.sin(np.arange(T) / 5)[:, None] * np.ones((1, H))
    pf = np.full((T, H), 0.95)
    i = p * 1000 / (v_true * pf)
    e_imp = np.cumsum(p * 0.25, axis=0) + 100
    m = {"voltage_v": v_true.copy(), "voltage_min_v": v_true - 1, "voltage_max_v": v_true + 1,
         "current_a": i, "active_power_kw": p.copy(), "reactive_power_kvar": p * 0.33, "power_factor": pf,
         "energy_import_kwh": e_imp, "energy_export_kwh": np.zeros((T, H))}
    m["voltage_v"][10:20, 0] += 6
    m["active_power_kw"][10:20, 0] *= (v_true[10:20, 0] + 6) / v_true[10:20, 0]
    D = SimpleNamespace(m=m, T=T, H=H, meters=["M001", "M002"], split=np.array(["train"] * 10 + ["val"] * 30))
    R = SimpleNamespace(v_hat=v_true + rng.normal(0, 0.05, (T, H)), sigma_v=np.array([0.2, 0.2]))
    return D, R, v_true, p


def _alert(rule="voltage_offset", subtype="bias", verdict="data_quality", tier="T1", s=10, e=20, asset="M001"):
    return pd.DataFrame([{"alert_id": "AL1", "asset": asset, "rule": rule, "subtype": subtype, "verdict": verdict,
                          "start_idx": s, "end_idx": e, "tier": tier}])


def test_automatic_bias_alert_is_cleaned_inside_its_window_only():
    D, R, v_true, p_true = _grid()
    cl = C.clean(D, R, _alert())
    v = cl.values["voltage_v"]
    assert cl.replaced["voltage_v"][10:20, 0].all()
    assert np.abs(v[10:20, 0] - v_true[10:20, 0]).max() < 0.5          # back near the truth
    assert np.abs(cl.values["active_power_kw"][10:20, 0] - p_true[10:20, 0]).max() < 0.01
    outside = np.ones((T, H), bool)
    outside[10:20, 0] = False
    for c in C.CHANNELS:
        assert not cl.replaced[c][outside].any()
        np.testing.assert_array_equal(cl.values[c][outside], D.m[c][outside])
    assert cl.flagged[10:20, 0].all() and not cl.flagged[outside].any()
    assert cl.why[12, 0].startswith("AL1 bias T1: voltage <- feeder physics model")


@pytest.mark.parametrize("tier", ["T3", "T4", "T0"])
def test_alerts_waiting_for_a_person_or_log_only_are_never_cleaned(tier):
    D, R, *_ = _grid()
    cl = C.clean(D, R, _alert(tier=tier))
    assert not any(cl.replaced[c].any() for c in C.CHANNELS)
    assert not cl.flagged.any() and (cl.why == "").all()


@pytest.mark.parametrize("verdict", ["grid_event", "equipment_fault"])
def test_real_events_keep_their_readings(verdict):
    D, R, *_ = _grid()
    cl = C.clean(D, R, _alert(verdict=verdict))
    assert not any(cl.replaced[c].any() for c in C.CHANNELS)


def test_feeder_level_alert_is_not_cleaned():
    D, R, *_ = _grid()
    assert not C.clean(D, R, _alert(asset="F1-A")).flagged.any()


def test_values_that_agree_with_physics_are_kept():
    D, R, *_ = _grid()
    D.m["voltage_v"][10:20, 0] -= 6                                     # remove the bias: nothing to fix
    D.m["active_power_kw"][:] = D.m["current_a"] * D.m["voltage_v"] * 0.95 / 1000
    cl = C.clean(D, R, _alert())
    assert not cl.replaced["voltage_v"].any()
    assert cl.flagged[10:20, 0].all()
    assert "checked: agrees with physics, value kept" in cl.why[12, 0]


def test_dropout_fills_only_the_missing_values():
    D, R, v_true, p_true = _grid()
    D.m["voltage_v"][10:20, 0] -= 6
    for c in C.CHANNELS + ("energy_import_kwh", "energy_export_kwh", "power_factor"):
        D.m[c][14:17, 0] = np.nan                                       # 3 intervals lost
    cl = C.clean(D, R, _alert(rule="dropout", subtype="dropout", s=14, e=17))
    for c in ("voltage_v", "current_a", "active_power_kw"):
        assert np.isfinite(cl.values[c][14:17, 0]).all(), c
        assert cl.replaced[c][14:17, 0].all()
    # the power rebuilt from the registers is right on average over the gap
    assert abs(cl.values["active_power_kw"][14:17, 0].mean() - p_true[14:17, 0].mean()) < 0.02


def test_stuck_keeps_reported_power_and_current():
    D, R, *_ = _grid()
    D.m["voltage_v"][10:20, 0] -= 6
    for c in C.CHANNELS + ("energy_import_kwh", "energy_export_kwh"):
        D.m[c][14:20, 0] = D.m[c][13, 0]                                 # frozen
    cl = C.clean(D, R, _alert(rule="stuck", subtype="stuck", s=14, e=20))
    assert not cl.replaced["active_power_kw"].any() and not cl.replaced["current_a"].any()


def test_power_spike_is_replaced_by_the_registers():
    D, R, _, p_true = _grid()
    D.m["voltage_v"][10:20, 0] -= 6
    D.m["active_power_kw"][10:20, 0] = p_true[10:20, 0]
    D.m["active_power_kw"][15, 0] *= 6                                   # reporting spike, registers fine
    cl = C.clean(D, R, _alert(rule="power_identity", subtype="spike", s=15, e=16))
    assert cl.replaced["active_power_kw"][15, 0]
    assert abs(cl.values["active_power_kw"][15, 0] - p_true[15, 0]) < 0.01
    assert not cl.replaced["current_a"].any()


def test_unclear_cause_is_flagged_not_replaced():
    D, R, *_ = _grid()
    cl = C.clean(D, R, _alert(rule="iforest", subtype="unusual_pattern", tier="T2"))
    assert not any(cl.replaced[c].any() for c in C.CHANNELS)
    assert cl.flagged[10:20, 0].all() and "flagged only: cause unclear" in cl.why[10, 0]


def test_v_hat_is_the_voltage_model_estimate(small_sim, tmp_path):
    from volttrust.detect import features
    from volttrust.sim.simulate import write
    write(small_sim, tmp_path)
    D = features.load(tmp_path)
    R = features.residuals(D)
    both = np.isfinite(R.r_v) & np.isfinite(R.v_hat)
    np.testing.assert_allclose(R.v_hat[both], (D.m["voltage_v"] - R.r_v)[both], atol=1e-6)
    gap = ~np.isfinite(D.m["voltage_v"]) & np.isfinite(R.P_fill)
    if gap.any():                                       # an estimate also where the reading is lost
        assert np.isfinite(R.v_hat[gap]).mean() > 0.9


REPORT = ROOT / "results" / "trusted_readings_report.csv"


@pytest.mark.skipif(not REPORT.exists(), reason="no report yet")
def test_report_never_cleans_t3_and_cuts_the_error():
    rep = pd.read_csv(REPORT)
    chk = rep[rep.channel == "check"].set_index("metric").value.astype(float)
    assert chk["replaced_in_t3_or_t0_only_windows"] == 0
    assert chk["replaced_outside_automatic_data_alerts"] == 0
    t = rep[(rep.months == "test") & (rep.channel != "check")].set_index("channel")
    assert (t.mae_cleaned.astype(float) <= t.mae_raw.astype(float) + 1e-12).all()   # no channel got worse
