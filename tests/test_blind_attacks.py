"""Unit tests for the blind red-team attacks in ``volttrust.sim.blind_attacks``.

Each test works on small synthetic arrays and checks that an attack changes only the
meter, channels and time span it should, by the intended amount, and leaves everything
else untouched. Sensing/reporting attacks are also checked for energy-register
consistency, and the CATALOG is checked for completeness.
"""
from __future__ import annotations

import copy

import numpy as np
import pytest

from volttrust.sim import blind_attacks as ba

STEP_H = 0.25
PF = 0.95
CHANNELS = ("voltage_v", "voltage_min_v", "voltage_max_v", "current_a",
            "active_power_kw", "reactive_power_kvar", "power_factor",
            "energy_import_kwh", "energy_export_kwh")


def make_arrays(T=300, H=4, seed=0):
    """A self-consistent set of channel arrays: P = V*I*pf, registers = running energy."""
    rng = np.random.default_rng(seed)
    d = {}
    d["voltage_v"] = 230.0 + rng.normal(0, 0.5, (T, H))
    d["voltage_min_v"] = d["voltage_v"] - 1.0
    d["voltage_max_v"] = d["voltage_v"] + 1.0
    d["current_a"] = np.abs(rng.normal(1.0, 0.2, (T, H))) + 0.5
    d["active_power_kw"] = d["voltage_v"] * d["current_a"] * PF / 1000.0
    d["reactive_power_kvar"] = d["voltage_v"] * d["current_a"] * np.sqrt(1 - PF ** 2) / 1000.0
    d["power_factor"] = np.full((T, H), PF)
    d["energy_import_kwh"] = 1000.0 + np.cumsum(np.clip(d["active_power_kw"], 0, None), 0) * STEP_H
    d["energy_export_kwh"] = np.cumsum(np.clip(-d["active_power_kw"], 0, None), 0) * STEP_H
    return d


def assert_untouched_except(d_new, d_old, m, s, e, changed_channels):
    """Every channel for every other meter is identical; for meter m, every interval
    outside [s, e) is identical, and channels not in `changed_channels` are identical
    everywhere for m too."""
    H = d_old["voltage_v"].shape[1]
    for c in CHANNELS:
        for mm in range(H):
            if mm != m:
                assert np.array_equal(d_new[c][:, mm], d_old[c][:, mm], equal_nan=True), (c, mm)
        # meter m, outside the window
        assert np.array_equal(d_new[c][:s, m], d_old[c][:s, m], equal_nan=True), (c, "before")
        assert np.array_equal(d_new[c][e:, m], d_old[c][e:, m], equal_nan=True), (c, "after")
        if c not in changed_channels:
            assert np.array_equal(d_new[c][s:e, m], d_old[c][s:e, m], equal_nan=True), (c, "inside")


def assert_registers_consistent(d, m, s, e):
    imp = d["energy_import_kwh"][s - 1:e, m]
    exp = d["energy_export_kwh"][s - 1:e, m]
    p = d["active_power_kw"][s:e, m]
    assert np.allclose(np.diff(imp), np.clip(p, 0, None) * STEP_H)
    assert np.allclose(np.diff(exp), np.clip(-p, 0, None) * STEP_H)


# --------------------------------------------------------------------------- catalogue
def test_catalog_complete():
    required = {"label", "description", "layer", "size_param", "default", "range", "unit",
                "hours", "source"}
    assert len(ba.CATALOG) == 5
    for etype, meta in ba.CATALOG.items():
        assert required <= set(meta), (etype, required - set(meta))
        assert meta["layer"] in ba._LAYERS, (etype, meta["layer"])
        assert isinstance(meta["label"], str) and meta["label"]
        assert isinstance(meta["description"], str) and meta["description"].endswith(".")
        assert isinstance(meta["size_param"], str) and meta["size_param"]
        lo, hi = meta["range"]
        assert lo <= hi
        assert lo <= meta["default"] <= hi, (etype, meta["default"], meta["range"])
        assert isinstance(meta["unit"], str) and meta["unit"]
        assert meta["hours"] > 0
        assert isinstance(meta["source"], str)  # URL or ""


