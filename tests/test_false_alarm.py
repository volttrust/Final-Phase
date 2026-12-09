"""A pushed power-cut alarm that the meter's own readings contradict is a data problem, not an outage.

Found by the blind red team (docs/blind_attacks.md, fake_outage_alarm): before this rule the detector
never checked an alarm against the readings, and a fake alarm went unseen."""
import dataclasses

import numpy as np
import pandas as pd
import pytest

from volttrust.detect import detectors, features


@pytest.fixture(scope="module")
def full(small_dir):
    D = features.load(small_dir)
    return D, features.residuals(D)


def _powered_moment(D):
    """An interval where home 0 reports a normal minimum voltage for the next hour."""
    v = D.m["voltage_min_v"][:, 0]
    ok = np.flatnonzero(np.isfinite(v) & (v > 200))
    for t in ok:
        if t + 4 < D.T and (np.isfinite(v[t:t + 4]) & (v[t:t + 4] > 200)).all():
            return int(t)
    raise RuntimeError("no powered hour for home 0")


def _flag(D, R, t, vmin_window=None):
    m = dict(D.m)
    if vmin_window is not None:
        m["voltage_min_v"] = m["voltage_min_v"].copy()
        m["voltage_min_v"][t:t + len(vmin_window), 0] = vmin_window
    alarms = pd.DataFrame({"t": [t], "meter": [0], "alarm": ["power_cut"]})
    Dx = dataclasses.replace(D, m=m, alarms=alarms)
    flags, _ = detectors.meter_flags(Dx, R, detectors.Params())
    return flags["alarm_contradicted"]


def test_a_cut_alarm_with_the_voltage_staying_up_is_flagged_on_that_home(full):
    D, R = full
    t = _powered_moment(D)
    f = _flag(D, R, t)
    assert f[t, 0]
    assert not f[:, 1:].any() and not f[: t, 0].any()


def test_a_real_cut_with_the_voltage_collapsing_is_not_flagged(full):
    D, R = full
    t = _powered_moment(D)
    assert not _flag(D, R, t, vmin_window=[0.0, 0.0, 0.0]).any()


def test_an_alarm_with_no_readings_to_check_is_not_flagged(full):
    D, R = full
    t = _powered_moment(D)
    assert not _flag(D, R, t, vmin_window=[np.nan, np.nan, np.nan]).any()


def test_the_rule_reads_as_a_false_alarm_data_problem():
    verdict, subtype = next((r[1], r[2]) for r in detectors.RULES if r[0] == "alarm_contradicted")
    assert (verdict, subtype) == ("data_quality", "false_alarm")
