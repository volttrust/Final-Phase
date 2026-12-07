"""Each alert says which reference judged it and whether the other neighborhoods moved too."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from volttrust.detect import detectors

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import explain as ex  # noqa: E402

T = 96 * 3


def _D(moved_at=None):
    v_net = np.ones(T)
    if moved_at is not None:
        v_net[moved_at:] = 1.05
    used = np.zeros((T, 2, 3), bool)
    used[200:210, 0, 1] = True
    return SimpleNamespace(v_net=v_net, meters=["M001", "M002"], feeder=np.array([0, 1]),
                           phase=np.array([1, 2]), phase_known=np.array([True, True]),
                           head_from_network=used, site=SimpleNamespace(peers=("a", "b")))


def _al():
    return pd.DataFrame({"asset": ["M001", "M002"], "feeder": [None, None],
                         "start_idx": [200, 200], "end_idx": [210, 210]})


def test_alert_on_a_captured_phase_used_the_network():
    al = detectors.network_evidence(_al(), _D(), detectors.Params())
    assert al.network_reference.tolist() == ["network", "local"]
    assert al.network_moved.tolist() == [False, False]
    assert al.network_peers.tolist() == [2, 2]


def test_network_step_is_marked_moved():
    al = detectors.network_evidence(_al(), _D(moved_at=205), detectors.Params())
    assert al.network_moved.all()


def test_without_network_nothing_is_added():
    D = _D()
    D.v_net = None
    assert "network_reference" not in detectors.network_evidence(_al(), D, detectors.Params())


def test_note_only_when_the_network_judged_and_did_not_move():
    T_ = ex.load_templates()
    a = pd.Series({"network_reference": "network", "network_moved": False, "network_peers": 2})
    assert "2 other neighborhoods" in ex.network_note(a, "en", T_)
    assert ex.network_note(a.replace({"network": "local"}), "en", T_) is None
    assert ex.network_note(pd.Series({"rule": "x"}), "en", T_) is None
