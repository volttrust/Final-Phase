"""Measured confidence per rule, and the conformal "I don't know" verdict (A4, at the end).

Each alert's confidence is how often alerts of its deciding rule had the right verdict in the
validation months (May to Jul), pulled toward the hand-set value and capped:

    conf = (correct + k * hand_set) / (n + k),  k = 10,  at most 0.97

"Right" means the alert matched an event and its verdict equals the event's verdict; a false alert
counts as wrong. Alerts where 2 or more rules agree get their own cell per rule, whose prior is the
hand-set value + 0.04; a cell with no validation alerts falls back to the rule's single-rule value.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from .detectors import CONF_CAP, AGREE_PRIOR_BONUS, hand_set_confidence

K = 10


def _cell(rules_fired) -> str:
    return "agree" if len(rules_fired) >= 2 else "single"


def correct(al: pd.DataFrame, res: pd.DataFrame) -> pd.Series:
    """True where the alert matched an event and gave that event's verdict."""
    ev_verdict = dict(zip(res.event_id, res.verdict))
    return al.matched_event.notna() & (al.matched_event.map(ev_verdict) == al.verdict)


def fit(al: pd.DataFrame, res: pd.DataFrame, split_of_t: np.ndarray, window: str = "val",
        idx: pd.DatetimeIndex | None = None, source: str = "") -> dict:
    """Fit the table on the alerts that start in `window`. `al` is evaluate.match's output."""
    a = al[split_of_t[al.start_idx.values] == window].assign(ok=correct(al, res), cell=lambda x: x.rules_fired.map(_cell))
    table = {}
    for rule in sorted(set(al.rule)):
        g = a[a.rule == rule]
        base = hand_set_confidence(rule)
        single = g[g.cell == "single"]
        n1, c1 = len(single), int(single.ok.sum())
        p1 = min(CONF_CAP, base)
        v1 = min(CONF_CAP, (c1 + K * p1) / (n1 + K))
        agree = g[g.cell == "agree"]
        n2, c2 = len(agree), int(agree.ok.sum())
        p2 = min(CONF_CAP, base + AGREE_PRIOR_BONUS)
        v2 = min(CONF_CAP, (c2 + K * p2) / (n2 + K)) if n2 else v1
        table[rule] = {"hand_set": base,
                       "single": {"n": n1, "correct": c1, "prior": p1, "confidence": round(v1, 3)},
                       "agree": {"n": n2, "correct": c2, "prior": p2, "confidence": round(v2, 3),
                                 "fallback_to_single": n2 == 0}}
    win = ""
    if idx is not None:
        t = idx[split_of_t == window]
        win = f"{t[0].date()} to {t[-1].date()}"
    return {"method": "per-rule verdict hit rate, pulled toward the hand-set value",
            "k": K, "cap": CONF_CAP, "agree_prior_bonus": AGREE_PRIOR_BONUS,
            "fit_date": str(dt.date.today()), "data": source, "window": f"{window}: {win}", "table": table}


def apply(al: pd.DataFrame, cal: dict) -> pd.DataFrame:
    """Set each alert's confidence from the fitted table; rules the table never saw keep their prior."""
    tab = cal["table"]

    def conf(r):
        row = tab.get(r.rule)
        if row is None:
            base = hand_set_confidence(r.rule)
            return round(min(CONF_CAP, base + (AGREE_PRIOR_BONUS if len(r.rules_fired) >= 2 else 0)), 3)
        return row[_cell(r.rules_fired)]["confidence"]

    al = al.copy()
    if len(al):
        al["confidence"] = [conf(r) for r in al.itertuples()]
    return al


