"""The arena campaign driver (scripts/arena_campaign.py), with a stand-in arena so it runs in seconds."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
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


def test_slow_attacks_get_the_longest_fair_span(tmp_path):
    """Theft and slow sensor faults take days to show; 6 hours would only measure the first hours."""
    fake = FakeArena()
    campaign.run_campaign(fake, ["theft_bypass", "drift_current", "spike"], runs=2, n_moments=1,
                          out=tmp_path / "runs.csv", code="v1")
    hours = pd.read_csv(tmp_path / "runs.csv").groupby("attack").hours.first().to_dict()
    assert hours == {"drift_current": 72.0, "spike": 6.0, "theft_bypass": 72.0}


def test_an_attack_only_runs_on_homes_it_can_change(tmp_path):
    """An inverter attack changes the inverter's own reading: only homes that report one."""
    fake = FakeArena()
    pv = np.full((4, 12), np.nan)
    pv[:, [1, 3]] = 0.5                                      # M002 and M004 share their inverter reading
    fake.INVERTER_ATTACKS = {"pv_reading_stuck"}
    fake._require = lambda: SimpleNamespace(meters=[f"M{i:03d}" for i in range(1, 13)], m={"pv_power_kw": pv})
    campaign.run_campaign(fake, ["pv_reading_stuck"], runs=20, n_moments=2, out=tmp_path / "runs.csv", code="v1")
    df = pd.read_csv(tmp_path / "runs.csv")
    assert set(df.meter) == {"M002", "M004"} and len(df) == 4


def test_summary_counts_only_runs_at_the_current_length():
    rows = pd.DataFrame({"code": "v1", "attack": "theft_bypass", "size": [0.5] * 3, "hours": [6.0, 72.0, 72.0],
                         "moment": "2025-09-01", "meter": ["M001", "M002", "M003"],
                         "detected": [False, True, False], "judged_right": [False, True, False],
                         "phase_only": [False, False, False], "reason_not_testable": ["missed", "ok", "missed"]})
    s = campaign.summarize(rows, code="v1", hours={"theft_bypass": 72.0})
    assert s[s["size"] == "all"].iloc[0].runs == 2
    s = campaign.summarize(rows, code="v1", hours={"theft_bypass": 72.0}, homes={"theft_bypass": {"M003"}})
    assert s[s["size"] == "all"].iloc[0].runs == 1


def test_a_new_result_column_does_not_break_the_runs_file(tmp_path):
    """The self-test gained a column: rows from both versions must still read as one table."""
    fake = FakeArena()
    out = tmp_path / "runs.csv"
    campaign.run_campaign(fake, ["stuck"], runs=2, n_moments=1, out=out, code="v1")
    plain = fake.self_test
    fake.self_test = lambda *a, **k: (plain(*a, **k)[0], plain(*a, **k)[1].assign(in_suspects=True))
    campaign.run_campaign(fake, ["stuck"], runs=2, n_moments=1, out=out, code="v2")
    df = pd.read_csv(out)
    assert len(df) == 4 and df.in_suspects.isna().sum() == 2 and df.in_suspects.notna().sum() == 2


def test_summary_counts_and_ranges():
    rows = pd.DataFrame({
        "code": "v1", "attack": "replay", "size": [7] * 10, "hours": 6.0, "moment": "2025-09-01",
        "meter": [f"M{i:03d}" for i in range(10)],
        "detected": [True] * 8 + [False] * 2,
        "judged_right": [True] * 7 + [False] * 3,
        "phase_only": [False] * 9 + [True],
        "in_suspects": [False] * 9 + [True],
        "reason_not_testable": ["ok"] * 8 + ["missed"] * 2,
    })
    s = campaign.summarize(rows, code="v1")
    r = s[(s.attack == "replay") & (s["size"] == "all")].iloc[0]
    assert (r.runs, r.found_home, r.found_phase_only, r.missed, r.right_verdict) == (10, 8, 1, 1, 7)
    assert r.in_suspects == 1 and r.in_suspects_rate == pytest.approx(0.1)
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
