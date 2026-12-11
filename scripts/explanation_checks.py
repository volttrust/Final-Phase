"""Explanation fidelity and stability for the SHAP explanations of forest alerts.

    python scripts/explanation_checks.py                  # seed 42 (data/)
    python scripts/explanation_checks.py --data data_2026 --out results/fresh_seed_2026

At each forest alert's peak row:
    fidelity        replace the signal SHAP names first by its training median: does the anomaly score
                    drop, and does the reading fall back under the alert threshold?
    fidelity_random the same with a signal picked at random, for comparison
    stability_noise add noise of 5% of each signal's training spread, 20 times: how often SHAP still
                    names the same signal first?
    consistency     among alerts that matched the same true problem type, the share whose top signal is
                    that type's most common one
Writes results/explanation_checks.csv (or OUT/explanation_checks.csv). Nothing else is changed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from volttrust.detect import detectors, evaluate, features  # noqa: E402

NOISE, DRAWS, SEED = 0.05, 20, 0


def main(argv=None):
    import shap

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="results")
    a = ap.parse_args(argv)
    data, out = ROOT / a.data, ROOT / a.out
    D = features.load(data)
    R = features.residuals(D)
    det = detectors.detect(D, R)
    forest = det.forest
    events = pd.read_csv(data / "events.csv")
    topo = pd.DataFrame(json.loads((data / "topology.json").read_text())["meters"]).set_index("meter_id")
    meter_phase = {m: f"F{f + 1}-{p}" for m, f, p in zip(D.meters, D.feeder, topo.loc[D.meters, "phase"])}
    res, al = evaluate.match(det.alerts, events, D.idx, meter_phase, collected=D.collected, meters=D.meters)
    al = al[(al.rule == "iforest") & (D.split[al.start_idx.values] != "train")]
    ev_type = dict(zip(res.event_id, res.anomaly_type))

    col = {m: j for j, m in enumerate(D.meters)}
    X = []
    for r in al.itertuples():
        j = col[r.asset]
        t = r.start_idx + int(np.nanargmax(np.nan_to_num(det.if_score[r.start_idx:r.end_idx, j], nan=-np.inf)))
        X.append(np.nan_to_num(forest["features"][t, j]))
    X = np.asarray(X)
    model, thr, bg = forest["model"], forest["threshold"], forest["background"]
    median, spread = np.median(bg, 0), bg.std(0)
    ex = shap.TreeExplainer(model, shap.maskers.Independent(bg, max_samples=len(bg)))

    def tops(Z):
        return np.argmax(-np.asarray(ex.shap_values(Z, check_additivity=False)), 1)

    def anomaly(Z):
        return -model.score_samples(Z)

    top = tops(X)
    base = anomaly(X)
    rng = np.random.default_rng(SEED)
    rand = np.array([rng.choice([f for f in range(X.shape[1]) if f != k]) for k in top])

    def knock_out(cols):
        Z = X.copy()
        Z[np.arange(len(Z)), cols] = median[cols]
        s = anomaly(Z)
        return float(np.mean(s < base)), float(np.mean(s <= thr)), float(np.median((base - s) / base))

    fid = knock_out(top)
    fid_rand = knock_out(rand)
    same = np.zeros(len(X))
    for _ in range(DRAWS):
        same += tops(X + rng.normal(0, NOISE * spread, X.shape)) == top
    stab = same / DRAWS

    names = np.array(detectors.IF_FEATURES)[top]
    true = al.matched_event.map(ev_type).to_numpy()
    matched = pd.Series(names[pd.notna(true)], index=true[pd.notna(true)])
    cons = matched.groupby(level=0).agg(lambda s: (s == s.mode().iloc[0]).mean())
    n_by_type = matched.groupby(level=0).size()

    rows = [
        ("fidelity_score_drops", fid[0], "top SHAP signal set to its training median"),
        ("fidelity_alert_clears", fid[1], "same, reading falls back under the alert threshold"),
        ("fidelity_median_score_drop", fid[2], "relative drop of the anomaly score"),
        ("fidelity_random_score_drops", fid_rand[0], "a random other signal set to its median"),
        ("fidelity_random_alert_clears", fid_rand[1], "same, reading falls back under the alert threshold"),
        ("fidelity_random_median_score_drop", fid_rand[2], "relative drop of the anomaly score"),
        ("stability_noise_same_top", float(stab.mean()), f"noise {NOISE:.0%} of each signal's spread, {DRAWS} draws"),
        ("consistency_same_top_within_type", float((cons * n_by_type).sum() / n_by_type.sum()),
         f"{len(n_by_type)} problem types, {int(n_by_type.sum())} matched alerts"),
    ]
    table = pd.DataFrame(rows, columns=["measure", "value", "note"]).assign(
        value=lambda d: d.value.round(3), alerts=len(X), months="val+test")
    table.to_csv(out / "explanation_checks.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
