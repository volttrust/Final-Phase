"""A shared MV line: upstream events and the MV walk are the same in every neighborhood using it."""
from pathlib import Path

import numpy as np
import pandas as pd

from volttrust.sim.config import SimConfig
from volttrust.sim.simulate import simulate

ROOT = Path(__file__).resolve().parents[1]
SHORT = dict(start="2025-06-01 00:00", end="2025-08-31 23:45",
             train_end="2025-06-30 23:45", val_end="2025-07-31 23:45")
UPSTREAM = {"voltage_sag", "mv_undervoltage", "tap_swell", "frequency_excursion"}


def _events(sim):
    ev = pd.DataFrame(sim["labels"].events)
    return ev[["anomaly_type", "start", "end", "params", "scope"]]


def test_default_config_reproduces_the_committed_seed42_data(sim_data_dir):
    for f in ("events.csv",):
        assert (Path(sim_data_dir) / f).read_text() == (ROOT / "data" / f).read_text()
    cols = ["timestamp", "meter_id", "voltage_v"]
    a = pd.read_parquet(Path(sim_data_dir) / "meters.parquet", columns=cols)
    b = pd.read_parquet(ROOT / "data" / "meters.parquet", columns=cols)
    pd.testing.assert_frame_equal(a, b)


def test_network_seed_shares_upstream_events_and_the_mv_walk():
    a = simulate(SimConfig(seed=1, network_seed=5, **SHORT), verbose=False)
    b = simulate(SimConfig(seed=2, network_seed=5, **SHORT), verbose=False)
    ea, eb = _events(a), _events(b)
    up_a = ea[ea.anomaly_type.isin(UPSTREAM)].reset_index(drop=True)
    up_b = eb[eb.anomaly_type.isin(UPSTREAM)].reset_index(drop=True)
    assert len(up_a) > 0
    pd.testing.assert_frame_equal(up_a, up_b)
    assert (up_a.scope == "network").all()
    loc_a = ea[~ea.anomaly_type.isin(UPSTREAM)]
    loc_b = eb[~eb.anomaly_type.isin(UPSTREAM)]
    assert not loc_a[["anomaly_type", "start"]].reset_index(drop=True).equals(
        loc_b[["anomaly_type", "start"]].reset_index(drop=True))
    assert np.array_equal(a["mv_walk"], b["mv_walk"])


def test_without_network_seed_walks_differ():
    a = simulate(SimConfig(seed=1, **SHORT), verbose=False)
    b = simulate(SimConfig(seed=2, **SHORT), verbose=False)
    assert not np.array_equal(a["mv_walk"], b["mv_walk"])
