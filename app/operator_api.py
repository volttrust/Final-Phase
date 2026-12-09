"""The operator desk behind the twin's Operator view.

The alert queue, explanations, routing and hash-chained decision log of app/dashboard.py, as
JSON-ready dicts. scripts/arena_server.py serves them under /ops/; `respond` maps one request to a
desk call. The Streamlit dashboard imports route_once and tier_reason from here, so both screens
route and word decisions with the same code while both exist.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "escalation", ROOT / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from volttrust import provenance  # noqa: E402
import incidents  # noqa: E402
from explain import (Data, band, evidence, explain, headline_only, load_templates,  # noqa: E402
                     owner_message, read_alerts, signal_frame, with_conformal)
from router import Event, Router, SnapshotStore  # noqa: E402

POLICY = ROOT / "escalation" / "policy.yaml"
READ_COLS = ["timestamp", "meter_id", "feeder", "phase", "voltage_v", "voltage_min_v", "voltage_max_v",
             "current_a", "active_power_kw", "reactive_power_kvar", "power_factor",
             "energy_import_kwh", "energy_export_kwh", "pv_power_kw"]


def route_once(r: Router, inc: pd.Series, members: pd.DataFrame, d: Data, reason: str, snapshots: Path) -> dict:
    """B1: the AI decision for this incident, routed and logged once (one row listing all its
    alerts) the first time it is opened, with the data window of all its alerts and a snapshot
    of the raw readings."""
    last = r.last_decision(inc.incident_id, "ai")
    if last and (last["payload"].get("incident") or inc.n_alerts == 1):
        return last
    win = incidents.merge_windows([provenance.data_window(a, d.meters) for _, a in members.iterrows()])
    snap = provenance.snapshot_bytes(provenance.snapshot_frame(win, d.readings, d.head))
    ref = SnapshotStore(snapshots).save(inc.incident_id, snap)
    n_feeder = int((d.meters.feeder == inc.feeder).sum())
    # hard-trigger inputs are passed on when the alert rows have them (incidents.alert_record);
    # Event.from_verdict keeps a safe default for any that are missing
    events = [Event.from_verdict(incidents.alert_record(a), meters_on_feeder=n_feeder, reasons=[reason])
              for _, a in members.iterrows()]
    r.route_incident(inc.incident_id, events, assets=list(inc.assets), data_window=win, snapshot_ref=ref)
    return r.last_decision(inc.incident_id, "ai")


def tier_reason(rule: str, T: dict, lang: str) -> str:
    rr = T["router_reasons"]
    if rule.endswith("; never silent"):
        return tier_reason(rule.removesuffix("; never silent"), T, lang) + (" ; " if lang == "fr" else "; ") + rr["never silent"][lang]
    if rule in rr:
        return rr[rule][lang]
    m = re.match(r"confidence ([\d.]+) >= ([\d.]+)", rule)
    if m:
        c, b = m.groups()
        s = rr["confidence_at_least"][lang].format(c=c, b=b)
        return s.replace(".", ",") if lang == "fr" else s
    m = re.match(r"confidence ([\d.]+) below", rule)
    if m:
        s = rr["confidence_below"][lang].format(c=m.group(1))
        return s.replace(".", ",") if lang == "fr" else s
    return rule


CHOICES = ("approve", "override", "escalate", "undo")
OPERATOR = re.compile(r"^[\w.-]{1,40}$")
METER = re.compile(r"^M\d+$")


class UnknownIncident(LookupError):
    """No incident with this id in this neighborhood."""


class Refused(ValueError):
    """A decision the desk will not log, with the reason the operator reads."""


def _iso(t) -> str | None:
    return None if t is None or pd.isna(t) else pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M")


def _num(x) -> float | None:
    return None if x is None or pd.isna(x) else round(float(x), 4)


def _span(idx: pd.DatetimeIndex, t0, t1) -> list[str | None]:
    """The alert's shaded span, snapped to times the chart has (long alerts are shown hourly)."""
    i = min(int(idx.searchsorted(t0)), len(idx) - 1)
    j = max(int(idx.searchsorted(t1, side="right")) - 1, i)
    return [_iso(idx[i]), _iso(idx[j])]


