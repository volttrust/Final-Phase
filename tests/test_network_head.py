"""The network-predicted head replaces a phase's home median only when that median was captured."""
import dataclasses

import numpy as np
import pytest

from volttrust.detect import features
from volttrust.detect.site import Site

S = slice(3000, 3010)


def _grid(T=96 * 40, seed=0):
    rng = np.random.default_rng(seed)
    v_net = 1 + 0.01 * np.sin(np.arange(T) / 50) + rng.normal(0, 0.001, T)
    i = rng.uniform(5, 40, (T, 1, 3))
    v = 240 * v_net[:, None, None] - 0.05 * i + rng.normal(0, 0.2, (T, 1, 3))
    train = np.arange(T) < T // 2
    return v, v_net, i, train


def test_a_captured_phase_uses_the_network_prediction():
    v, v_net, i, train = _grid()
    v[S, 0, 0] += 11
    vh, used = features.network_head(v, v_net, i, train, k=4.0)
    assert used[S, 0, 0].all()
    assert not used[:, 0, 1:].any() and not used[:2990].any() and not used[3020:].any()
    expected = 240 * v_net[S] - 0.05 * i[S, 0, 0]
    assert np.abs(vh[S, 0, 0] - expected).max() < 1.5


def test_every_phase_moving_together_keeps_the_local_median():
    v, v_net, i, train = _grid()
    v[S] += 11
    _, used = features.network_head(v, v_net, i, train, k=4.0)
    assert not used.any()


def test_no_network_value_keeps_the_local_median():
    v, v_net, i, train = _grid()
    v[S, 0, 0] += 11
    v_net[S] = np.nan
    _, used = features.network_head(v, v_net, i, train, k=4.0)
    assert not used.any()


def test_one_interval_is_not_enough():
    v, v_net, i, train = _grid()
    v[3000, 0, 0] += 11
    _, used = features.network_head(v, v_net, i, train, k=4.0)
    assert not used.any()


def test_a_phase_without_supply_keeps_its_median():
    v, v_net, i, train = _grid()
    v[S, 0, 0] = 0.0
    vh, used = features.network_head(v, v_net, i, train, k=4.0)
    assert not used.any() and (vh[S, 0, 0] == 0).all()


def test_half_of_the_groups_departing_keeps_the_local_median():
    v, v_net, i, train = _grid()
    v = np.concatenate([v, v - 0.3], axis=1)
    i = np.concatenate([i, i], axis=1)
    v[S, 0, :] += 11
    _, used = features.network_head(v, v_net, i, train, k=4.0)
    assert not used.any()
    v[S, 0, 1:] -= 11
    _, used = features.network_head(v, v_net, i, train, k=4.0)
    assert used[S, 0, 0].all() and used.sum() == used[S, 0, 0].sum()


def test_network_is_a_site_without_a_substation_meter():
    assert not Site(head_meter="network", peers=("x",)).has_head
    assert not Site(head_meter="none").has_head and Site().has_head


def test_rebuild_head_follows_injected_readings(sim_data_dir):
    D = features.load(sim_data_dir, Site(head_meter="none"))
    f, p = 0, int(np.bincount(D.phase[D.feeder == 0]).argmax())
    sel = np.flatnonzero((D.feeder == f) & (D.phase == p))[:5]
    m = {c: a.copy() for c, a in D.m.items()}
    m["voltage_v"][4000:4024, sel] += 11
    D2 = features.rebuild_head(dataclasses.replace(D, m=m))
    lift = np.nanmedian(D2.h["voltage_v"][4000:4024, f, p] - D.h["voltage_v"][4000:4024, f, p])
    assert lift > 5                       # 8 homes per phase in seed 42: 5 liars are the majority
    D_head = features.load(sim_data_dir, Site())
    assert features.rebuild_head(D_head) is D_head   # a real substation meter is never rebuilt


def test_network_head_without_peers_is_rejected():
    with pytest.raises(ValueError, match="peers"):
        Site(head_meter="network")
