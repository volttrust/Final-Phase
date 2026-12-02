"""What a neighborhood shares with the others: one number per 15 minutes.

Each node publishes the median reported voltage of its homes, divided by its own median over the
training months. Nothing else leaves the node: no meter number, no reading, no load.

    PYTHONPATH=src python -m volttrust.network.witness data_net/n1 data_net/n2 data_net/n3
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

SHARED = Path("shared") / "witness_v.parquet"


def publish(v_homes: np.ndarray, idx: pd.DatetimeIndex, train: np.ndarray) -> pd.Series:
    """Median voltage of the homes with supply (over 50 V) per timestamp, per unit of its training median."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(np.where(v_homes > 50, v_homes, np.nan), axis=1)
        base = np.nanmedian(med[train])
    return pd.Series(med / base, index=idx, name="v_pu")


def publish_dir(data_dir: str | Path) -> Path:
    d = Path(data_dir)
    mt = pd.read_parquet(d / "meters.parquet", columns=["timestamp", "meter_id", "voltage_v", "split"])
    v = mt.pivot(index="timestamp", columns="meter_id", values="voltage_v")
    split = mt.drop_duplicates("timestamp").set_index("timestamp").loc[v.index, "split"].astype(str)
    s = publish(v.to_numpy(np.float64), pd.DatetimeIndex(v.index), split.to_numpy() == "train")
    out = d / SHARED
    out.parent.mkdir(exist_ok=True)
    s.rename_axis("timestamp").reset_index().to_parquet(out, index=False)
    return out


def read_peers(peer_dirs, idx: pd.DatetimeIndex) -> list[np.ndarray]:
    out = []
    for p in peer_dirs:
        s = pd.read_parquet(Path(p) / SHARED).set_index("timestamp")["v_pu"]
        out.append(s.reindex(idx).to_numpy(np.float64))
    return out


def network_voltage(peers: list[np.ndarray], T: int) -> np.ndarray:
    """Median of the peers' values per timestamp; NaN where no peer has one."""
    if not peers:
        return np.full(T, np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(np.vstack(peers), axis=0)


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(publish_dir(d))
