"""FastAPI backend. Run:  uvicorn volttrust.agent.api:app --port 8000
Env: VOLTTRUST_RESULTS (default results), VOLTTRUST_NODE, VOLTTRUST_KEY
"""
import os
from pathlib import Path

import pandas as pd
from fastapi import Body, FastAPI, HTTPException

from .casebase import CaseBase
from .graph import Deps, build_agent
from .explainer import RuleExplainer
from .privacy import PrivacyError, sanitize


def _real_cards():
    try:
        from volttrust.network import cards  # written in B5
        return cards
    except ImportError:
        return None


def build_deps(results_dir="results", node_id="local", explainer=None, alerts_df=None) -> tuple:
    cards = _real_cards()
    df = alerts_df if alerts_df is not None else pd.read_csv(Path(results_dir) / "alerts.csv")
    store = None
    if cards and hasattr(cards, "CardStore"):
        import inspect
        params = inspect.signature(cards.CardStore).parameters
        secret = os.environ.get("VOLTTRUST_KEY", "dev-key-change-me")
        nodes = os.environ.get("VOLTTRUST_NODES", "seed42,seed2026,seed7,seed11").split(",")
        kw = {}
        if "keyring" in params:
            kw["keyring"] = {n: secret.encode() for n in set(nodes) | {node_id}}
        if "own_node" in params:
            kw["own_node"] = node_id
        store = cards.CardStore(**kw)
    make_card = cards.card_from_alert if cards else None
    if make_card is None:
        raise RuntimeError("volttrust.network.cards not found; install the B5 files first")
    return Deps(get_alert=lambda i: df.iloc[int(i)].to_dict(), make_card=make_card,
                casebase=CaseBase.load(Path(results_dir) / "casebase.json"),
                store_lookup=store.lookup if store else None, explainer=explainer or RuleExplainer(),
                node_id=node_id), df, store, cards


def create_app(deps=None, df=None, store=None, cards=None, key=None, node_id="local",
               casebase_path=None) -> FastAPI:
    app = FastAPI(title="VoltTrust Investigation Agent")
    key = key or os.environ.get("VOLTTRUST_KEY", "dev-key-change-me")
    agent = build_agent(deps)

    @app.get("/")
    def root():
        return {"service": "VoltTrust agent", "docs": "/docs"}

    @app.get("/alerts")
    def alerts(limit: int = 50):
        return [{"alert_id": i, "score": float(r.get("score", 0.0))}
                for i, r in df.head(limit).iterrows()]

    @app.post("/investigate/{alert_id}")
    def investigate(alert_id: int):
        if alert_id < 0 or alert_id >= len(df):
            raise HTTPException(404, "unknown alert")
        s = agent(alert_id)
        return {"card": s["card"], "seen_at": s["seen_at"], "similar_cases": len(s["similar"]),
                "analysis": s["analysis"], "explanation": s["explanation"],
                "explanation_source": s["explanation_source"], "proposal": s["proposal"],
                "log_hashes": [e["hash"] for e in deps.audit if e["alert_id"] == str(alert_id)]}

    @app.post("/cards/export")
    def export(alert_id: int = Body(...), operator_confirmed: bool = Body(False)):
        if not operator_confirmed:
            raise HTTPException(403, "operator confirmation required (D3)")
        event = df.iloc[alert_id].to_dict()
        try:
            card = cards.export_card(event, node_id, key, operator_confirmed=True)
        except (TypeError, ValueError):  # some versions want the key as bytes
            card = cards.export_card(event, node_id, key.encode(), operator_confirmed=True)
        if not isinstance(card, dict):
            import dataclasses
            card = dataclasses.asdict(card) if dataclasses.is_dataclass(card) else dict(vars(card))
        return {"card": card}

    @app.post("/cards/import")
    def import_card(card: dict = Body(...), origin: str = Body("unknown")):
        try:
            if store is not None:
                store.import_card(card)
            body = card.get("card", card)
            deps.casebase.add(sanitize({k: v for k, v in body.items()
                                        if k not in ("sig", "nonce", "node_id")}), origin)
            if casebase_path:
                deps.casebase.save(casebase_path)
        except PrivacyError as e:
            raise HTTPException(422, f"rejected by privacy guard: {e}")
        except Exception as e:  # bad signature, replay, unknown field from CardStore
            raise HTTPException(400, str(e))
        return {"imported": True, "cases": len(deps.casebase.cards)}

    return app


def _default_app():
    r = os.environ.get("VOLTTRUST_RESULTS", "results")
    node = os.environ.get("VOLTTRUST_NODE", "local")
    deps, df, store, cards = build_deps(r, node, RuleExplainer())
    return create_app(deps, df, store, cards, node_id=node, casebase_path=Path(r) / "casebase.json")


def __getattr__(name):  # lazy: `uvicorn volttrust.agent.api:app` builds it on first access
    if name == "app":
        return _default_app()
    raise AttributeError(name)