class OperatorDesk:
    """One neighborhood's alerts, readings and decision log, loaded once.

    Every log access holds `_lock`: the hash chain reads the last row and appends the next, and two
    server threads must not interleave those two steps."""

    def __init__(self, data_dir: Path, results_dir: Path, state_dir: Path, lang: str = "en"):
        data_dir, results_dir = Path(data_dir), Path(results_dir)
        self.state_dir = Path(state_dir)
        self.lang = lang
        self.T = load_templates()
        al = with_conformal(read_alerts(results_dir / "alerts.csv"), results_dir / "conformal_sets.csv")
        al["incident_id"] = incidents.group(al)          # B1: one cause on one feeder = one incident
        self.alerts = al
        self.by_alert = al.set_index("alert_id")
        self.incidents = incidents.table(al).set_index("incident_id")
        self.data = Data(pd.read_parquet(data_dir / "meters.parquet", columns=READ_COLS),
                         pd.read_parquet(data_dir / "feeder_head.parquet"), pd.read_csv(data_dir / "meters.csv"),
                         pd.read_csv(data_dir / "alarms.csv", parse_dates=["timestamp"]),
                         json.loads((results_dir / "summary.json").read_text())["site"])
        # a results folder without its own fitted models uses results/'s, the set the dashboard reads
        fitted = results_dir / "fitted_models.json"
        if not fitted.exists():
            fitted = ROOT / "results" / "fitted_models.json"
        self.versions = {"detector_version": provenance.detector_version(),
                         "calibration_version": provenance.calibration_version(fitted)}
        self.confidence = json.loads(fitted.read_text())["confidence_by_rule"]
        self._lock = threading.Lock()
        self._queue: dict | None = None

    # ---- helpers -------------------------------------------------------------------
    def _text(self, key: str) -> str:
        return self.T["ui"][key][self.lang]

    def _router(self) -> Router:
        # one connection per call: the server answers on many threads and SQLite connections can't follow
        self.state_dir.mkdir(parents=True, exist_ok=True)
        return Router(POLICY, self.state_dir / "decision_log.sqlite", versions=self.versions,
                      confidence_table=self.confidence)

    def _alert(self, alert_id: str) -> pd.Series:
        return pd.concat([pd.Series({"alert_id": alert_id}), self.by_alert.loc[alert_id]])

    def _incident(self, incident_id: str) -> pd.Series:
        if incident_id not in self.incidents.index:
            raise UnknownIncident(incident_id)
        return pd.concat([pd.Series({"incident_id": incident_id}), self.incidents.loc[incident_id]])

    def _verdicts(self, alerts: list[str], uncertain: bool, verdict: str) -> list[str]:
        """The verdict, or every plausible one when any alert's conformal set holds more than one."""
        if not uncertain:
            return [verdict]
        sets = self.by_alert.loc[alerts].prediction_set
        return [v for v in self.T["verdicts"] if any(v in s for s in sets)]

    def _routed(self, r: Router, inc: pd.Series) -> dict:
        members = self.by_alert.loc[inc.alerts].reset_index()
        lead = self._alert(inc.lead_alert)
        return route_once(r, inc, members, self.data, explain(lead, self.data, "en", self.T, self.alerts)["saw"],
                          self.state_dir / "snapshots")

    # ---- what the screen asks for ------------------------------------------------------
    def queue(self) -> dict:
        """Every incident, newest first as the dashboard lists them, with what a queue row shows."""
        if self._queue is None:   # alerts never change while the server runs
            q = self.incidents.reset_index().sort_values(["detected_at", "incident_id"], ascending=[False, True],
                                                         na_position="last")
            rows = [{
                "id": i.incident_id, "feeder": i.feeder if isinstance(i.feeder, str) else None,
                "verdict": i.verdict, "subtype": str(i.subtype),
                "verdicts": self._verdicts(i.alerts, bool(i.uncertain), i.verdict), "uncertain": bool(i.uncertain),
                "confidence": round(float(i.confidence), 3), "band": band(i.confidence),
                "tStart": _iso(i.t_start), "tEnd": _iso(i.t_end), "detectedAt": _iso(i.detected_at),
                "nAlerts": int(i.n_alerts), "assets": [str(a) for a in i.assets],
                "meters": [str(a) for a in i.assets if METER.match(str(a))],
                "headline": headline_only(self._alert(i.lead_alert), self.lang, self.T),
            } for i in q.itertuples()]
            self._queue = {"incidents": rows, "nAlerts": int(q.n_alerts.sum())}
        return self._queue

    def incident(self, incident_id: str, alert_id: str | None = None) -> dict:
        """One incident as the dashboard's right column shows it. Opening it routes and logs it once."""
        inc = self._incident(incident_id)
        members = self.by_alert.loc[inc.alerts].reset_index()
        a = self._alert(alert_id if alert_id in inc.alerts else inc.lead_alert)
        with self._lock:
            r = self._router()
            dec = self._routed(r, inc)
            r.expire_timeouts()   # unanswered T3 alerts past their timeout fall back to the safe default
            notified = dec["payload"].get("action") == r.policy.get("auto_notify_action")
            return {
                "id": incident_id, "feeder": inc.feeder if isinstance(inc.feeder, str) else None,
                "nAlerts": int(inc.n_alerts),
                "alerts": [{"id": m.alert_id, "asset": str(m.asset), "tStart": _iso(m.t_start), "verdict": m.verdict,
                            "verdicts": list(m.prediction_set), "uncertain": bool(m.uncertain),
                            "confidence": round(float(m.confidence), 3)} for m in members.itertuples()],
                "focus": self._focus(a),
                "routing": {"tier": dec["tier"],
                            "tierText": self.T["tiers"][dec["tier"]][self.lang].split(": ", 1)[1],
                            "reason": tier_reason(dec["rule"], self.T, self.lang)},
                "ruleConfidence": self._rule_confidence(r, members),
                "ownerMessage": owner_message(a, self.data, self.lang, self.T) if notified else None,
                "canUndo": bool(notified),
                "history": self._history(r, incident_id),
            }

    def decide(self, incident_id: str, operator: str, choice: str, reason: str = "") -> dict:
        """Approve / override / escalate / undo, written to the hash-chained log as the dashboard writes it."""
        inc = self._incident(incident_id)
        if choice not in CHOICES:
            raise Refused(f"{choice!r} is not a decision ({', '.join(CHOICES)}).")
        if not OPERATOR.match(operator or ""):
            raise Refused("Name the operator: letters, digits, dot or dash.")
        reason = (reason or "").strip()
        if choice in ("override", "undo") and not reason:
            raise Refused(self._text("need_reason"))
        with self._lock:
            r = self._router()
            self._routed(r, inc)   # decided before it was opened: route it first, as opening would
            logged = r.operator_decision(incident_id, operator, choice, reason)
            learning = r.last_decision(incident_id)["payload"].get("learning", [])
            return {
                "logged": logged,
                "learning": [{"rule": x["kind"].split("|")[0], "cell": self._text("cell_" + x["kind"].split("|")[1]),
                              "old": float(x["old"]), "new": float(x["new"]), "approved": int(x["approved"]),
                              "overridden": int(x["overridden"]),
                              "nextGoesToPerson": bool(x.get("next_goes_to_person"))} for x in learning],
                "undoWindowMinutes": int(r.policy["undo_window_minutes"]),
                "history": self._history(r, incident_id),
            }

    # ---- pieces of the incident ----------------------------------------------------------
    def _focus(self, a: pd.Series) -> dict:
        ex = explain(a, self.data, self.lang, self.T, self.alerts)
        sig, ch = signal_frame(a, self.data, self.T, self.lang)
        wide = sig.pivot(index="timestamp", columns="series", values="value").sort_index()
        end = min(max(a.t_end, a.t_start + pd.Timedelta(minutes=15)), sig.timestamp.max())
        shap, suspects = a.get("shap"), a.get("suspects")
        return {
            "id": a.alert_id, "asset": str(a.asset), "tStart": _iso(a.t_start), "tEnd": _iso(a.t_end),
            "detectedAt": _iso(a.detected_at), "verdict": a.verdict, "verdicts": list(a.prediction_set),
            "uncertain": bool(a.uncertain), "confidence": round(float(a.confidence), 3), "band": band(a.confidence),
            "explanation": {k: ex[k] for k in ("headline", "saw", "why", "check")} | {"notes": list(ex["notes"])},
            "evidence": evidence(a, self.data, self.lang, self.T),
            "signal": {"channel": ch, "unit": self.T["ui"]["units"][ch][self.lang],
                       "t": [_iso(t) for t in wide.index],
                       "series": {str(c): [_num(v) for v in wide[c]] for c in wide.columns},
                       "span": _span(wide.index, a.t_start, end)},
            "shap": [{"signal": self.T["shap_features"][k][self.lang], "value": _num(v)} for k, v in shap.items()]
            if isinstance(shap, dict) else None,
            "suspects": [{"meter": s["meter"], "weak": s.get("evidence") == "weak"} for s in suspects]
            if isinstance(suspects, list) else None,
        }

    def _rule_confidence(self, r: Router, members: pd.DataFrame) -> list[dict]:
        """B2: each rule's confidence in this incident, and how many operator decisions moved it."""
        kinds = dict.fromkeys(Event.from_verdict(incidents.alert_record(a)).kind for _, a in members.iterrows())
        out = []
        for kind in filter(None, kinds):
            lc = r.learned_confidence(kind)
            if lc is None:
                continue
            rule, cell = kind.split("|")
            out.append({"rule": rule, "cell": self._text("cell_" + cell), "table": float(lc["table"]),
                        "confidence": float(lc["confidence"]), "approved": int(lc["approved"]),
                        "overridden": int(lc["overridden"]), "nextGoesToPerson": bool(r.overridden_twice(kind))})
        return out

    def _history(self, r: Router, incident_id: str) -> dict:
        """What the log holds for this incident, the versions it was judged with, and whether the chain holds."""
        p = r.last_decision(incident_id, "ai")["payload"]
        w, ref = p["data_window"], p["snapshot_ref"]
        return {
            "rows": [{"at": pd.Timestamp(h["ts"], unit="s").strftime("%Y-%m-%d %H:%M:%S"), "actor": h["actor"],
                      "action": h["tier"] if h["actor"] == "ai"
                      else self.T["choices"].get(h["rule"], {}).get(self.lang, h["rule"]),
                      "reason": h["payload"].get("reason", tier_reason(h["rule"], self.T, self.lang))}
                     for h in r.history(incident_id)],
            "versions": f"{p['detector_version']} · {p['calibration_version']} · policy {r.policy['version']}",
            "window": {"meters": len(w["assets"]), "start": str(w["start"]), "end": str(w["end"])},
            "snapshot": {"file": Path(ref["path"]).name, "sha256": ref["sha256"]},
            "logOk": bool(r.verify_log()),
        }


