"""What the physics layer adds: VoltTrust against plain detectors, scored the same way.

    python scripts/baselines.py                       # seed 42 (data/)
    python scripts/baselines.py --data data_2026 --out results/fresh_seed_2026

Four detectors, each fitted on January to April and scored by detect.evaluate on the same events:
    voltrust             the full detector (physics rules, solar checks, forest, verdict table)
    iforest_physics      the Isolation Forest alone, on the physics residuals (no rules)
    iforest_raw          the same forest on the raw readings (voltage, current, power, hour of day)
    ocsvm_raw            a One-Class SVM on the same raw readings
The plain detectors give no verdict (grid event or data problem), so they have no verdict accuracy.
Each threshold is the same training-score quantile as VoltTrust's forest.
Writes results/baselines.csv (or OUT/baselines.csv). Nothing else is changed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.svm import OneClassSVM

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from volttrust.detect import detectors, evaluate, features  # noqa: E402

RAW = ("voltage_v", "current_a", "active_power_kw")
GAP = 4          # merge flagged rows less than 1 h apart into one alert, as the detector does
SEED = 0


def raw_features(D) -> np.ndarray:
    hour = D.idx.hour.values + D.idx.minute.values / 60
    cyc = np.stack([np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)], -1)
    chans = np.stack([D.m[c] for c in RAW], -1)
    return np.concatenate([chans, np.broadcast_to(cyc[:, None, :], (D.T, D.H, 2))], -1)


def flags_from(model_fit, X3: np.ndarray, train: np.ndarray, q: float, n_fit: int) -> np.ndarray:
    """Fit on a sample of training rows, flag rows scoring above the q-quantile of the training scores."""
    T, H, _ = X3.shape
    X = X3.reshape(T * H, -1)
    ok = np.isfinite(X).all(1)
    tr = np.where(np.repeat(train, H) & ok)[0]
    rng = np.random.default_rng(SEED)
    fit_rows = rng.choice(tr, size=min(n_fit, len(tr)), replace=False)
    scaler = StandardScaler().fit(X[fit_rows])
    model = model_fit(scaler.transform(X[fit_rows]))
    score = np.full(len(X), np.nan)
    score[ok] = -model.score_samples(scaler.transform(X[ok]))
    thr = np.quantile(score[fit_rows], q)
    return (score > thr).reshape(T, H)


def alerts_from(flags: np.ndarray, D, name: str) -> pd.DataFrame:
    batch = int(D.site.batch_hours * 4)
    rows = []
    for j, m in enumerate(D.meters):
        for s, e in detectors._runs(flags[:, j], GAP):
            rows.append({"asset": m, "rule": name, "verdict": "unknown", "subtype": "",
                         "start_idx": s, "end_idx": e,
                         "detected_idx": min(detectors.detected_index(name, s, D.T, batch, False), D.T - 1)})
    return pd.DataFrame(rows, columns=["asset", "rule", "verdict", "subtype", "start_idx", "end_idx", "detected_idx"])


def score(name: str, al: pd.DataFrame, D, events, meter_phase, has_verdict: bool) -> list[dict]:
    res, al = evaluate.match(al, events, D.idx, meter_phase, collected=D.collected, meters=D.meters)
    s = evaluate.summarize(res, al, D.idx, D.split)
    out = []
    for sp in ("val", "test"):
        r = s[sp]
        out.append({"detector": name, "months": sp, "event_recall": r["event_recall"],
                    "verdict_accuracy": r["verdict_accuracy_on_detected"] if has_verdict else None,
                    "alerts": r["alerts"], "alert_precision": r["alert_precision"],
                    "false_alerts_per_feeder_per_day": r["false_alerts_per_feeder_per_day"]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="results")
    a = ap.parse_args(argv)
    data, out = ROOT / a.data, ROOT / a.out
    D = features.load(data)
    R = features.residuals(D)
    P = detectors.Params()
    events = pd.read_csv(data / "events.csv")
    topo = pd.DataFrame(json.loads((data / "topology.json").read_text())["meters"]).set_index("meter_id")
    meter_phase = {m: f"F{f + 1}-{p}" for m, f, p in zip(D.meters, D.feeder, topo.loc[D.meters, "phase"])}
    train = D.split == "train"

    rows = []
    det = detectors.detect(D, R, P)
    rows += score("voltrust", det.alerts, D, events, meter_phase, True)
    rows += score("iforest_physics", alerts_from(det.flags["iforest"], D, "iforest"), D, events, meter_phase, False)
    X = raw_features(D)
    forest = flags_from(lambda Z: IsolationForest(n_estimators=200, max_samples=4096, random_state=SEED).fit(Z),
                        X, train, P.if_quantile, 200_000)
    rows += score("iforest_raw", alerts_from(forest, D, "iforest_raw"), D, events, meter_phase, False)
    svm = flags_from(lambda Z: OneClassSVM(nu=0.01, gamma="scale").fit(Z), X, train, P.if_quantile, 20_000)
    rows += score("ocsvm_raw", alerts_from(svm, D, "ocsvm_raw"), D, events, meter_phase, False)

    table = pd.DataFrame(rows)
    table.to_csv(out / "baselines.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
