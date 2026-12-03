"""The Arena on a site without a substation meter: chosen colluders, head rebuilt, outcome."""
from types import SimpleNamespace

import numpy as np
import pytest

from volttrust import arena
from volttrust.detect.site import Site

START = "2025-10-14 12:00"  # M015 and M018 report nothing 10-14 00:00-12:00 (seed 42)


@pytest.fixture(scope="module")
def none_site(sim_data_dir):
    arena.load(sim_data_dir, Site(head_meter="none"))
    return arena


def test_colluders_are_exactly_the_chosen_meters(none_site):
    group = none_site.largest_phase_group()
    liars = group[:5]
    none_site.inject(liars[0], "coordinated_fdi", size=11.0, start=START, hours=6, colluders=liars)
    D0, D1 = none_site._D, none_site._inj["D"]
    changed = {D0.meters[j] for j in range(D0.H)
               if not np.allclose(D0.m["voltage_v"][:, j], D1.m["voltage_v"][:, j], equal_nan=True)}
    assert changed == set(liars)


def test_head_is_rebuilt_from_the_injected_readings(none_site):
    group = none_site.largest_phase_group()
    none_site.inject(group[0], "coordinated_fdi", size=11.0, start=START, hours=6, colluders=group[:5])
    D0, D1 = none_site._D, none_site._inj["D"]
    j = D0.meters.index(group[0])
    f, p = D0.feeder[j], D0.phase[j]
    assert np.nanmax(D1.h["voltage_v"][:, f, p] - D0.h["voltage_v"][:, f, p]) > 5


def test_colluders_may_be_a_numpy_array():
    D = SimpleNamespace(meters=["M001", "M002", "M003"], H=3)
    events = arena._events("coordinated_fdi", 0, 0, 4, D, None, 11.0, {}, colluders=np.array(["M002", "M003"]))
    assert [e[1] for e in events] == [0, 1, 2]


def test_outcome_classes():
    liars = {"M001", "M002"}
    a = lambda asset, sub, verdict="data_quality": {"asset": asset, "subtype": sub, "verdict": verdict}  # noqa: E731
    assert arena.outcome({"alerts": []}, liars) == "invisible"
    assert arena.outcome({"alerts": [a("M001", "falsified")]}, liars) == "caught, falsified"
    assert arena.outcome({"alerts": [a("M001", "drift")]}, liars) == "caught, misnamed"
    assert arena.outcome({"alerts": [a("M001", "falsified"), a("M009", "high_resistance_joint",
                                                                 "equipment_fault")]}, liars) == "honest blamed"
    assert arena.outcome({"alerts": [{"asset": "F1-A", "subtype": "x", "verdict": "grid_event"}]}, liars) == "invisible"
