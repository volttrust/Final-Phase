"""Operator pilot: do people over-trust or under-trust VoltTrust's verdicts?

    python scripts/pilot_report.py [--answers app/state/pilot_answers.csv] [--out results/pilot_report.csv]

Reads the answers that the dashboard's pilot mode writes (one row per participant and item) and
scores them against the answer key. The key is not in app/pilot_alerts.csv: each item's alert is
looked up in results/alerts.csv, and the truth is the verdict of the injected event it matched in
data/events.csv, or "nothing" for a false alert. The system's verdict is right when it gives that
event's verdict (volttrust.detect.calibrate.correct, the rule behind the confidence table); the
items where it is wrong are the traps.

For all answers, each group, and explanation shown or hidden:
    over_trust      wrong verdicts approved / answers on wrong verdicts
    under_trust     right verdicts overridden / answers on right verdicts (escalate is neither)
    call_accuracy   the participant's own call equals the truth / all answers
    median_seconds  per item
each rate with a 95% Wilson range; then "shown minus hidden" and "group 1 minus group 2", with
Newcombe's range for a difference of two rates. Each person gives several answers but the ranges
count answers as independent, so they are somewhat too narrow.

Writes results/pilot_report.csv (slice, metric, k, n, value, lo, hi) and prints a short table.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from volttrust.detect import calibrate  # noqa: E402

STATE = Path(os.environ.get("VOLTTRUST_STATE", ROOT / "app" / "state"))
ANSWERS = Path(os.environ.get("VOLTTRUST_PILOT_ANSWERS", STATE / "pilot_answers.csv"))   # as app/dashboard.py
NEEDED = ["participant", "group", "item", "explanation_shown", "call", "action", "seconds"]
RATES = ("over_trust", "under_trust", "call_accuracy")
Z = 1.959963984540054


def wilson(k: int, n: int) -> tuple[float, float]:
    """95% Wilson score range for k successes in n."""
    if n == 0:
        return math.nan, math.nan
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def diff_range(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float]:
    """95% range for k1/n1 - k2/n2 from the two Wilson ranges (Newcombe 1998, method 10)."""
    if n1 == 0 or n2 == 0:
        return math.nan, math.nan
    p1, p2 = k1 / n1, k2 / n2
    (l1, u1), (l2, u2) = wilson(k1, n1), wilson(k2, n2)
    return p1 - p2 - math.hypot(p1 - l1, u2 - p2), p1 - p2 + math.hypot(u1 - p1, p2 - l2)


def answer_key(items: pd.DataFrame, alerts: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """item, set, alert_id, system_verdict, truth, system_right for the pilot items."""
    k = items[["item", "set", "alert_id"]].merge(alerts[["alert_id", "verdict", "matched_event"]],
                                                 on="alert_id", how="left", validate="one_to_one")
    if k.verdict.isna().any():
        raise SystemExit(f"pilot alerts missing from the alerts file: {k.alert_id[k.verdict.isna()].tolist()}")
    truth = k.matched_event.map(events.set_index("event_id").verdict).fillna("nothing")
    return k.assign(system_verdict=k.verdict, truth=truth, system_right=calibrate.correct(k, events).to_numpy())[
        ["item", "set", "alert_id", "system_verdict", "truth", "system_right"]]


def read_answers(path: Path) -> pd.DataFrame:
    """The answers file, first answer per participant and item (reloading the page restarts at item 1)."""
    a = pd.read_csv(path)
    missing = [c for c in NEEDED if c not in a.columns]
    if missing:
        raise SystemExit(f"{path} lacks columns {missing}")
    a["participant"] = a.participant.astype(str).str.strip()
    first = a.drop_duplicates(["participant", "item"], keep="first")
    if len(first) < len(a):
        print(f"{len(a) - len(first)} repeated answers dropped (participant restarted); first answer kept")
    return first


def score(answers: pd.DataFrame, key: pd.DataFrame) -> pd.DataFrame:
    s = answers.merge(key[["item", "truth", "system_right"]], on="item", how="left", validate="many_to_one")
    if s.truth.isna().any():
        raise SystemExit(f"answers for unknown items: {sorted(set(s.item[s.truth.isna()]))}")
    return s.assign(approved=s.action == "approve", overrode=s.action == "override", call_right=s.call == s.truth)


def _counts(s: pd.DataFrame) -> dict:
    wrong, right = s[~s.system_right], s[s.system_right]
    return {"over_trust": (int(wrong.approved.sum()), len(wrong)),
            "under_trust": (int(right.overrode.sum()), len(right)),
            "call_accuracy": (int(s.call_right.sum()), len(s))}


def report(scored: pd.DataFrame) -> pd.DataFrame:
    slices = {"all": scored,
              "group 1": scored[scored.group == 1], "group 2": scored[scored.group == 2],
              "explanation shown": scored[scored.explanation_shown == "Y"],
              "explanation hidden": scored[scored.explanation_shown == "N"]}
    rows, counts = [], {}
    for name, s in slices.items():
        counts[name] = _counts(s)
        for m, (k, n) in counts[name].items():
            rows.append({"slice": name, "metric": m, "k": k, "n": n, "value": k / n if n else math.nan,
                         **dict(zip(("lo", "hi"), wilson(k, n)))})
        rows.append({"slice": name, "metric": "median_seconds", "n": len(s), "value": s.seconds.median()})
        rows.append({"slice": name, "metric": "participants", "value": s.participant.nunique()})
    for name, a, b in (("shown minus hidden", "explanation shown", "explanation hidden"),
                       ("group 1 minus group 2", "group 1", "group 2")):
        for m in RATES:
            (k1, n1), (k2, n2) = counts[a][m], counts[b][m]
            rows.append({"slice": name, "metric": m, "value": k1 / n1 - k2 / n2 if n1 and n2 else math.nan,
                         **dict(zip(("lo", "hi"), diff_range(k1, n1, k2, n2)))})
        rows.append({"slice": name, "metric": "median_seconds",
                     "value": slices[a].seconds.median() - slices[b].seconds.median()})
    return pd.DataFrame(rows, columns=["slice", "metric", "k", "n", "value", "lo", "hi"])


def _cell(r) -> str:
    if r.metric in ("median_seconds", "participants"):
        return "n/a" if pd.isna(r.value) else f"{r.value:+.0f}" if "minus" in r.slice else f"{r.value:.0f}"
    if pd.isna(r.value):
        return "n/a"
    if "minus" in r.slice:
        return f"{r.value * 100:+.0f} [{r.lo * 100:+.0f}, {r.hi * 100:+.0f}] pts"
    return f"{r.value:.0%} [{r.lo:.0%}, {r.hi:.0%}] {int(r.k)}/{int(r.n)}"


def table(rep: pd.DataFrame) -> pd.DataFrame:
    names = {"over_trust": "over-trust", "under_trust": "under-trust", "call_accuracy": "own call right",
             "median_seconds": "median s", "participants": "people"}
    t = rep.assign(cell=[_cell(r) for r in rep.itertuples()]).pivot(index="slice", columns="metric", values="cell")
    return t.reindex(index=list(dict.fromkeys(rep["slice"])), columns=list(names)).rename(columns=names).fillna("")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--answers", type=Path, default=ANSWERS)
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "pilot_report.csv")
    args = ap.parse_args(argv)
    key = answer_key(pd.read_csv(ROOT / "app" / "pilot_alerts.csv"),
                     pd.read_csv(ROOT / "results" / "alerts.csv", usecols=["alert_id", "verdict", "matched_event"]),
                     pd.read_csv(ROOT / "data" / "events.csv"))
    rep = report(score(read_answers(args.answers), key))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rep.round(4).to_csv(args.out, index=False)
    traps = key[~key.system_right]
    print("traps (system verdict wrong): " + ", ".join(
        f"item {r.item} (set {r.set}, says {r.system_verdict}, truth {r.truth})" for r in traps.itertuples()))
    print(table(rep).to_string())
    print("95% ranges count answers as independent; with few people they are wide and somewhat too narrow.")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
