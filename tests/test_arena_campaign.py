"""The arena campaign driver (scripts/arena_campaign.py), with a stand-in arena so it runs in seconds."""
import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("arena_campaign", ROOT / "scripts/arena_campaign.py")
campaign = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(campaign)


class FakeArena:
    """Answers like volttrust.arena: 10 testable homes, even-numbered homes are caught."""
    NEEDS_DAY_ATTACKS = {"drift_voltage"}

    DEFAULT_HOURS = {"slow_theft": 480.0, "short_theft": 48.0}

    def __init__(self):
        self.injected = []
        self.searched = []

    def find_clean_moments(self, hours, n, search, min_testable_share=0.8):
        self.searched.append((hours, min_testable_share))
        return [{"start": pd.Timestamp("2025-09-01") + pd.Timedelta(days=7 * i)} for i in range(n)]

    def testable_meters(self, start, hours, attack=None, size=None):
        return {f"M{i:03d}": ("ok" if i <= 10 else "no_collected_readings") for i in range(1, 13)}

    def self_test(self, start, hours, attack, size, meters, csv_path=None):
        rows = []
        for m in meters:
            self.injected.append((attack, size, str(start), m))
            caught = int(m[1:]) % 2 == 0
            rows.append({"start": str(start), "meter": m, "detected": caught, "judged_right": caught,
                         "judged_right_strict": False, "phase_only": m == "M001",
                         "reason_not_testable": "ok" if caught else "missed"})
        return {}, pd.DataFrame(rows)


def test_wilson_range_matches_hand_computed_values():
    lo, hi = campaign.wilson(4, 4)
    assert lo == pytest.approx(0.510, abs=1e-3) and hi == 1.0
    lo, hi = campaign.wilson(180, 200)
    assert lo == pytest.approx(0.8506, abs=1e-3) and hi == pytest.approx(0.9343, abs=1e-3)
    assert campaign.wilson(0, 0) == (0.0, 1.0)


def test_runs_spread_over_moments_and_sizes(tmp_path):
    fake = FakeArena()
    out = tmp_path / "runs.csv"
    campaign.run_campaign(fake, ["bias_voltage"], runs=12, n_moments=2, out=out, code="v1")
    df = pd.read_csv(out)
    assert len(df) == 12
    assert df.groupby(["moment", "size"]).size().tolist() == [2] * 6
    assert set(df.meter) <= {f"M{i:03d}" for i in range(1, 11)}      # never an untestable home


def test_an_attack_without_size_runs_once_per_moment(tmp_path):
    fake = FakeArena()
    out = tmp_path / "runs.csv"
    campaign.run_campaign(fake, ["stuck"], runs=6, n_moments=3, out=out, code="v1")
    df = pd.read_csv(out)
    assert len(df) == 6 and df["size"].isna().all()
    assert df.groupby("moment").size().tolist() == [2, 2, 2]


def test_a_rerun_with_the_same_code_injects_nothing_new(tmp_path):
    fake = FakeArena()
    out = tmp_path / "runs.csv"
    campaign.run_campaign(fake, ["bias_voltage"], runs=12, n_moments=2, out=out, code="v1")
    first = len(fake.injected)
    campaign.run_campaign(fake, ["bias_voltage"], runs=12, n_moments=2, out=out, code="v1")
    assert len(fake.injected) == first and len(pd.read_csv(out)) == 12


def test_new_attacks_or_changed_code_run_again(tmp_path):
    fake = FakeArena()
    out = tmp_path / "runs.csv"
    campaign.run_campaign(fake, ["bias_voltage"], runs=12, n_moments=2, out=out, code="v1")
    campaign.run_campaign(fake, ["bias_voltage", "stuck"], runs=12, n_moments=2, out=out, code="v1")
    assert len(fake.injected) == 24
    campaign.run_campaign(fake, ["bias_voltage"], runs=12, n_moments=2, out=out, code="v2")
    assert len(fake.injected) == 36
    df = pd.read_csv(out)
    assert sorted(df.code.unique()) == ["v1", "v2"]


def test_long_attacks_run_at_the_longest_span_a_home_can_be_judged(tmp_path):
    """Past three days almost no home has every batch collected, so no moment would qualify."""
    fake = FakeArena()
    campaign.run_campaign(fake, ["slow_theft", "short_theft", "stuck"], runs=2, n_moments=1,
                          out=tmp_path / "runs.csv", code="v1")
    df = pd.read_csv(tmp_path / "runs.csv")
    assert df.groupby("attack").hours.first().to_dict() == {"short_theft": 48.0, "slow_theft": 72.0, "stuck": 6.0}
    shares = dict(fake.searched)
    assert shares[6.0] == 0.8 and shares[48.0] < 0.8 and shares[72.0] < 0.8


def test_summary_counts_and_ranges():
    rows = pd.DataFrame({
        "code": "v1", "attack": "replay", "size": [7] * 10, "hours": 6.0, "moment": "2025-09-01",
        "meter": [f"M{i:03d}" for i in range(10)],
        "detected": [True] * 8 + [False] * 2,
        "judged_right": [True] * 7 + [False] * 3,
        "phase_only": [False] * 9 + [True],
        "reason_not_testable": ["ok"] * 8 + ["missed"] * 2,
    })
    s = campaign.summarize(rows, code="v1")
    r = s[(s.attack == "replay") & (s["size"] == "all")].iloc[0]
    assert (r.runs, r.found_home, r.found_phase_only, r.missed, r.right_verdict) == (10, 8, 1, 1, 7)
    assert r.found_home_rate == pytest.approx(0.8)
    lo, hi = campaign.wilson(8, 10)
    assert (r.found_home_lo, r.found_home_hi) == (pytest.approx(lo), pytest.approx(hi))


def test_summary_ignores_rows_from_other_code_versions():
    rows = pd.DataFrame({"code": ["v1", "v2"], "attack": "stuck", "size": [None, None], "hours": 6.0,
                         "moment": "2025-09-01", "meter": ["M001", "M002"], "detected": [True, False],
                         "judged_right": [True, False], "phase_only": [False, False],
                         "reason_not_testable": ["ok", "missed"]})
    s = campaign.summarize(rows, code="v2")
    assert s[s["size"] == "all"].iloc[0].runs == 1
