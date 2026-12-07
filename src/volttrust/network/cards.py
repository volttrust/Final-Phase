"""B5 - Pattern cards: export after operator confirmation, import at another node
"""
import hashlib
import hmac
import json
import secrets

ALLOWED = {"card_id", "node", "attack_type", "signals", "shape",
           "size_bucket", "duration_bucket", "meters_bucket", "sig"}
SHAPES = {"step", "ramp"}
COORDINATED_THRESHOLD = 3          # decision D3: 3+ matching neighborhoods -> person at STEG


def _bucket(x, edges, labels):
    for e, lab in zip(edges, labels):
        if x < e:
            return lab
    return labels[-1]


def size_bucket(pct_of_normal):      # relative size of the deviation
    if pct_of_normal is None:
        return "unknown"
    return _bucket(pct_of_normal, [5, 15], ["<5%", "5-15%", ">15%"])


def duration_bucket(hours):
    return _bucket(hours, [1, 6, 24], ["<1h", "1-6h", "6-24h", ">1d"])


def meters_bucket(n):
    return _bucket(n, [2, 5, 11], ["1", "2-4", "5-10", ">10"])


NOMINAL_V = 230.0
HOMES_PER_NODE = 48
DRIFT_SLOPE_V_PER_DAY = 0.05      # |slope| above this -> "ramp", else "step" (tune on your data)


def card_from_alert(alert):
    """Build the `event` dict for export_card from ONE row of results/alerts.csv
    (a pandas Series or dict) that an operator has confirmed.

    Uses only detector outputs (never the answer-key columns). Time stamps are
    used only to compute a duration and are then dropped. Heuristics (adjust if needed):
      attack_type : alert['subtype']
      signals     : voltage if the voltage residual is non-zero, power_identity if
                    the identity residual is non-zero, plus the SHAP top signal
      shape       : ramp when the voltage slope is large (drift), else step
      size_pct    : biggest voltage residual as % of 230 V (None if unavailable)
      n_meters    : share of neighbours affected x 48 homes, at least 1
    """
    import ast
    import pandas as pd

    def num(x):
        try:
            v = float(x)
            return 0.0 if v != v else v
        except (TypeError, ValueError):
            return 0.0

    signals = set()
    if num(alert.get("max_abs_voltage_resid_v")) > 0:
        signals.add("voltage")
    if num(alert.get("max_abs_identity_resid")) > 0:
        signals.add("power_identity")
    top = alert.get("shap_top")
    if isinstance(top, str) and top.strip():
        try:
            signals.add(str(ast.literal_eval(top)["feature"]))
        except (ValueError, SyntaxError, KeyError):
            pass
    if not signals:
        signals.add(str(alert.get("rule", "unknown")))
    hours = (pd.to_datetime(alert["t_end"]) - pd.to_datetime(alert["t_start"])).total_seconds() / 3600 + 0.25
    resid = num(alert.get("max_abs_voltage_resid_v"))
    return dict(
        attack_type=str(alert.get("subtype", "unknown")),
        signals=sorted(signals),
        shape="ramp" if abs(num(alert.get("voltage_slope_v_per_day"))) > DRIFT_SLOPE_V_PER_DAY else "step",
        size_pct=(resid / NOMINAL_V * 100) if resid > 0 else None,
        duration_h=hours,
        n_meters=max(1, round(num(alert.get("neighbors_affected")) * HOMES_PER_NODE)),
    )


def _canonical(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def _tag(key, body):
    return hmac.new(key, _canonical(body), hashlib.sha256).hexdigest()


def export_card(event, node_id, key, operator_confirmed):
    """event: dict(attack_type, signals, shape, size_pct, duration_h, n_meters)."""
    if not operator_confirmed:                      # decision D3
        raise PermissionError("cards are exported only after an operator confirms the event")
    if event["shape"] not in SHAPES:
        raise ValueError("shape must be 'step' or 'ramp'")
    body = {
        "card_id": secrets.token_hex(8),            # random nonce, not a time
        "node": node_id,                            # pseudonym of the neighborhood
        "attack_type": event["attack_type"],
        "signals": sorted(event["signals"]),
        "shape": event["shape"],
        "size_bucket": size_bucket(event["size_pct"]),
        "duration_bucket": duration_bucket(event["duration_h"]),
        "meters_bucket": meters_bucket(event["n_meters"]),
    }
    return {**body, "sig": _tag(key, body)}


def _pattern(card):
    return (card["attack_type"], tuple(card["signals"]), card["shape"])


class CardStore:
    """Cards imported by one node. keyring: {node_id: secret bytes}."""

    def __init__(self, keyring, own_node):
        self.keyring, self.own = keyring, own_node
        self.seen = {}          # pattern -> set of other node ids
        self.ids = set()        # replay protection

    def import_card(self, card):
        if not set(card) <= ALLOWED:
            raise ValueError(f"unexpected fields: {set(card) - ALLOWED}")
        key = self.keyring.get(card["node"])
        body = {k: v for k, v in card.items() if k != "sig"}
        if key is None or not hmac.compare_digest(_tag(key, body), card.get("sig", "")):
            raise ValueError("bad signature or unknown node")
        if card["node"] == self.own or card["card_id"] in self.ids:
            return False
        self.ids.add(card["card_id"])
        self.seen.setdefault(_pattern(card), set()).add(card["node"])
        return True

    def lookup(self, attack_type, signals, shape):
        """What the local alert shows: 'seen at N other neighborhoods'."""
        n = len(self.seen.get((attack_type, tuple(sorted(signals)), shape), ()))
        return {"seen_at_other_neighborhoods": n,
                "text": f"seen at {n} other neighborhood" + ("" if n == 1 else "s"),
                "possible_coordinated_attack": n >= COORDINATED_THRESHOLD,
                "auto_action_allowed": False}       # shared knowledge never acts alone (C31)


# ----------------------------------------------------------- privacy checks
import re as _re

_FORBIDDEN = {
    "meter id": _re.compile(r"\bM\d{3}\b"),
    "timestamp/date": _re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2}"),
    "event id": _re.compile(r"\bEV\d{3,}\b"),
    "feeder/phase": _re.compile(r"\bF[12]-?[ABC]?\b"),
}


def check_card_privacy(card):
    """Return a list of problems (empty = clean). Scans every value of an exported card."""
    text = json.dumps({k: v for k, v in card.items() if k not in ("sig", "card_id", "node")})
    return [name for name, rx in _FORBIDDEN.items() if rx.search(text)]


def k_anonymity(cards, k=2):
    """Groups of cards sharing the same bucket combination, and those smaller than k.
    A group of 1 means that exact description may single out one neighborhood's event."""
    groups = {}
    for c in cards:
        key = (c["attack_type"], tuple(c["signals"]), c["shape"],
               c["size_bucket"], c["duration_bucket"], c["meters_bucket"])
        groups.setdefault(key, set()).add(c["node"])
    risky = {key: len(nodes) for key, nodes in groups.items() if len(nodes) < k}
    return {"n_groups": len(groups), "risky": risky}
