"""Rule-based explainer: no LLM, no model, no network, fully deterministic."""
from .privacy import sanitize

SIZE = {"small": "a small", "medium": "a moderate", "large": "a large"}
DUR = {"small": "a short time", "medium": "several days", "large": "a long period"}
METERS = {"small": "only a few meters", "medium": "a group of meters", "large": "many meters"}
ATTACK = {
    "bypass": "a possible bypass (energy consumed without being measured)",
    "tamper": "possible meter tampering",
    "equipment": "a possible equipment problem (not necessarily fraud)",
    "coordinated": "a possible coordinated attack",
}
SIGNAL = {
    "voltage": "the voltage pattern deviates from normal",
    "current": "the current pattern deviates from normal",
    "regional": "neighboring meters show the same deviation",
    "id_mismatch": "the identity or registration data do not match",
    "variance": "the readings vary more than usual",
}


def _pick(d, k, default=""):
    return d.get(k, default) if k else default


def explain_rules(ctx: dict) -> str:
    c = sanitize(ctx)
    out = []
    out.append("The detector flagged " + _pick(ATTACK, c.get("attack_type"), "an anomaly") + ".")

    sigs = [SIGNAL[s] for s in (c.get("signals") or []) if s in SIGNAL]
    if sigs:
        out.append("Why: " + "; ".join(sigs) + ".")

    shape = c.get("shape")
    if shape == "ramp":
        out.append("The change builds up gradually, which fits slow tampering or ageing equipment.")
    elif shape == "step":
        out.append("The change is abrupt, which fits a bypass or a switching event.")
    elif shape == "spike":
        out.append("The change is a short spike, which is more often a one-off event than fraud.")

    parts = []
    if c.get("size_bucket"): parts.append(_pick(SIZE, c["size_bucket"]) + " deviation")
    if c.get("duration_bucket"): parts.append("lasting " + _pick(DUR, c["duration_bucket"]))
    if c.get("meters_bucket"): parts.append("affecting " + _pick(METERS, c["meters_bucket"]))
    if parts:
        out.append("It is " + ", ".join(parts) + ".")

    n = int(c.get("seen_at") or 0)
    if c.get("coordinated_flag"):
        out.append(f"The same pattern was reported by {n} other neighborhoods, which meets the "
                   "coordinated-attack rule (3 or more). This should go to a supervisor.")
    elif n > 0:
        out.append(f"The same pattern was reported by {n} other neighborhood(s). "
                   "That is not enough to call it coordinated, but it supports the alert.")
    else:
        out.append("No other neighborhood has reported this pattern, so there is no network evidence either way.")

    if c.get("attack_type") == "equipment" or (c.get("shape") == "ramp" and "regional" in (c.get("signals") or [])):
        out.append("Check the equipment or transformer before assuming fraud.")
    out.append("A person at STEG must review and confirm before any action.")
    return " ".join(out)


class RuleExplainer:
    def explain(self, ctx: dict) -> tuple[str, str]:
        return explain_rules(ctx), "rules"