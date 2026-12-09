"""The operator desk behind the twin's Operator view (app/operator_api.py)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "escalation")]
import operator_api as ops  # noqa: E402

INCIDENT = "AL00221"   # the incident the dashboard's own decision test uses


def test_tier_reason_words_router_rules():
    T = ops.load_templates()
    assert ops.tier_reason("confidence 0.91 >= 0.85", T, "en") != "confidence 0.91 >= 0.85"
    assert ops.tier_reason("a rule nobody wrote", T, "en") == "a rule nobody wrote"
