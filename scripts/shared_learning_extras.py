#!/usr/bin/env python3
"""Extras for Goal 4 (build on scripts/shared_learning.py, same inputs).

1. privacy_cost.csv : Laplace noise on the shared counts, sweep of epsilon
2. cold_start.csv   : newcomer's calibration error after 1, 3, 7, 14, 28 days
3. poisoning.csv    : 0..N liars, different lie sizes; mean vs median vs reputation filter
"""
import argparse
import itertools
import statistics
from pathlib import Path

import numpy as np
import pandas as pd

from shared_learning import counts_from, demo, ece, load_real, pool_mean, pool_median

EPSILONS = [0.1, 0.5, 1, 2, 5, float("inf")]       # inf = no noise
DAYS = [1, 3, 7, 14, 28]
LIE_SIZES = [1, 3, 10]                              # liar reports size x its volume, all "right"
REP_THRESHOLD = 0.15                                # reputation: drop nodes this far from the median rate
MIN_N = 5


# ------------------------------------------------------------------ helpers
def conf_for(prep, conf):
    return prep["key"].map(conf).fillna(prep["hand"])


def ece_on(prep, c, mask):
    return ece(c[mask], prep.loc[mask, "correct"])


def split_scores(prep, c):
    return {s: ece_on(prep, c, prep["split"] == s) for s in ("first_weeks", "test")}


def hand_of(nodes):
    return pd.concat(nodes.values()).groupby("key")["hand"].mean().to_dict()


def lie_f(report, f):
    return {k: (f * (a + b), 0) for k, (a, b) in report.items()}


def noisy(report, eps, rng):
    if np.isinf(eps):
        return report
    return {k: (max(0.0, a + rng.laplace(0, 1 / eps)), max(0.0, b + rng.laplace(0, 1 / eps)))
            for k, (a, b) in report.items()}


# --------------------------------------------------------------- reputation
def deviations(reports):
    """How far each node's per-rule success rates sit from the median of all nodes."""
    rates = {}
    for r in reports:
        for k, (a, b) in r.items():
            if a + b >= MIN_N:
                rates.setdefault(k, []).append(a / (a + b))
    med = {k: statistics.median(v) for k, v in rates.items() if len(v) >= 2}
    out = []
    for r in reports:
        d = [abs(a / (a + b) - med[k]) for k, (a, b) in r.items() if k in med and a + b >= MIN_N]
        out.append(float(np.mean(d)) if d else 0.0)
    return out


def pool_reputation(reports, hand, thr=REP_THRESHOLD):
    """Drop nodes whose deviation exceeds thr, then mean-pool the rest."""
    devs = deviations(reports)
    flagged = [d > thr for d in devs]
    keep = [r for r, f in zip(reports, flagged) if not f] or reports
    return pool_mean(keep, hand), flagged


# ------------------------------------------------------------ 1. privacy cost
def privacy_cost(nodes, reps=20, seed=0):
    rng = np.random.default_rng(seed)
    hand = hand_of(nodes)
    counts = {k: counts_from(p) for k, p in nodes.items()}
    rows = []
    for new, prep in nodes.items():
        others = [c for k, c in counts.items() if k != new]
        for split, v in split_scores(prep, prep["hand"]).items():
            rows.append(dict(epsilon=np.nan, method="alone_hand_set", split=split, ece=v))
        for eps in EPSILONS:
            for _ in range(1 if np.isinf(eps) else reps):
                rep = [noisy(c, eps, rng) for c in others]
                methods = {"mean": pool_mean(rep, hand)}
                if len(others) >= 3:
                    methods["median"] = pool_median(rep, hand)
                for m, conf in methods.items():
                    for split, v in split_scores(prep, conf_for(prep, conf)).items():
                        rows.append(dict(epsilon=eps, method=m, split=split, ece=v))
    df = pd.DataFrame(rows)
    return df.groupby(["method", "epsilon", "split"], dropna=False)["ece"].mean().reset_index()


# -------------------------------------------------------------- 2. cold start
def cold_start(nodes):
    hand = hand_of(nodes)
    counts = {k: counts_from(p) for k, p in nodes.items()}
    rows = []
    for new, prep in nodes.items():
        others = [c for k, c in counts.items() if k != new]
        confs = {"alone_hand_set": prep["hand"],
                 "network_mean": conf_for(prep, pool_mean(others, hand))}
        if len(others) >= 3:
            confs["network_median"] = conf_for(prep, pool_median(others, hand))
        for d in DAYS:
            m = prep["day"] < d
            if m.sum() == 0:
                continue
            for name, c in confs.items():
                rows.append(dict(days=d, method=name, ece=ece_on(prep, c, m), n_alerts=int(m.sum())))
    df = pd.DataFrame(rows)
    return df.groupby(["method", "days"]).agg(ece=("ece", "mean"), n_alerts=("n_alerts", "mean")).reset_index()


# --------------------------------------------------------------- 3. poisoning
def poisoning(nodes):
    hand = hand_of(nodes)
    counts = {k: counts_from(p) for k, p in nodes.items()}
    rows = []
    for new, prep in nodes.items():
        names = [k for k in counts if k != new]
        if len(names) < 3:
            print("WARNING: need >= 3 reporting nodes for median/reputation")
            continue
        for n_liars in range(len(names) + 1):
            for liars in itertools.combinations(names, n_liars):
                for f in (LIE_SIZES if n_liars else [1]):
                    rep = [lie_f(counts[k], f) if k in liars else counts[k] for k in names]
                    caught = None
                    res = {"mean": pool_mean(rep, hand), "median": pool_median(rep, hand)}
                    res["reputation"], flagged = pool_reputation(rep, hand)
                    for m, conf in res.items():
                        for split, v in split_scores(prep, conf_for(prep, conf)).items():
                            row = dict(n_liars=n_liars, lie_size=f if n_liars else 0, method=m, split=split, ece=v)
                            if m == "reputation":
                                is_liar = [k in liars for k in names]
                                row["liars_flagged"] = (sum(a and b for a, b in zip(is_liar, flagged)) / n_liars
                                                        if n_liars else np.nan)
                                row["honest_flagged"] = sum((not a) and b for a, b in zip(is_liar, flagged))
                            rows.append(row)
    df = pd.DataFrame(rows)
    return df.groupby(["n_liars", "lie_size", "method", "split"]).mean(numeric_only=True).reset_index()


# ----------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nodes", nargs="*")
    ap.add_argument("--split-by-feeder", action="store_true")
    ap.add_argument("--only", choices=["privacy", "cold", "poison", "all"], default="all")
    ap.add_argument("--outdir", default="results")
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
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    jobs = {"privacy": ("privacy_cost.csv", privacy_cost),
            "cold": ("cold_start.csv", cold_start),
            "poison": ("poisoning.csv", poisoning)}
    for key, (fname, fn) in jobs.items():
        if a.only in (key, "all"):
            df = fn(nodes)
            df.to_csv(out / fname, index=False)
            print(f"\n== {fname} ==")
            print(df.round(3).to_string(index=False, max_rows=40))


if __name__ == "__main__":
    main()