class Desks:
    """Every neighborhood's desk, loaded one after another in the background; status() says which are ready.

    specs: {nid: {"label", "data", "results", "state"}} (scripts/arena_server.py builds them)."""

    def __init__(self, specs: dict[str, dict]):
        self.specs = specs
        self.desks: dict[str, OperatorDesk] = {}
        self.errors: dict[str, str] = {}

    def load(self) -> None:
        for nid, s in self.specs.items():
            try:
                self.desks[nid] = OperatorDesk(s["data"], s["results"], s["state"])
            except Exception as e:   # reported through /ops/status; the other neighborhoods still load
                self.errors[nid] = f"{type(e).__name__}: {e}"

    def status(self) -> dict:
        return {"neighborhoods": [{"id": nid, "label": s["label"], "ready": nid in self.desks,
                                   "error": self.errors.get(nid)} for nid, s in self.specs.items()]}


def respond(desks: Desks, method: str, path: str, body: bytes) -> tuple[int, dict]:
    """GET /ops/status · GET /ops/<nid>/queue · GET /ops/<nid>/incidents/<id>[?alert=<alert id>]
    · POST /ops/<nid>/incidents/<id>/decision {"operator", "choice", "reason"}"""
    url = urlsplit(path)
    parts = url.path.strip("/").split("/")[1:]   # after "ops"
    if method == "GET" and parts == ["status"]:
        return 200, desks.status()
    nid, rest = (parts[0], parts[1:]) if parts else ("", [])
    if nid not in desks.specs:
        return 404, {"error": f"no {method} {url.path}"}
    desk = desks.desks.get(nid)
    if desk is None:
        return 503, {"error": desks.errors.get(nid) or f"{desks.specs[nid]['label']} is still loading."}
    try:
        if method == "GET" and rest == ["queue"]:
            return 200, desk.queue()
        if method == "GET" and len(rest) == 2 and rest[0] == "incidents":
            return 200, desk.incident(rest[1], parse_qs(url.query).get("alert", [None])[0])
        if method == "POST" and len(rest) == 3 and rest[0] == "incidents" and rest[2] == "decision":
            req = json.loads(body or b"{}")
            if not isinstance(req, dict):
                return 400, {"error": "The request is not a JSON object."}
            return 200, desk.decide(rest[1], str(req.get("operator", "")), str(req.get("choice", "")),
                                    str(req.get("reason", "")))
    except UnknownIncident as e:
        return 404, {"error": f"No incident {e.args[0]} in {desks.specs[nid]['label']}."}
    except (Refused, json.JSONDecodeError) as e:
        return 400, {"error": str(e)}
    except Exception as e:   # answer with what broke instead of dropping the connection
        return 500, {"error": f"{type(e).__name__}: {e}"}
    return 404, {"error": f"no {method} {url.path}"}