# ----------------------------------------------------------------------- neutral_diversion
def test_neutral_diversion_sensing():
    meas = make_arrays(seed=1)
    rep = copy.deepcopy(meas)
    old_meas = copy.deepcopy(meas)
    old_rep = copy.deepcopy(rep)
    m, s, e, frac = 2, 120, 220, 0.4
    ev = [(0, m, s, e, "neutral_diversion", {"max_diversion": frac})]

    ba.apply_sensing(ev, meas, np.random.default_rng(0))

    n = e - s
    g = 1 - frac * np.linspace(0, 1, n)
    for c in ("current_a", "active_power_kw", "reactive_power_kvar"):
        assert np.allclose(meas[c][s:e, m], old_meas[c][s:e, m] * g), c
    # voltage and power factor untouched; registers rebuilt consistently
    changed = {"current_a", "active_power_kw", "reactive_power_kvar",
               "energy_import_kwh", "energy_export_kwh"}
    assert_untouched_except(meas, old_meas, m, s, e, changed)
    assert_registers_consistent(meas, m, s, e)
    # sensing writes meas only, not rep
    for c in CHANNELS:
        assert np.array_equal(rep[c], old_rep[c], equal_nan=True), c
    # physics identity P = V*I*pf still holds inside the window
    recomputed = meas["voltage_v"][s:e, m] * meas["current_a"][s:e, m] * meas["power_factor"][s:e, m] / 1000.0
    assert np.allclose(meas["active_power_kw"][s:e, m], recomputed)


# ----------------------------------------------------------------------- band_edge_shaving
def test_band_edge_shaving_reporting():
    rep = make_arrays(seed=2)
    old = copy.deepcopy(rep)
    m, s, e, frac = 1, 150, 240, 0.1
    ev = [(0, m, s, e, "band_edge_shaving", {"fraction": frac})]

    ba.apply_reporting(ev, rep, np.random.default_rng(0))

    n = e - s
    g = 1 - frac * np.linspace(0, 1, n)
    for c in ("current_a", "active_power_kw", "reactive_power_kvar"):
        assert np.allclose(rep[c][s:e, m], old[c][s:e, m] * g), c
    # reported energy is strictly lower by month-end (the whole point)
    assert rep["energy_import_kwh"][e - 1, m] < old["energy_import_kwh"][e - 1, m]
    changed = {"current_a", "active_power_kw", "reactive_power_kvar",
               "energy_import_kwh", "energy_export_kwh"}
    assert_untouched_except(rep, old, m, s, e, changed)
    assert_registers_consistent(rep, m, s, e)


# ------------------------------------------------------------------- weather_matched_replay
def test_weather_matched_replay_reporting():
    rep = make_arrays(seed=3)
    old = copy.deepcopy(rep)
    m, s, e, scale, back_days = 0, 200, 240, 1.2, 1
    back = back_days * ba.DAY
    ev = [(0, m, s, e, "weather_matched_replay", {"scale": scale, "back_days": back_days})]

    ba.apply_reporting(ev, rep, np.random.default_rng(0))

    for c in ("voltage_v", "voltage_min_v", "voltage_max_v", "power_factor"):
        assert np.allclose(rep[c][s:e, m], old[c][s - back:e - back, m]), c
    for c in ("current_a", "active_power_kw", "reactive_power_kvar"):
        assert np.allclose(rep[c][s:e, m], old[c][s - back:e - back, m] * scale), c
    changed = set(ba.REPORT)  # every reported channel is overwritten
    assert_untouched_except(rep, old, m, s, e, changed)
    assert_registers_consistent(rep, m, s, e)


