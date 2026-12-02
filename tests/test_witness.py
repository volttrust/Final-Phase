"""The one number a neighborhood shares, and how peers' numbers are combined."""
import numpy as np
import pandas as pd

from volttrust.network import witness

IDX = pd.date_range("2025-01-01", periods=8, freq="15min")


def test_publish_is_one_per_unit_value_per_timestamp():
    v = np.array([[230.0, 232.0, 0.0]] * 4 + [[241.5, 243.6, 0.0]] * 4)   # third home: outage (0 V)
    train = np.array([True] * 4 + [False] * 4)
    s = witness.publish(v, IDX, train)
    assert isinstance(s, pd.Series) and s.name == "v_pu" and len(s) == 8
    assert np.allclose(s.iloc[:4], 1.0)
    assert np.allclose(s.iloc[4:], 242.55 / 231.0)


def test_network_voltage_is_the_median_and_skips_gaps():
    a = np.array([1.0, 1.0, np.nan, 1.02])
    b = np.array([1.1, np.nan, np.nan, 1.04])
    c = np.array([0.9, 1.2, np.nan, 1.00])
    v = witness.network_voltage([a, b, c], 4)
    assert np.allclose(v[[0, 3]], [1.0, 1.02])
    assert np.isclose(v[1], 1.1)            # median of the two values present
    assert np.isnan(v[2])


def test_no_peers_gives_nan():
    assert np.isnan(witness.network_voltage([], 5)).all()


def test_publish_dir_round_trip(tmp_path):
    rows = [{"timestamp": t, "meter_id": m, "voltage_v": 230.0 + i, "split": "train"}
            for t in IDX for i, m in enumerate(["M001", "M002", "M003"])]
    pd.DataFrame(rows).to_parquet(tmp_path / "meters.parquet", index=False)
    witness.publish_dir(tmp_path)
    got = witness.read_peers([tmp_path], IDX)
    assert len(got) == 1 and np.allclose(got[0], 1.0)
    cols = pd.read_parquet(tmp_path / witness.SHARED).columns.tolist()
    assert cols == ["timestamp", "v_pu"]     # nothing about any home leaves the node
