"""Investigation agent: detect -> lookup -> analyze -> explain -> propose
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional, TypedDict

from .casebase import CaseBase
from .explainer import RuleExplainer
from .privacy import digest, sanitize

COORDINATED_MIN = 3  # neighborhoods with the same pattern (as in CardStore)


class State(TypedDict, total=False):
    alert_id: Any
    alert: dict
    card: dict
    seen_at: int
    similar: list
    analysis: dict
    explanation: str
    explanation_source: str
    proposal: dict
    log: list


@dataclass
class Deps:
    get_alert: Callable[[Any], dict]
    make_card: Callable[[dict], dict]              # e.g. cards.card_from_alert
    casebase: CaseBase = field(default_factory=CaseBase)
    store_lookup: Optional[Callable[[dict], Any]] = None  # e.g. CardStore.lookup
    explainer: Any = field(default_factory=RuleExplainer)
    node_id: str = "local"
    audit: list = field(default_factory=list)


def _seen_count(result) -> int:
    """CardStore.lookup may return an int or a dict; accept both."""
    if result is None:
        return 0
    if isinstance(result, bool):
        return int(result)
    if isinstance(result, int):
        return result
    if isinstance(result, dict):
        for k in ("neighborhoods", "seen_at", "count", "n"):
            if k in result:
                v = result[k]
                return len(v) if isinstance(v, (list, set, tuple)) else int(v)
    if isinstance(result, (list, set, tuple)):
        return len(result)
    return 0


def _as_dict(card) -> dict:
    """card_from_alert may return a dict, a dataclass or a plain object."""
    if isinstance(card, dict):
        return dict(card)
    import dataclasses
    if dataclasses.is_dataclass(card):
        return dataclasses.asdict(card)
    return dict(vars(card))


def _call_lookup(fn, card):
    """Call CardStore.lookup with the card fields it asks for, by parameter name."""
    import inspect
    params = inspect.signature(fn).parameters
    kwargs = {k: card[k] for k in params if k in card}
    try:
        return fn(**kwargs)
    except TypeError as e:
        return {"error": str(e), "seen_at": 0}


def _log(deps: Deps, state: State, step: str, payload: dict):
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "step": step, "alert_id": str(state.get("alert_id")), "payload": payload}
    entry["hash"] = digest({k: entry[k] for k in ("step", "alert_id", "payload")})
    deps.audit.append(entry)
    state.setdefault("log", []).append({"step": step, "hash": entry["hash"]})


def make_nodes(deps: Deps):
    def detect(s: State) -> State:
        s["alert"] = deps.get_alert(s["alert_id"])
        s["card"] = _as_dict(deps.make_card(s["alert"]))
        _log(deps, s, "detect", sanitize({"score": s["alert"].get("score", 0.0), **s["card"]}))
        return s

    def lookup(s: State) -> State:
        raw = _call_lookup(deps.store_lookup, s["card"]) if deps.store_lookup else None
        seen = _seen_count(raw)
        if isinstance(raw, dict) and "error" in raw:
            _log(deps, s, "lookup_warning", {"note": "store lookup skipped: argument mismatch"})
        s["similar"] = deps.casebase.search(s["card"])
        seen = max(seen, deps.casebase.neighborhoods_seen(s["card"], exclude=deps.node_id))
        s["seen_at"] = seen
        _log(deps, s, "lookup", {"seen_at": seen, "similar_cases": len(s["similar"])})
        return s

    def analyze(s: State) -> State:
        c = s["card"]
        notes = []
        if c.get("shape") == "ramp":
            notes.append("gradual drift, typical of slow tampering or ageing equipment")
        elif c.get("shape") == "step":
            notes.append("abrupt step, typical of a bypass or a switching event")
        if "regional" in (c.get("signals") or []):
            notes.append("several meters agree, so a shared cause is more likely than one customer")
        s["analysis"] = {"coordinated_flag": s["seen_at"] >= COORDINATED_MIN, "pattern_notes": notes}
        _log(deps, s, "analyze", sanitize(s["analysis"]))
        return s

    def explain(s: State) -> State:
        ctx = sanitize({**s["card"], "seen_at": s["seen_at"],
                        "similar_cases": len(s["similar"]), **s["analysis"]})
        text, src = deps.explainer.explain(ctx)
        s["explanation"], s["explanation_source"] = text, src
        _log(deps, s, "explain", {"source": src})
        return s

    def propose(s: State) -> State:
        if s["analysis"]["coordinated_flag"]:
            action = "Escalate to a STEG supervisor: possible coordinated attack."
        elif s["seen_at"] > 0:
            action = "Review locally, then consider confirming and sharing the card."
        else:
            action = "Review locally; no network evidence either way."
        s["proposal"] = {"action": action, "requires_operator_confirmation": True, "acted": False}
        _log(deps, s, "propose", s["proposal"])
        return s

    return [("detect", detect), ("lookup", lookup), ("analyze", analyze),
            ("explain", explain), ("propose", propose)]


def build_agent(deps: Deps):
    nodes = make_nodes(deps)
    try:
        from langgraph.graph import END, StateGraph
        g = StateGraph(State)
        for name, fn in nodes:
            g.add_node(name, fn)
        g.set_entry_point(nodes[0][0])
        for (a, _), (b, _) in zip(nodes, nodes[1:]):
            g.add_edge(a, b)
        g.add_edge(nodes[-1][0], END)
        app = g.compile()
        return lambda alert_id: app.invoke({"alert_id": alert_id})
    except ImportError:
        def run(alert_id):
            s: State = {"alert_id": alert_id}
            for _, fn in nodes:
                s = fn(s)
            return s
        return run
