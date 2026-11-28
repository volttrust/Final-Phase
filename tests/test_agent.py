"""Tests for the agent. Uses a tiny fake `cards` object so they run without B5;
they check the agent's behavior, not the real signing (that is in test_cards.py)."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fastapi.testclient import TestClient

from volttrust.agent.api import create_app
from volttrust.agent.casebase import CaseBase
from volttrust.agent.graph import Deps, build_agent
from volttrust.agent.explainer import RuleExplainer
from volttrust.agent.privacy import PrivacyError, sanitize

CARD = {"attack_type": "bypass", "signals": ["voltage", "regional"], "shape": "step",
        "size_bucket": "medium", "duration_bucket": "small", "meters_bucket": "large"}
DF = pd.DataFrame([{"score": 0.9, "meter": "123456789", "ts": "2026-08-01 10:00"}] * 3)


def fake_cards():
    return SimpleNamespace(
        card_from_alert=lambda row: dict(CARD),
        export_card=lambda ev, node, key, operator_confirmed: {"card": dict(CARD), "sig": "x"})


def make(seen=0):
    cb = CaseBase()
    for i in range(seen):
        cb.add(CARD, f"node{i}")
    d = Deps(get_alert=lambda i: DF.iloc[i].to_dict(), make_card=lambda r: dict(CARD),
             casebase=cb, explainer=RuleExplainer(), node_id="me")
    return d


def test_privacy_blocks_identifiers():
    with pytest.raises(PrivacyError):
        sanitize({"shape": "meter 123456"})
    with pytest.raises(PrivacyError):
        sanitize({"pattern_notes": ["seen 2026-08-01"]})
    assert "meter" not in sanitize({"meter": "x", "shape": "ramp"})


def test_agent_never_acts_and_flags_coordination():
    d = make(seen=3)
    s = build_agent(d)(0)
    assert s["seen_at"] == 3 and s["analysis"]["coordinated_flag"]
    assert s["proposal"]["requires_operator_confirmation"] and s["proposal"]["acted"] is False
    assert "supervisor" in s["proposal"]["action"]


def test_no_flag_below_three_and_log_hashes_only():
    d = make(seen=2)
    s = build_agent(d)(0)
    assert not s["analysis"]["coordinated_flag"]
    assert all(set(e) == {"step", "hash"} for e in s["log"])
    # raw fields from the alert never reach the audit log
    assert "123456789" not in str(d.audit) and "2026-08-01" not in str(d.audit)


def test_explainer_is_deterministic_and_mentions_review():
    ctx = dict(CARD, seen_at=3, coordinated_flag=True)
    a, src = RuleExplainer().explain(ctx)
    assert src == "rules" and a == RuleExplainer().explain(ctx)[0]
    assert "supervisor" in a and "STEG must review" in a


def test_explainer_handles_unknown_fields():
    text, _ = RuleExplainer().explain({})
    assert "anomaly" in text


def test_api_flow():
    d = make()
    c = fake_cards()
    app = create_app(d, DF, store=None, cards=c)
    cl = TestClient(app)
    assert cl.post("/investigate/99").status_code == 404
    assert cl.post("/investigate/0").json()["proposal"]["acted"] is False
    assert cl.post("/cards/export", json={"alert_id": 0}).status_code == 403
    assert cl.post("/cards/export", json={"alert_id": 0, "operator_confirmed": True}).status_code == 200
    bad = dict(CARD, shape="meter 1234567")
    assert cl.post("/cards/import", json={"card": bad, "origin": "n1"}).status_code == 422
    for o in ("n1", "n2", "n3"):
        assert cl.post("/cards/import", json={"card": CARD, "origin": o}).status_code == 200
    assert cl.post("/investigate/0").json()["analysis"]["coordinated_flag"] is True


def test_casebase_similarity():
    cb = CaseBase(); cb.add(CARD, "a")
    assert cb.neighborhoods_seen(CARD) == 1
    other = {"attack_type": "equipment", "signals": ["current"], "shape": "ramp",
             "size_bucket": "small", "duration_bucket": "large", "meters_bucket": "small"}
    assert cb.neighborhoods_seen(other) == 0
