import pytest
from volttrust.network.cards import CardStore, export_card

KEYS = {"A": b"kA", "B": b"kB", "C": b"kC", "D": b"kD"}
EV = dict(attack_type="replay", signals=["voltage", "power"], shape="step",
          size_pct=8, duration_h=12, n_meters=3)


def test_roundtrip_seen_at_one():
    store = CardStore(KEYS, "B")
    assert store.import_card(export_card(EV, "A", KEYS["A"], True))
    r = store.lookup("replay", ["power", "voltage"], "step")
    assert r["text"] == "seen at 1 other neighborhood" and not r["auto_action_allowed"]


def test_needs_operator_confirmation():
    with pytest.raises(PermissionError):
        export_card(EV, "A", KEYS["A"], False)


def test_tamper_and_extra_fields_rejected():
    c = export_card(EV, "A", KEYS["A"], True)
    store = CardStore(KEYS, "B")
    with pytest.raises(ValueError):
        store.import_card({**c, "shape": "ramp"})
    with pytest.raises(ValueError):
        store.import_card({**c, "meter_id": "M-17"})


def test_replay_and_coordinated():
    store = CardStore(KEYS, "D")
    c = export_card(EV, "A", KEYS["A"], True)
    assert store.import_card(c) and not store.import_card(c)
    for n in "BC":
        store.import_card(export_card(EV, n, KEYS[n], True))
    assert store.lookup("replay", ["voltage", "power"], "step")["possible_coordinated_attack"]


def test_card_from_real_alert_columns_has_no_time_or_meter():
    import pandas as pd
    from volttrust.network.cards import card_from_alert
    alert = pd.Series(dict(asset="M035", subtype="outage", rule="head_outage",
                           t_start="2025-01-14 05:30:00", t_end="2025-01-14 07:45:00",
                           max_abs_voltage_resid_v=0, max_abs_identity_resid=0.0006,
                           voltage_slope_v_per_day=0.07, neighbors_affected=0.875,
                           shap_top="{'feature': 'r_v', 'value': -4.4}",
                           matched_event="EV0025"))            # answer key must be ignored
    ev = card_from_alert(alert)
    card = export_card(ev, "A", KEYS["A"], True)
    flat = str(card)
    assert "M035" not in flat and "2025" not in flat and "EV0025" not in flat
    assert card["shape"] == "ramp" and card["duration_bucket"] == "1-6h" and card["meters_bucket"] == ">10"
    assert card["signals"] == ["power_identity", "r_v"]


def test_privacy_check_and_k_anonymity():
    from volttrust.network.cards import check_card_privacy, k_anonymity
    a = export_card(EV, "A", KEYS["A"], True)
    b = export_card(EV, "B", KEYS["B"], True)
    assert check_card_privacy(a) == []
    assert "meter id" in check_card_privacy({**a, "signals": ["M017"]})
    assert "timestamp/date" in check_card_privacy({**a, "shape": "2025-01-14"})
    assert k_anonymity([a, b], k=2)["risky"] == {}
    assert len(k_anonymity([a], k=2)["risky"]) == 1
