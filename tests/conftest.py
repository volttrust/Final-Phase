import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from volttrust.sim.config import SimConfig  # noqa: E402
from volttrust.sim.simulate import simulate, write  # noqa: E402


@pytest.fixture(scope="session")
def small_sim():
    cfg = SimConfig(seed=7, start="2025-06-01 00:00", end="2025-08-31 23:45",
                    train_end="2025-06-30 23:45", val_end="2025-07-31 23:45")
    return simulate(cfg, verbose=False)


@pytest.fixture(scope="session")
def small_dir(small_sim, tmp_path_factory):
    d = tmp_path_factory.mktemp("small")
    write(small_sim, d)
    return d


@pytest.fixture(scope="session")
def sim_data_dir(tmp_path_factory):
    """data/ as `python -m volttrust.sim.simulate --seed 42` writes it, including the
    git-ignored meters_true.parquet. Same contents as the committed data/ files."""
    out = tmp_path_factory.mktemp("data")
    write(simulate(SimConfig(seed=42), verbose=False), out)
    return out
