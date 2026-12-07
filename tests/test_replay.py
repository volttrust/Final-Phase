"""B6: a meter that repeats an earlier day value for value is named 'replayed'."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from volttrust.detect import detectors, features
from volttrust.detect.detectors import Params, replay_episodes

ROOT = Path(__file__).resolve().parents[1]
DAY = 96


def _fake(T=12 * DAY, H=2, seed=0):
    """Readings that change every interval, rounded like the real meters."""
    rng = np.random.default_rng(seed)
    m = {c: np.round(rng.normal(230 if "volt" in c else 1.0, 2.0, (T, H)), 3) for c in detectors.REPLAY_CHANNELS}
    return SimpleNamespace(m=m)


def _copy(D, j, s, n, lag_days):
    for c in detectors.REPLAY_CHANNELS:
        D.m[c][s:s + n, j] = D.m[c][s - lag_days * DAY:s - lag_days * DAY + n, j]


def test_copied_day_is_one_episode_flagged_after_four_matches():
    D = _fake()
    _copy(D, 1, 9 * DAY, DAY, 7)
    eps = replay_episodes(D, Params())
    assert [(e["meter"], e["lag_days"], e["first"], e["flag"]) for e in eps] == [(1, 7, 9 * DAY, 9 * DAY + 3)]
    assert eps[0]["end"] == 10 * DAY                       # the next real reading breaks it


def test_clean_and_short_coincidences_are_not_flagged():
    D = _fake()
    assert replay_episodes(D, Params()) == []
    _copy(D, 0, 9 * DAY, 3, 2)                              # 3 matching intervals: below 4
    assert replay_episodes(D, Params()) == []


def test_frozen_reading_is_stuck_not_replay():
    D = _fake()
    s = 8 * DAY
    for c in detectors.REPLAY_CHANNELS:                     # frozen for 4 days: equals itself 1..3 days back
        D.m[c][s:s + 4 * DAY, 0] = D.m[c][s - 1, 0]
    assert replay_episodes(D, Params()) == []


def test_missing_readings_inside_a_replay_neither_count_nor_break():
    D = _fake()
    _copy(D, 0, 9 * DAY, DAY, 7)
    for c in detectors.REPLAY_CHANNELS:
        D.m[c][9 * DAY + 2:9 * DAY + 40, 0] = np.nan         # a lost collection batch
    eps = replay_episodes(D, Params())
    assert len(eps) == 1 and eps[0]["flag"] == 9 * DAY + 41 and eps[0]["end"] == 10 * DAY


def test_flag_is_causal():
    D = _fake()
    _copy(D, 1, 9 * DAY, DAY, 7)
    flag = replay_episodes(D, Params())[0]["flag"]
    cut = SimpleNamespace(m={c: v[:flag + 1] for c, v in D.m.items()})
    assert replay_episodes(cut, Params())[0]["flag"] == flag


@pytest.mark.slow
@pytest.mark.parametrize("data", ["data", "data_2026"])
def test_real_data_episodes_are_exactly_the_replay_events(data):
    if not (ROOT / data / "meters.parquet").exists():
        pytest.skip(f"{data}/ not present (data_2026/ is not tracked in git)")
    D = features.load(ROOT / data)
    eps = replay_episodes(D, Params())
    ev = pd.read_csv(ROOT / data / "events.csv")
    rp = ev[ev.anomaly_type == "replay"]
    assert sorted(D.meters[e["meter"]] for e in eps) == sorted(rp.meters)
    for e in eps:
        r = rp[rp.meters == D.meters[e["meter"]]].iloc[0]
        s = D.idx.searchsorted(pd.Timestamp(r.start))
        assert e["lag_days"] == 7 and s <= e["first"] < s + r.duration_intervals