# -------------------------------------------------------------- load_correlated_read_loss
def test_load_correlated_read_loss_collection():
    rep = make_arrays(T=64, H=3, seed=4)
    # make batches 3 and 6 the two highest-load batches for meter 2
    rep["active_power_kw"][24:32, 2] = 5.0
    rep["active_power_kw"][48:56, 2] = 4.0
    old = copy.deepcopy(rep)
    m, s, e, batch_len, frac = 2, 0, 64, 8, 0.25   # 8 batches, drop ceil(0.25*8)=2
    ctx = {"batch_len": batch_len, "collection_log": []}
    ev = [(0, m, s, e, "load_correlated_read_loss", {"drop_fraction": frac})]

    ba.apply_collection(ev, rep, ctx)

    assert len(ctx["collection_log"]) == 2
    dropped = {(r["start"], r["end"]) for r in ctx["collection_log"]}
    assert dropped == {(24, 32), (48, 56)}          # the highest-load batches
    for a, b in dropped:
        for c in ba.REPORT:
            assert np.all(np.isnan(rep[c][a:b, m])), c
    # every interval NOT in a dropped batch, and every other meter, is untouched
    keep = np.ones(64, bool)
    for a, b in dropped:
        keep[a:b] = False
    for c in CHANNELS:
        assert np.array_equal(rep[c][keep, m], old[c][keep, m], equal_nan=True), c
        for mm in (0, 1):
            assert np.array_equal(rep[c][:, mm], old[c][:, mm], equal_nan=True), (c, mm)


# ------------------------------------------------------------------------ fake_outage_alarm
def test_fake_outage_alarm_only_touches_ctx():
    meas = make_arrays(seed=5)
    rep = copy.deepcopy(meas)
    old_meas = copy.deepcopy(meas)
    old_rep = copy.deepcopy(rep)
    m, s, e, n_pulses = 3, 40, 80, 2
    ctx = {"alarms": []}
    ev = [(0, m, s, e, "fake_outage_alarm", {"n_pulses": n_pulses})]

    ba.apply_alarm(ev, ctx)

    assert len(ctx["alarms"]) == 2 * n_pulses
    assert sum(a["alarm"] == "power_cut" for a in ctx["alarms"]) == n_pulses
    assert sum(a["alarm"] == "power_restore" for a in ctx["alarms"]) == n_pulses
    assert all(a["meter"] == m for a in ctx["alarms"])
    assert all(s <= a["t"] < e for a in ctx["alarms"])
    # no reading array moved at all
    for c in CHANNELS:
        assert np.array_equal(meas[c], old_meas[c], equal_nan=True), c
        assert np.array_equal(rep[c], old_rep[c], equal_nan=True), c


# ------------------------------------------------------------------------- apply() dispatch
def test_apply_dispatches_each_layer():
    meas = make_arrays(seed=6)
    rep = copy.deepcopy(meas)
    old_meas = copy.deepcopy(meas)
    old_rep = copy.deepcopy(rep)
    ctx = {"batch_len": 8, "collection_log": [], "alarms": []}
    ev = [
        (0, 0, 120, 160, "neutral_diversion", {"max_diversion": 0.3}),       # meas, meter 0
        (1, 1, 120, 160, "band_edge_shaving", {"fraction": 0.1}),            # rep,  meter 1
        (2, 2, 100, 164, "load_correlated_read_loss", {"drop_fraction": 0.5}),  # rep NaN, meter 2
        (3, 3, 40, 80, "fake_outage_alarm", {"n_pulses": 1}),                # ctx alarms, meter 3
    ]

    ba.apply(ev, meas, rep, np.random.default_rng(0), ctx)

    # sensing hit meas meter 0 but not rep meter 0
    assert not np.allclose(meas["active_power_kw"][120:160, 0], old_meas["active_power_kw"][120:160, 0])
    assert np.array_equal(rep["active_power_kw"][:, 0], old_rep["active_power_kw"][:, 0])
    # reporting hit rep meter 1 but not meas meter 1
    assert not np.allclose(rep["active_power_kw"][120:160, 1], old_rep["active_power_kw"][120:160, 1])
    assert np.array_equal(meas["active_power_kw"][:, 1], old_meas["active_power_kw"][:, 1])
    # collection dropped batches for meter 2 and logged them
    assert len(ctx["collection_log"]) >= 1
    assert np.any(np.isnan(rep["active_power_kw"][100:164, 2]))
    # alarms appended for meter 3; its arrays untouched
    assert len(ctx["alarms"]) == 2
    assert np.array_equal(meas["active_power_kw"][:, 3], old_meas["active_power_kw"][:, 3])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
