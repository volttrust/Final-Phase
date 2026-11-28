"""Privacy guard: the explainer and the logs only ever see this whitelist (decision D5)."""
import hashlib, json, re

ALLOWED_KEYS = {
    "alert_id", "attack_type", "signals", "shape", "size_bucket", "duration_bucket",
    "meters_bucket", "seen_at", "score", "rule", "rules_agreeing", "similar_cases",
    "coordinated_flag", "pattern_notes",
}
# things that must never reach the explainer or the log: ISO dates, clock times, long digit runs
# (meter numbers), coordinates, meter-id style tokens.
FORBIDDEN = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d{1,2}:\d{2}\b"),
    re.compile(r"\b\d{6,}\b"),
    re.compile(r"\b\d{1,3}\.\d{4,}\b"),
    re.compile(r"\b(meter|mtr|compteur)[-_ ]?#?\d+", re.I),
]


class PrivacyError(ValueError):
    pass


def has_forbidden(text: str) -> bool:
    return any(p.search(text) for p in FORBIDDEN)


def _check(value):
    if isinstance(value, str):
        if has_forbidden(value):
            raise PrivacyError(f"forbidden content in value: {value[:40]!r}")
    elif isinstance(value, (list, tuple)):
        for v in value:
            _check(v)
    elif isinstance(value, dict):
        for v in value.values():
            _check(v)
    elif not isinstance(value, (int, float, bool, type(None))):
        raise PrivacyError(f"unsupported type {type(value).__name__}")


def sanitize(ctx: dict) -> dict:
    """Keep whitelisted keys only; raise if any value looks like a raw identifier."""
    clean = {k: v for k, v in ctx.items() if k in ALLOWED_KEYS}
    _check(clean)
    return clean


def digest(payload) -> str:
    """Only this hash of a decision-log entry may leave the node."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