def ece(conf: np.ndarray, ok: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error: share-weighted |accuracy - stated confidence| over 10 equal bins."""
    conf, ok = np.asarray(conf, float), np.asarray(ok, float)
    if not len(conf):
        return float("nan")
    b = np.minimum((conf * bins).astype(int), bins - 1)
    return float(sum((b == i).mean() * abs(ok[b == i].mean() - conf[b == i].mean())
                     for i in range(bins) if (b == i).any()))


def report(al: pd.DataFrame, res: pd.DataFrame, split_of_t: np.ndarray, splits=("test",)) -> tuple[dict, pd.DataFrame]:
    """ECE before (hand-set, +0.02 per extra rule) and after (measured), and stated vs observed per rule."""
    a = al[np.isin(split_of_t[al.start_idx.values], splits)].assign(ok=correct(al, res),
                                                                   cell=lambda x: x.rules_fired.map(_cell))
    summ = {"alerts": int(len(a)), "share_right": round(float(a.ok.mean()), 3) if len(a) else None,
            "ece_before": round(ece(a.confidence_hand_set, a.ok), 3),
            "ece_after": round(ece(a.confidence, a.ok), 3)}
    per = (a.groupby(["rule", "cell"])
            .agg(alerts=("ok", "size"), observed=("ok", "mean"), stated_before=("confidence_hand_set", "mean"),
                 stated_after=("confidence", "mean"))
            .round(3).reset_index())
    return summ, per


# ---- A4: split conformal "I don't know" verdict ------------------------------------------------
#
# Each alert gets a score per verdict, built from the rule confidences:
#   own verdict      p = the alert's measured confidence (table above)
#   other verdicts   share the rest (1 - p), in proportion to
#                    1 + mistakes of this rule that went to that verdict in the window
#                      + the confidence of any other rule that fired on the alert and says that verdict
# Nonconformity of an alert whose true verdict is y: 1 - p(y). Fitted on matched alerts of the
# window (May to Jul) only. Each deciding rule with at least MIN_GROUP matched alerts gets its own
# threshold (Mondrian conformal: 90 % coverage per rule); smaller and unseen rules share one.
# The set holds every verdict with 1 - p <= threshold; an empty set is given the alert's own verdict.
# More than one verdict in the set -> uncertain.

VERDICTS = ("grid_event", "equipment_fault", "data_quality")
ALPHA = 0.10
MIN_GROUP = 20
POOLED = "_pooled"


def _rule_verdict(rule: str) -> str | None:
    from .detectors import RULES, TX_RULES
    if rule in TX_RULES:
        return TX_RULES[rule][0]
    return next((r[1] for r in RULES if r[0] == rule), None)


def _true_verdict(al: pd.DataFrame, res: pd.DataFrame) -> pd.Series:
    return al.matched_event.map(dict(zip(res.event_id, res.verdict)))


def verdict_scores(al: pd.DataFrame, cal: dict, mistakes: dict | None = None) -> np.ndarray:
    """(alerts, 3) score per verdict, in VERDICTS order; each row sums to 1."""
    tab, mistakes = cal["table"], mistakes or {}
    out = np.zeros((len(al), len(VERDICTS)))
    for i, r in enumerate(al.itertuples()):
        own = float(r.confidence)
        w = {}
        for v in VERDICTS:
            if v == r.verdict:
                continue
            other = [tab[x]["single"]["confidence"] if x in tab else hand_set_confidence(x)
                     for x in r.rules_fired if x != r.rule and _rule_verdict(x) == v]
            w[v] = 1 + mistakes.get(r.rule, {}).get(v, 0) + (max(other) if other else 0)
        tot = sum(w.values())
        out[i] = [own if v == r.verdict else (1 - own) * w[v] / tot for v in VERDICTS]
    return out


def _quantile(s: np.ndarray, alpha: float) -> float:
    """Split-conformal threshold: the ceil((n+1)(1-alpha))-th smallest score (inf if n too small)."""
    n = len(s)
    k = int(np.ceil((n + 1) * (1 - alpha)))
    return float("inf") if k > n else float(np.sort(s)[k - 1])


def fit_conformal(al: pd.DataFrame, res: pd.DataFrame, split_of_t: np.ndarray, cal: dict,
                  window: str = "val", alpha: float = ALPHA, min_group: int = MIN_GROUP) -> dict:
    """Thresholds from the matched alerts that start in `window` (never the test months).
    `al` must already carry the measured confidence (apply)."""
    a = al[split_of_t[al.start_idx.values] == window]
    y = _true_verdict(a, res)
    a, y = a[y.notna()], y[y.notna()]
    mistakes = {}
    for rule, g in pd.DataFrame({"rule": a.rule, "verdict": a.verdict, "y": y}).groupby("rule"):
        wrong = g[g.y != g.verdict]
        mistakes[rule] = {v: int((wrong.y == v).sum()) for v in VERDICTS if (wrong.y == v).any()}
    p = verdict_scores(a, cal, mistakes)
    score = 1 - p[np.arange(len(a)), y.map(VERDICTS.index).to_numpy()]
    n_rule = a.rule.value_counts()
    own = sorted(r for r, n in n_rule.items() if n >= min_group)
    thresholds = {r: _quantile(score[(a.rule == r).to_numpy()], alpha) for r in own}
    pooled = ~a.rule.isin(own).to_numpy()
    thresholds[POOLED] = _quantile(score[pooled], alpha) if pooled.sum() else _quantile(score, alpha)
    if not np.isfinite(thresholds[POOLED]):
        thresholds[POOLED] = _quantile(score, alpha)
    return {"method": "split conformal, one threshold per deciding rule (Mondrian); score = 1 - p(true verdict)",
            "alpha": alpha, "target_coverage": round(1 - alpha, 3), "window": window, "min_group": min_group,
            "calibration_alerts": int(len(a)), "alerts_per_rule": {r: int(n) for r, n in n_rule.items()},
            "thresholds": {k: round(v, 6) for k, v in thresholds.items()}, "mistakes": mistakes}


def apply_conformal(al: pd.DataFrame, cal: dict, conf: dict) -> pd.DataFrame:
    """Add prediction_set (list of verdicts) and uncertain (more than one verdict) to every alert."""
    al = al.copy()
    if not len(al):
        return al.assign(prediction_set=[], uncertain=[])
    p = verdict_scores(al, cal, conf["mistakes"])
    th = conf["thresholds"]
    q = al.rule.map(lambda r: th.get(r, th[POOLED])).to_numpy(float)
    in_set = (1 - p) <= q[:, None] + 1e-9
    own = al.verdict.map(VERDICTS.index).to_numpy()
    in_set[np.arange(len(al)), own] |= ~in_set.any(1)
    al["prediction_set"] = [[v for v, keep in zip(VERDICTS, row) if keep] for row in in_set]
    al["uncertain"] = in_set.sum(1) > 1
    return al


def conformal_report(al: pd.DataFrame, res: pd.DataFrame, split_of_t: np.ndarray, splits=("test",)) -> dict:
    """On `splits`: coverage on matched alerts, share uncertain, accuracy of the sure ones, ECE."""
    a = al[np.isin(split_of_t[al.start_idx.values], splits)]
    ok = correct(a, res).to_numpy()
    y = _true_verdict(a, res)
    m = y.notna().to_numpy()
    cov = [t in s for t, s in zip(y[m], a.prediction_set[m])]
    unc = a.uncertain.to_numpy(bool)
    conf = a.confidence.to_numpy(float)
    r3 = lambda x: round(float(x), 3) if x == x else None   # noqa: E731
    return {
        "alerts": int(len(a)), "matched_alerts": int(m.sum()),
        "coverage": r3(np.mean(cov)) if len(cov) else None,
        "uncertain": int(unc.sum()), "share_uncertain": r3(unc.mean()) if len(a) else None,
        "mean_set_size": r3(a.prediction_set.map(len).mean()) if len(a) else None,
        "accuracy_all": r3(ok.mean()) if len(a) else None,
        "accuracy_not_uncertain": r3(ok[~unc].mean()) if (~unc).any() else None,
        "accuracy_uncertain": r3(ok[unc].mean()) if unc.any() else None,
        "ece_all": r3(ece(conf, ok)), "ece_not_uncertain": r3(ece(conf[~unc], ok[~unc])),
    }
