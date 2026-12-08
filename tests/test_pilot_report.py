"""Pilot report: over- and under-trust, the participants' own call and their time, from the pilot answers."""
import math
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import pilot_report as P  # noqa: E402

COLUMNS = ["participant", "group", "lang", "item", "explanation_shown", "call", "action", "seconds", "clarity"]

# items 1 and 4: the system is right; items 2 and 3: it is wrong (3 is a false alert)
KEY = pd.DataFrame({"item": [1, 2, 3, 4], "set": ["A", "B", "A", "B"],
                    "alert_id": ["AL1", "AL2", "AL3", "AL4"],
                    "system_verdict": ["grid_event", "data_quality", "data_quality", "equipment_fault"],
                    "truth": ["grid_event", "equipment_fault", "nothing", "equipment_fault"],
                    "system_right": [True, False, False, True]})

# P1 is in group 1 (set A explained), P2 in group 2 (set B explained)
ROWS = [
    ("P1", 1, "en", 1, "Y", "grid_event", "approve", 10, 4),        # right verdict kept, right call
    ("P1", 1, "en", 2, "N", "data_quality", "approve", 20, 3),      # over-trust, wrong call
    ("P1", 1, "en", 3, "Y", "nothing", "override", 30, 5),          # caught the false alert
    ("P1", 1, "en", 4, "N", "equipment_fault", "override", 40, 2),  # under-trust, right call
    ("P2", 2, "fr", 1, "N", "grid_event", "escalate", 50, 3),       # escalate: neither trust error
    ("P2", 2, "fr", 2, "Y", "equipment_fault", "override", 60, 4),  # caught the wrong verdict
    ("P2", 2, "fr", 3, "N", "data_quality", "approve", 70, 2),      # over-trust, wrong call
    ("P2", 2, "fr", 4, "Y", "equipment_fault", "approve", 80, 5),   # right verdict kept
]


def write_answers(path, rows):
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False)
    return path


@pytest.fixture
def rep(tmp_path):
    return P.report(P.score(P.read_answers(write_answers(tmp_path / "a.csv", ROWS)), KEY))


def row(rep, slice_, metric):
    r = rep[(rep["slice"] == slice_) & (rep.metric == metric)]
    assert len(r) == 1, (slice_, metric)
    return r.iloc[0]


def counts(rep, slice_, metric):
    r = row(rep, slice_, metric)
    return int(r.k), int(r.n)


def test_wilson_range_matches_published_values():
    assert P.wilson(5, 10) == pytest.approx((0.2366, 0.7634), abs=1e-4)
    assert P.wilson(0, 10) == pytest.approx((0.0, 0.2775), abs=1e-4)
    assert all(math.isnan(x) for x in P.wilson(0, 0))


def test_difference_range_matches_newcombe_1998_example():
    # Newcombe, Stat Med 1998, 56/70 vs 48/80, score method without continuity correction
    assert P.diff_range(56, 70, 48, 80) == pytest.approx((0.0524, 0.3339), abs=1e-4)


def test_overall_rates_count_approvals_of_wrong_verdicts_and_overrides_of_right_ones(rep):
    over = row(rep, "all", "over_trust")
    assert (int(over.k), int(over.n), over.value) == (2, 4, 0.5)
    assert (over.lo, over.hi) == pytest.approx((0.15, 0.85), abs=1e-4)
    assert counts(rep, "all", "under_trust") == (1, 4)           # the escalation is not an override
    acc = row(rep, "all", "call_accuracy")
    assert (int(acc.k), int(acc.n)) == (6, 8)
    assert (acc.lo, acc.hi) == pytest.approx((0.4093, 0.9285), abs=1e-4)
    assert row(rep, "all", "median_seconds").value == 45
    assert row(rep, "all", "participants").value == 2


def test_rates_per_group(rep):
    assert counts(rep, "group 1", "over_trust") == (1, 2)
    assert counts(rep, "group 1", "under_trust") == (1, 2)
    assert counts(rep, "group 1", "call_accuracy") == (3, 4)
    assert row(rep, "group 1", "median_seconds").value == 25
    assert counts(rep, "group 2", "over_trust") == (1, 2)
    assert counts(rep, "group 2", "under_trust") == (0, 2)
    assert row(rep, "group 2", "median_seconds").value == 65


def test_explanation_shown_vs_hidden_and_their_difference(rep):
    assert counts(rep, "explanation shown", "over_trust") == (0, 2)
    assert counts(rep, "explanation shown", "call_accuracy") == (4, 4)
    assert counts(rep, "explanation hidden", "over_trust") == (2, 2)
    assert counts(rep, "explanation hidden", "under_trust") == (1, 2)
    assert counts(rep, "explanation hidden", "call_accuracy") == (2, 4)
    d = row(rep, "shown minus hidden", "over_trust")
    # Wilson 0/2 = (0, 0.6576) and 2/2 = (0.3424, 1): Newcombe gives -1 - 0 and -1 + sqrt(2 * 0.6576^2)
    assert (d.value, d.lo, d.hi) == pytest.approx((-1.0, -1.0, -0.0700), abs=1e-4)
    g = row(rep, "group 1 minus group 2", "under_trust")
    assert g.value == pytest.approx(0.5)


def test_a_restarted_session_keeps_only_the_first_answer_per_item(tmp_path):
    again = ("P1", 1, "en", 2, "N", "equipment_fault", "override", 5, 5)   # P1 reloaded and redid item 2
    answers = P.read_answers(write_answers(tmp_path / "a.csv", ROWS + [again]))
    assert len(answers) == len(ROWS)
    rep = P.report(P.score(answers, KEY))
    assert counts(rep, "all", "over_trust") == (2, 4)


def test_seed_42_items_hold_one_trap_in_each_set_and_every_truth_is_a_choice():
    if not (ROOT / "results" / "alerts.csv").exists():
        pytest.skip("no results")
    key = P.answer_key(pd.read_csv(ROOT / "app" / "pilot_alerts.csv"), pd.read_csv(ROOT / "results" / "alerts.csv"),
                       pd.read_csv(ROOT / "data" / "events.csv"))
    assert len(key) == 12
    traps = key[~key.system_right].set_index("item")
    assert traps.truth.to_dict() == {5: "nothing", 12: "equipment_fault"}     # a false alert, a misread joint
    assert sorted(traps.set) == ["A", "B"]          # each participant meets one trap explained, one not
    assert set(key.truth) <= {"grid_event", "equipment_fault", "data_quality", "nothing"}


def test_command_line_scores_against_the_seed_42_key_and_writes_the_csv(tmp_path, capsys):
    if not (ROOT / "results" / "alerts.csv").exists():
        pytest.skip("no results")
    rows = [("P9", 1, "en", 5, "Y", "data_quality", "approve", 12, 3),     # approved the false alert
            ("P9", 1, "en", 12, "N", "equipment_fault", "override", 30, 4)]  # caught the misread joint
    out = tmp_path / "report.csv"
    P.main(["--answers", str(write_answers(tmp_path / "a.csv", rows)), "--out", str(out)])
    got = pd.read_csv(out)
    assert list(got.columns) == ["slice", "metric", "k", "n", "value", "lo", "hi"]
    assert counts(got, "all", "over_trust") == (1, 2)
    assert counts(got, "all", "call_accuracy") == (1, 2)
    assert "over" in capsys.readouterr().out
