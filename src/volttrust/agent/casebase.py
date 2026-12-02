"""Past pattern cards known to this node, with the neighborhood each came from.
Two cards match when they share the pattern CardStore counts: attack type, signals, shape.
"""
import json
from pathlib import Path


def _pattern(card: dict) -> tuple:
    return (card.get("attack_type"), tuple(sorted(card.get("signals") or [])), card.get("shape"))


class CaseBase:
    def __init__(self, cards=None):
        self.cards = list(cards or [])  # [{"card": {...}, "origin": node_id}]

    def add(self, card: dict, origin: str) -> None:
        self.cards.append({"card": dict(card), "origin": origin})

    def search(self, card: dict) -> list:
        key = _pattern(card)
        return [c for c in self.cards if _pattern(c["card"]) == key]

    def neighborhoods_seen(self, card: dict, exclude=None) -> int:
        return len({c["origin"] for c in self.search(card) if c["origin"] != exclude})

    def save(self, path) -> None:
        Path(path).write_text(json.dumps(self.cards, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path) -> "CaseBase":
        path = Path(path)
        return cls(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else cls()
