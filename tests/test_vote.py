"""'The vote': two real Arena runs in the twin's run shape, and the outcome they recorded."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "web/public/fixtures/runs/n1"
RUN_KEYS = {"meta", "alerts", "routing", "true_series", "reported_series", "cleaned_series",
            "explanations", "evidence", "pattern"}
META_KEYS = {"meter", "meters", "attack", "eventId", "size", "unit", "start", "hours", "durationHours",
             "window_start", "window_end", "recorded"}


@pytest.mark.skipif(not (FIX / "vote_network.json").exists(), reason="run export_twin_fixtures.py --vote first")
def test_vote_documents_have_the_twin_run_shape():
    for name in ("vote_alone", "vote_network"):
        doc = json.loads((FIX / f"{name}.json").read_text())
        assert RUN_KEYS <= set(doc)
        assert META_KEYS <= set(doc["meta"])
        assert set(doc["explanations"]) == {a["alert_id"] for a in doc["alerts"]}
    net = json.loads((FIX / "vote_network.json").read_text())
    assert set(net["witness"]) == {"t", "n2", "n3"}
    assert len(net["witness"]["t"]) == len(net["witness"]["n2"])


@pytest.mark.skipif(not (ROOT / "results/network/vote_outcome.json").exists(), reason="no recorded vote")
def test_vote_outcome_is_recorded_for_both_heads():
    rec = json.loads((ROOT / "results/network/vote_outcome.json").read_text())
    assert {"none", "network", "moment", "colluders"} <= set(rec)
    assert len(rec["colluders"]) == 5
    assert rec["none"] == "honest blamed"
    assert rec["network"] == "caught, falsified"
