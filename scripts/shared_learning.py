#!/usr/bin/env python3
"""B4 - Three neighborhoods, one number.
"""
import argparse
import ast
import statistics
from pathlib import Path

import numpy as np
import pandas as pd

K_PRIOR = 20       # pull toward the hand-set value when a rule has few alerts (as C19)
CAP = 0.97         # same cap as C19
LIE_FACTOR = 3     # a liar reports 3x its volume, all "right"
FIRST_DAYS = 28    # "first weeks" of a newcomer


# ---------------------------------------------------------------- maths
def ece(conf, correct, bins=10):
    """Expected calibration error. Swap for volttrust calibrate.ece if preferred."""
    conf, correct = np.asarray(conf, float), np.asarray(correct, float)
    if len(conf) == 0:
        return float("nan")
    idx = np.minimum((conf * bins).astype(int), bins - 1)
    err = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            err += m.mean() * abs(conf[m].mean() - correct[m].mean())
    return float(err)


def shrink(right, n, hand, k=K_PRIOR):
    return min((right + k * hand) / (n + k), CAP)


def counts_from(prep):
    """What a neighborhood shares: per-key (right, wrong) on its validation months."""
    v = prep[prep["split"] == "val"]
    out = {}
    for key, g in v.groupby("key"):
        right = int(g["correct"].sum())
        out[key] = (right, len(g) - right)
    return out


def pool_mean(reports, hand):
    out = {}
    for key in set().union(*[r.keys() for r in reports]):
        rows = [r[key] for r in reports if key in r]
        right, n = sum(a for a, _ in rows), sum(a + b for a, b in rows)
        out[key] = shrink(right, n, hand.get(key, 0.5))
    return out


def pool_median(reports, hand):
    out = {}
    for key in set().union(*[r.keys() for r in reports]):
        rows = [r[key] for r in reports if key in r and sum(r[key]) > 0]
        if not rows:
            continue
        rate = statistics.median(a / (a + b) for a, b in rows)
        n = statistics.median(a + b for a, b in rows)
        out[key] = shrink(rate * n, n, hand.get(key, 0.5))
    return out


def lie(report):
    """Inflated report: everything 'right', 3x the volume."""
    return {k: (LIE_FACTOR * (a + b), 0) for k, (a, b) in report.items()}


def score(prep, conf_series):
    out = {}
    for split in ("first_weeks", "test"):
        s = prep["split"] == split
        out[split] = ece(conf_series[s], prep.loc[s, "correct"])
    return out


def run(nodes):
    """nodes: {name: prepared DataFrame [key, correct, split, hand, own_conf]}"""
    allp = pd.concat(nodes.values())
    hand = allp.groupby("key")["hand"].mean().to_dict()
    counts = {k: counts_from(p) for k, p in nodes.items()}
    rows = []

    def add(new, liar, method, res):
        for split, v in res.items():
            rows.append(dict(newcomer=new, liar=liar, method=method, split=split, ece=v))

    def net(prep, conf):
        return prep["key"].map(conf).fillna(prep["hand"])

    for new, prep in nodes.items():
        others = {k: c for k, c in counts.items() if k != new}
        add(new, "", "alone_hand_set", score(prep, prep["hand"]))
        add(new, "", "reference_own_measured", score(prep, prep["own_conf"]))
        add(new, "", "network_mean_honest", score(prep, net(prep, pool_mean(list(others.values()), hand))))
        if len(others) >= 3:
            add(new, "", "network_median_honest", score(prep, net(prep, pool_median(list(others.values()), hand))))
        for liar in others:
            rep = [lie(c) if k == liar else c for k, c in others.items()]
            add(new, liar, "liar_mean", score(prep, net(prep, pool_mean(rep, hand))))
            if len(others) >= 3:
                add(new, liar, "liar_median", score(prep, net(prep, pool_median(rep, hand))))
    if len(nodes) < 4:
        print("WARNING: fewer than 4 nodes -> median defence not measurable")
    return pd.DataFrame(rows)


# ------------------------------------------------------ real data adapter
def _fired(s):
    if isinstance(s, str):
        try:
            return ast.literal_eval(s)
        except (ValueError, SyntaxError):
            return [s]
    return list(s) if isinstance(s, (list, tuple)) else []


def prepare(alerts, event_results=None, first_days=FIRST_DAYS):
    a = alerts.copy()
    t = pd.to_datetime(a["t_start"])
    agree = a["rules_fired"].apply(lambda s: len(_fired(s)) >= 2)       # C20: agreeing rules
    a["key"] = np.where(agree, a["rule"].astype(str) + "+agree", a["rule"].astype(str))
    matched = a["matched_event"].notna() & (a["matched_event"].astype(str).str.strip() != "")
    if event_results is not None:                                       # right = event AND verdict
        true_v = event_results.set_index("event_id")["verdict"]
        a["correct"] = (matched & (a["matched_event"].map(true_v) == a["verdict"])).astype(int)
    else:
        a["correct"] = matched.astype(int)
    m = t.dt.month
    split = np.where(m <= 4, "train", np.where(m <= 7, "val", "test"))  # Jan-Apr / May-Jul / Aug-Dec
    split = np.where(t < t.min().normalize() + pd.Timedelta(days=first_days), "first_weeks", split)
    a["split"] = split
    a["day"] = (t - t.min().normalize()).dt.total_seconds() / 86400      # days since the year starts
    return a[["key", "correct", "split", "day", "confidence_hand_set", "confidence", "feeder"]].rename(
        columns={"confidence_hand_set": "hand", "confidence": "own_conf"})


def load_real(folder, split_by_feeder=False):
    folder = Path(folder)
    alerts = pd.read_csv(folder / "alerts.csv")
    er = folder / "event_results.csv"
    prep = prepare(alerts, pd.read_csv(er) if er.exists() else None)
    if not split_by_feeder:
        return {"": prep}
    return {f"/{f}": prep[prep["feeder"] == f].copy() for f in ("F1", "F2")}


# ----------------------------------------------------------- synthetic demo
def demo(n_nodes=4, seed=0):
    rng = np.random.default_rng(seed)
    keys = [f"rule_{i}" for i in range(8)]
    truth = {k: rng.uniform(0.6, 0.98) for k in keys}
    nodes = {}
    for i in range(n_nodes):
        acc = {k: float(np.clip(truth[k] + rng.normal(0, 0.03), 0.3, 0.99)) for k in keys}
        recs = []
        for split, n, d0, d1 in (("first_weeks", 40, 0, 28), ("val", 300, 120, 210), ("test", 400, 213, 365)):
            for _ in range(n):
                k = keys[rng.integers(len(keys))]
                recs.append((k, int(rng.random() < acc[k]), split, rng.uniform(d0, d1), 0.90, acc[k], "F1"))
        nodes[f"node{i}"] = pd.DataFrame(
            recs, columns=["key", "correct", "split", "day", "hand", "own_conf", "feeder"])
    return nodes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nodes", nargs="*", help="name=folder (or folder)")
    ap.add_argument("--split-by-feeder", action="store_true")
    ap.add_argument("--out", default="results/shared_learning.csv")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if a.demo:
        nodes = demo()
    else:
        nodes = {}
        for spec in a.nodes:
            name, _, path = spec.partition("=")
            if not path:
                name, path = Path(spec).name, spec
            for suffix, prep in load_real(path, a.split_by_feeder).items():
                nodes[name + suffix] = prep
    df = run(nodes)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out, index=False)
    print(df.groupby(["method", "split"])["ece"].mean().round(3).unstack())
    print(f"\nwritten: {a.out}")


if __name__ == "__main__":
    main()
