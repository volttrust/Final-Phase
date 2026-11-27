"""A forced supply step for the twin's upstream event changes only its own window."""
import numpy as np
import pandas as pd

from volttrust.sim.config import SimConfig
from volttrust.sim.simulate import simulate

START = "2025-03-10 10:00"


def test_forced_supply_step_changes_only_its_window():
    base = simulate(SimConfig(seed=11), verbose=False)
    step = simulate(SimConfig(seed=11, forced_supply_step={"start": START, "hours": 2.0, "rise_pu": 0.05}),
                    verbose=False)
    s = int(base["idx"].searchsorted(pd.Timestamp(START)))
    e = s + 8
    va, vb = base["true"]["voltage_v"], step["true"]["voltage_v"]
    assert np.array_equal(va[:s], vb[:s])
    assert np.array_equal(va[e:], vb[e:])
    assert 1.03 < float(np.nanmedian(vb[s:e] / va[s:e])) < 1.07
    assert len(base["labels"].events) == len(step["labels"].events)
