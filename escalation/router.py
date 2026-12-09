"""Escalation router: decides the action tier for a flagged event and logs it.

Rules first (hard triggers), then calibrated-confidence bands.
Decisions go to an append-only, hash-chained SQLite log. Every row records the policy,
detector and confidence-table versions, the data window the verdict was made on, and a
reference (path + SHA-256) to a snapshot of the raw readings in that window.
Snapshots live outside the chained table, so deleting one after the 1-year retention
never breaks the chain. Households appear by meter number only.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import sqlite3
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import yaml

TIERS = {
    "T0": "log only",
    "T1": "auto-act, logged",
    "T2": "auto-act + notify, undoable",
    "T3": "human approval required",
    "T4": "emergency alert (protection acts)",
}
# B1: an incident takes the strictest tier of its alerts
STRICTNESS = {"T0": 0, "T1": 1, "T2": 2, "T3": 3, "T4": 4}


# meter numbers and network assets only (M037, F2, F2-A, TX); never names or addresses
ASSET_ID = re.compile(r"^(M\d+|F\d+(-[ABC])?|TX\d*)$")


class SnapshotStore:
    """Raw readings behind each decision, one gzip file per event, kept outside the log.
    The log keeps only the reference and the SHA-256 of the stored bytes, so a snapshot can
    be checked against the log, and deleting it (retention) leaves the chain intact."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, event_id: str, data: bytes) -> dict:
        blob = gzip.compress(data, mtime=0)
        path = self.root / f"{event_id}.csv.gz"
        path.write_bytes(blob)
        return {"id": event_id, "path": str(path), "sha256": hashlib.sha256(blob).hexdigest(),
                "bytes": len(blob), "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    def load(self, ref: dict) -> bytes:
        """Raw bytes, refused if they no longer match the hash recorded in the log."""
        blob = Path(ref["path"]).read_bytes()
        if hashlib.sha256(blob).hexdigest() != ref["sha256"]:
            raise ValueError(f"snapshot {ref['id']} does not match its logged SHA-256")
        return gzip.decompress(blob)


@dataclass
class Event:
    event_id: str
    category: str            # Goal 1 verdict: "grid_event" | "equipment_fault" | "data_quality"
    subtype: str             # e.g. bias, drift, stuck, falsified, theft, sag, outage
    confidence: float        # Goal 2 final confidence P(anomaly) x P(class), calibrated
    uncertain: bool = False  # Goal 2 conformal set holds more than one class
    novelty: float = 0.0     # 0..1
    proposed_action: str = "flag_reading"
    customers_affected: int = 1
    kw_affected: float = 0.0
    detectors_agree: bool = True
    correlated_meters: int = 1
    reasons: list[str] = field(default_factory=list)   # plain-language SHAP reasons
    rule: str = ""           # deciding detector rule (B2 learns its confidence from operators)
    n_rules: int = 1         # rules that fired together; 2 or more = the rule's "agree" cell

    @property
    def kind(self) -> str:
        """What B2 learns on: the deciding rule and its cell, e.g. "group_voltage_rise|single"."""
        return f"{self.rule}|{'agree' if self.n_rules >= 2 else 'single'}" if self.rule else ""

    @classmethod
    def from_verdict(cls, rec: dict, meters_on_feeder: int = 50, **kw) -> "Event":
        """Build from the Goal 1/Goal 2 verdict JSON record.

        Every field a hard trigger reads is filled here, from the record's top level or its
        "evidence". When an input is missing (None / NaN / absent), the field keeps its
        default; the defaults are the values that do not, on their own, send an alert to a
        person, so a missing input never blocks automation by accident but never fakes
        a reason either."""
        ev = rec.get("evidence") or {}

        def get(key, default=None):
            for src in (rec, ev):
                v = src.get(key)
                if v is not None and v == v:          # skip None and NaN (pandas rows)
                    return v
            return default

        correlated = max(len(rec.get("assets") or []),
                         round(float(get("neighbors_affected", 0)) * meters_on_feeder))
        # conformal prediction set (A4): more than one plausible verdict -> uncertain.
        # As read back from a CSV: "True"/"False" and "grid_event;data_quality" (or "['a', 'b']").
        pset = get("prediction_set")
        if isinstance(pset, str):
            pset = [p for p in re.split(r"[;,\s\[\]'\"]+", pset) if p]
        unc = get("uncertain", False)
        unc = unc if isinstance(unc, bool) else str(unc).strip().lower() in ("true", "1", "yes")
        uncertain = bool(unc) or (isinstance(pset, (list, tuple)) and len(set(pset)) > 1)
        # TODO(Detection, day 6): "novelty" = autoencoder novelty score in [0,1]. Until it
        # exists, 0.0. iforest_score is NOT used: it is another scale and would silently
        # re-route alerts.
        novelty = float(get("novelty", 0.0))
        # TODO(Detection, day 6): "detectors_agree" = rule detector and model agree on the
        # verdict. Until it exists, True (no disagreement reported).
        agree = get("detectors_agree", True)
        agree = agree if isinstance(agree, bool) else str(agree).strip().lower() not in ("false", "0", "no")
        # each affected home meter is one customer
        customers = int(get("customers_affected", max(correlated, 1)))
        # energy-gap alerts carry the unexplained power; other alerts: 0 until Detection adds it
        kw_affected = abs(float(get("kw_affected", get("gap_kw", 0.0))))
        # TODO(Detection): the action the detector proposes. Default: only flag the reading.
        action = str(get("proposed_action", "flag_reading"))
        fired = get("rules_fired") or []
        if isinstance(fired, str):
            fired = [f for f in re.split(r"[;,\s\[\]'\"]+", fired) if f]
        fields = dict(
            event_id=rec["event_id"], category=rec["verdict"], subtype=rec.get("subtype", ""),
            confidence=rec["confidence"], uncertain=uncertain, novelty=novelty,
            proposed_action=action, customers_affected=customers, kw_affected=kw_affected,
            detectors_agree=agree, correlated_meters=correlated,
            rule=str(get("rule", "")), n_rules=max(len(set(fired)), 1),
        )
        return cls(**{**fields, **kw})


@dataclass
class Decision:
    event_id: str
    tier: str
    rule: str
    policy_version: str
    latency_ms: float


class Router:
    def __init__(self, policy_path: str | Path, db_path: str | Path = ":memory:",
                 versions: dict | None = None, clock=time.time, confidence_table: dict | None = None):
        """versions: {"calibration_version", "detector_version"} recorded on every row
        (see volttrust.provenance). clock: returns the current time in seconds (tests move it).
        confidence_table: fitted_models.json "confidence_by_rule" (May to Jul counts per rule); with
        it, operator approvals and overrides move each rule's confidence (B2)."""
        self.clock = clock
        self.cal = confidence_table
        self.policy = yaml.safe_load(Path(policy_path).read_text())
        v = versions or {}
        self.versions = {"calibration_version": v.get("calibration_version"),
                         "detector_version": v.get("detector_version")}
        self.db = sqlite3.connect(str(db_path))
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS decision_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL, event_id TEXT, actor TEXT, tier TEXT, rule TEXT,
                policy_version TEXT, payload TEXT, prev_hash TEXT, hash TEXT)"""
        )
        # the circuit breaker counts recent automatic actions from here (not chained data)
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_log_actor_ts ON decision_log (actor, ts)")

    # ---- routing -------------------------------------------------------
    def _hard_trigger(self, e: Event) -> tuple[str, str] | None:
        h = self.policy["hard_triggers"]
        if e.subtype in h["safety_classes"]:
            return "T4", "safety event"
        if self.policy.get("safe_mode"):
            return "T3", "safe mode on"
        if e.proposed_action in h["physical_actions"]:
            return "T3", "physical grid action"
        if e.subtype in h["accusatory_classes"]:
            return "T3", "verdict implies wrongdoing"
        if e.subtype in h.get("always_human_subtypes", []):
            return "T3", "always reviewed by a person"
        if e.uncertain:
            return "T3", "conformal set uncertain"
        if e.kind and self.overridden_twice(e.kind):
            return "T3", "operators overrode this kind of alert twice"
        if e.novelty >= h["novelty_threshold"]:
            return "T3", "novel pattern"
        if not e.detectors_agree:
            return "T3", "detectors disagree"
        if e.correlated_meters >= h["correlated_meters"]:
            return "T3", "correlated anomalies"
        if e.customers_affected > h["max_auto_customers"] or e.kw_affected > h["max_auto_kw"]:
            return "T3", "impact above auto limit"
        if self._breaker_tripped():
            return "T3", "automation circuit breaker"
        return None

    def _confidence_tier(self, e: Event) -> tuple[str, str]:
        bands = self.policy["confidence_bands"][e.category]
        for tier in ("T1", "T2", "T3"):
            if tier in bands and e.confidence >= bands[tier]:
                return tier, f"confidence {e.confidence:.2f} >= {bands[tier]}"
        return "T0", f"confidence {e.confidence:.2f} below review band"

    def auto_actions_in_window(self) -> int:
        """Automatic actions (AI rows at T1/T2) logged in the breaker window. Read from the
        decision log, so the count survives a dashboard rerun or a restart."""
        cb = self.policy["circuit_breaker"]
        since = self.clock() - cb["window_minutes"] * 60
        return self.db.execute("SELECT COUNT(*) FROM decision_log WHERE actor='ai'"
                               " AND tier IN ('T1','T2') AND ts >= ?", (since,)).fetchone()[0]

    def _breaker_tripped(self) -> bool:
        return self.auto_actions_in_window() >= self.policy["circuit_breaker"]["max_auto_actions"]

    # ---- B2: confidence learns from operators -------------------------------
    def operator_feedback(self, exclude: str | None = None) -> dict:
        """{kind: [True (approved) / False (overridden), ...]} in decision order, read from the log
        so it survives a dashboard refresh or a restart. One decision counts once per kind it
        covers (an incident of 24 alerts of one kind is one observation, not 24), and only the
        latest approve/override on each alert or incident counts. exclude: leave one event out."""
        rows = self.db.execute(
            "SELECT d.rule, d.payload FROM decision_log d WHERE d.actor LIKE 'operator:%'"
            " AND d.rule IN ('approve','override') AND d.id = (SELECT MAX(id) FROM decision_log"
            " WHERE event_id = d.event_id AND actor LIKE 'operator:%' AND rule IN ('approve','override'))"
            " AND d.event_id IS NOT ? ORDER BY d.id", (exclude,)).fetchall()
        out = {}
        for choice, payload in rows:
            for kind in dict.fromkeys(json.loads(payload).get("alert_kinds", {}).values()):
                if kind:
                    out.setdefault(kind, []).append(choice == "approve")
        return out

    def _base(self, kind: str) -> dict | None:
        if not self.cal or not kind:
            return None
        rule, cell = kind.split("|")
        row = self.cal["table"].get(rule)
        return row[cell] if row else None

    def learned_confidence(self, kind: str, feedback: list | None = None) -> dict | None:
        """The rule's confidence with operator decisions added to its May to Jul counts, same
        formula as the fitted table: (correct + right_op + k*prior) / (n + decisions + k), capped.
        One decision moves it by at most 1/(n + decisions + k + 1). None without a table row."""
        b = self._base(kind)
        if b is None:
            return None
        fb = self.operator_feedback().get(kind, []) if feedback is None else feedback
        k, cap = self.cal.get("k", 10), self.cal.get("cap", 0.97)
        right, wrong = sum(fb), len(fb) - sum(fb)
        conf = min(cap, (b["correct"] + right + k * b["prior"]) / (b["n"] + len(fb) + k))
        return {"kind": kind, "confidence": round(conf, 3), "table": b["confidence"], "approved": right,
                "overridden": wrong, "validation": f"{b['correct']}/{b['n']}", "prior": round(b["prior"], 3), "k": k}

    def overridden_twice(self, kind: str) -> bool:
        """The last two operator decisions on this kind were both overrides."""
        fb = self.operator_feedback().get(kind, [])
        return len(fb) >= 2 and not fb[-1] and not fb[-2]

    def _with_learning(self, e: Event) -> Event:
        """The event with its rule's confidence as learned from operators (unchanged when no
        operator has decided on that kind yet)."""
        lc = self.learned_confidence(e.kind) if e.kind else None
        if lc and lc["approved"] + lc["overridden"]:
            return replace(e, confidence=lc["confidence"])
        return e

    def decide(self, e: Event) -> tuple[str, str, str]:
        """(tier, rule, action) for one event, without writing to the log."""
        e = self._with_learning(e)
        hard = self._hard_trigger(e)
        action = e.proposed_action
        if hard:
            tier, rule = hard
        elif e.subtype in self.policy.get("auto_notify_subtypes", []):
            tier, rule = "T2", "dust: owner notified automatically"
            action = self.policy.get("auto_notify_action", action)
        else:
            tier, rule = self._confidence_tier(e)
        if tier == "T1" and e.subtype in self.policy.get("never_silent_subtypes", []):
            tier, rule = "T2", rule + "; never silent"
        return tier, rule, action

    def route(self, e: Event, data_window: dict | None = None,
              snapshot_ref: dict | None = None) -> Decision:
        """data_window: {"assets", "start", "end", ...}; snapshot_ref: from SnapshotStore.save."""
        t0 = time.perf_counter()
        tier, rule, action = self.decide(e)
        # T1/T2 rows in the log are what the circuit breaker counts
        d = Decision(e.event_id, tier, rule, self.policy["version"],
                     (time.perf_counter() - t0) * 1000)
        self.log(e.event_id, "ai", tier, rule, {"event": asdict(e), "action": action, "latency_ms": d.latency_ms,
                                                "alert_kinds": {e.event_id: e.kind},
                                                "alert_confidence": {e.event_id: self._with_learning(e).confidence}},
                 data_window=data_window, snapshot_ref=snapshot_ref)
        return d

    def route_incident(self, incident_id: str, events: list[Event], assets: list[str] | None = None,
                       data_window: dict | None = None, snapshot_ref: dict | None = None) -> Decision:
        """B1: route an incident (alerts from one cause on one feeder, see incidents.py) once.

        Strictest rule wins: each alert is decided as if alone, plus one incident-level check
        (the incident's distinct meters against the "correlated anomalies" trigger). The incident
        takes the strictest tier, T4 > T3 > T2 > T1 > T0, so if any alert must go to a person
        (hard trigger, uncertain, low band) the whole incident does; an uncertain alert never
        sits in an automatic incident. One log row, listing every alert, goes on the hash chain."""
        if not events:
            raise ValueError("an incident needs at least one alert")
        t0 = time.perf_counter()
        per = [(e, *self.decide(e)) for e in events]
        # assets: the asset of each alert (M017, F1-A, ...); home meters count toward the trigger
        meters = {a for a in (assets or []) if str(a).startswith("M")}
        lead_e, tier, rule, action = max(per, key=lambda x: STRICTNESS[x[1]])
        if STRICTNESS[tier] < STRICTNESS["T3"] and len(meters) >= self.policy["hard_triggers"]["correlated_meters"]:
            tier, rule, action = "T3", "correlated anomalies", lead_e.proposed_action
        d = Decision(incident_id, tier, rule, self.policy["version"], (time.perf_counter() - t0) * 1000)
        self.log(incident_id, "ai", tier, rule, {
            "incident": True, "alerts": [e.event_id for e in events], "decided_by": lead_e.event_id,
            "alert_tiers": {e.event_id: t for e, t, _, _ in per},
            "uncertain_alerts": [e.event_id for e in events if e.uncertain],
            "alert_kinds": {e.event_id: e.kind for e in events},
            "alert_confidence": {e.event_id: self._with_learning(e).confidence for e in events},
            "event": asdict(lead_e), "action": action, "latency_ms": d.latency_ms},
            data_window=data_window, snapshot_ref=snapshot_ref)
        return d

    def last_decision(self, event_id: str, actor: str | None = None) -> dict | None:
        q = "SELECT ts,actor,tier,rule,payload FROM decision_log WHERE event_id=?"
        args = [event_id]
        if actor:
            q, args = q + " AND actor=?", args + [actor]
        row = self.db.execute(q + " ORDER BY id DESC LIMIT 1", args).fetchone()
        if not row:
            return None
        return dict(zip(("ts", "actor", "tier", "rule"), row[:4]), payload=json.loads(row[4]))

    def history(self, event_id: str) -> list[dict]:
        rows = self.db.execute("SELECT ts,actor,tier,rule,payload FROM decision_log"
                               " WHERE event_id=? ORDER BY id", (event_id,)).fetchall()
        return [dict(zip(("ts", "actor", "tier", "rule"), r[:4]), payload=json.loads(r[4])) for r in rows]

    # ---- operator actions ---------------------------------------------
    def operator_decision(self, event_id: str, operator: str, choice: str, reason: str = "") -> str:
        """choice: approve | override | undo | escalate | more_data.
        Returns the rule written to the log: the choice, or "undo_refused" when the undo
        comes after undo_window_minutes (or there is no AI action to undo)."""
        if choice in ("override", "undo") and not reason:
            raise ValueError("override/undo requires a reason")
        # the operator decided on the same readings the AI routed on
        ai = self.last_decision(event_id, "ai")
        p = ai["payload"] if ai else {}
        payload = {"reason": reason}
        if p.get("incident"):   # B1: one decision covers every alert of the incident
            payload.update(incident=True, alerts=p["alerts"])
        kinds = p.get("alert_kinds") or {}
        if choice in ("approve", "override") and kinds:
            # B2: one right/wrong observation per kind; old -> new confidence logged with the reason
            payload["alert_kinds"] = kinds
            before = self.operator_feedback(exclude=event_id)   # a changed mind replaces the earlier count
            learning = []
            for kind in dict.fromkeys(v for v in kinds.values() if v):
                fb = list(before.get(kind, []))
                old = self.learned_confidence(kind, fb)
                new = self.learned_confidence(kind, fb + [choice == "approve"])
                if old is None:
                    continue
                rule, cell = kind.split("|")
                learning.append({
                    "kind": kind, "old": old["confidence"], "new": new["confidence"],
                    "approved": new["approved"], "overridden": new["overridden"],
                    "why": (f"operator {'approved' if choice == 'approve' else 'overrode'} a {rule} ({cell}) alert: "
                            f"{old['confidence']:.3f} -> {new['confidence']:.3f}, from {new['approved']} approved and "
                            f"{new['overridden']} overridden by operators plus {new['validation']} right in May to Jul, "
                            f"pulled toward {new['prior']:.2f} with weight {new['k']}"),
                    "next_goes_to_person": len(fb) >= 1 and not fb[-1] and choice == "override"})
            payload["learning"] = learning
        if choice == "undo":
            window = self.policy["undo_window_minutes"]
            if not ai:
                choice, payload["refused"] = "undo_refused", "no automatic action to undo"
            else:
                waited = (self.clock() - ai["ts"]) / 60
                if waited > window:
                    choice = "undo_refused"
                    payload.update(refused=f"undo window of {window} min has passed",
                                   minutes_since_action=round(waited, 1), undo_window_minutes=window)
        self.log(event_id, f"operator:{operator}", "-", choice, payload,
                 data_window=p.get("data_window"), snapshot_ref=p.get("snapshot_ref"))
        return choice

    def expire_timeouts(self) -> list[str]:
        """T3 alerts nobody answered within timeouts_minutes[category] fall back to the safe
        default (policy timeout_safe_action: the AI takes no action). One "system" row per
        expired alert; an operator can still decide later. Returns the expired event ids."""
        timeouts = self.policy["timeouts_minutes"]
        safe = self.policy.get("timeout_safe_action", "no_action")
        now = self.clock()
        rows = self.db.execute(   # alerts whose latest row is still the AI's T3: nobody answered
            "SELECT d.event_id, d.ts, d.payload FROM decision_log d WHERE d.actor='ai' AND d.tier='T3'"
            " AND d.id = (SELECT MAX(id) FROM decision_log WHERE event_id = d.event_id)").fetchall()
        expired = []
        for event_id, ts, payload in rows:
            p = json.loads(payload)
            limit = timeouts.get(p.get("event", {}).get("category"), min(timeouts.values()))
            waited = (now - ts) / 60
            if waited > limit:
                self.log(event_id, "system", "T3", "timeout: safe default",
                         {"action": safe, "timeout_minutes": limit, "minutes_waited": round(waited, 1)},
                         data_window=p.get("data_window"), snapshot_ref=p.get("snapshot_ref"))
                expired.append(event_id)
        return expired

    # ---- tamper-evident log -------------------------------------------
    def log(self, event_id, actor, tier, rule, payload, data_window=None, snapshot_ref=None) -> None:
        w = data_window or {}
        for a in [*w.get("assets", []), *([w["alert_asset"]] if w.get("alert_asset") else [])]:
            if not ASSET_ID.match(str(a)):
                raise ValueError(f"log keeps meter numbers only, got asset id {a!r}")
        payload = {**payload, **self.versions, "data_window": data_window,
                   "snapshot_ref": snapshot_ref}
        # another process (the dashboard and the twin's back end share one log) must not append
        # between our read of the last hash and our insert: hold the write lock across both
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute("SELECT hash FROM decision_log ORDER BY id DESC LIMIT 1").fetchone()
            prev = row[0] if row else "GENESIS"
            ts = self.clock()
            body = json.dumps([ts, event_id, actor, tier, rule, self.policy["version"], payload, prev],
                              sort_keys=True, default=str)
            h = hashlib.sha256(body.encode()).hexdigest()
            self.db.execute(
                "INSERT INTO decision_log (ts,event_id,actor,tier,rule,policy_version,payload,prev_hash,hash)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (ts, event_id, actor, tier, rule, self.policy["version"],
                 json.dumps(payload, sort_keys=True, default=str), prev, h),
            )
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()

    def verify_log(self) -> bool:
        prev = "GENESIS"
        for ts, eid, actor, tier, rule, ver, payload, p, h in self.db.execute(
            "SELECT ts,event_id,actor,tier,rule,policy_version,payload,prev_hash,hash"
            " FROM decision_log ORDER BY id"
        ):
            body = json.dumps([ts, eid, actor, tier, rule, ver, json.loads(payload), p],
                              sort_keys=True, default=str)
            if p != prev or hashlib.sha256(body.encode()).hexdigest() != h:
                return False
            prev = h
        return True


if __name__ == "__main__":
    r = Router(Path(__file__).with_name("policy.yaml"))
    demo = [
        Event("e1", "data_quality", "sensor_drift", 0.95, reasons=["voltage 4% above neighbours for 6 h"]),
        Event("e2", "equipment_fault", "transformer_overheat", 0.78),
        Event("e3", "data_quality", "theft", 0.97),
        Event("e4", "grid_event", "surge", 0.93),
        Event("e5", "grid_event", "outage", 0.88, proposed_action="isolate_section", customers_affected=40),
        Event("e6", "data_quality", "unknown", 0.60, novelty=0.91),
        Event("e7", "grid_event", "overvoltage_trip", 0.99),
        Event("e8", "data_quality", "bias", 0.62, uncertain=True),
        Event("e9", "data_quality", "noise", 0.20),
    ]
    for e in demo:
        d = r.route(e)
        print(f"{e.event_id} {e.category:12} {e.subtype:16} conf={e.confidence:.2f} -> "
              f"{d.tier} ({TIERS[d.tier]}): {d.rule}  [{d.latency_ms:.3f} ms]")
    r.operator_decision("e5", "op1", "approve")
    r.operator_decision("e3", "op1", "override", "meter replaced yesterday, not tampering")
    print("log intact:", r.verify_log())
