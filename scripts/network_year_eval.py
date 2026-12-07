"""Full year on the three neighborhoods: does the network witness keep false alerts and grid-event
verdicts where they were? Writes results/network/year_eval.md.

    PYTHONPATH=src python scripts/network_year_eval.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from mdtable import md_table

from volttrust.detect import run

ROOT = Path(__file__).resolve().parents[1]
NODES = ("n1", "n2", "n3")
HEADS = ("concentrator", "none", "network")
UPSTREAM = {"voltage_sag", "mv_undervoltage", "tap_swell", "frequency_excursion"}
LOCAL_PHYSICAL = {"outage", "phase_loss", "high_resistance_joint", "leakage"}


def run_one(node: str, head: str) -> Path:
    out = ROOT / f"results/network/year/{node}_{head}"
    args = ["--data", f"data_net/{node}", "--out", str(out), "--head-meter", head]
    if head == "network":
        args += ["--peers", *[f"data_net/{n}" for n in NODES if n != node]]
    run.main(args)
    return out


def row(node: str, head: str, out: Path) -> dict:
    test = json.loads((out / "summary.json").read_text())["test"]
    res = pd.read_csv(out / "event_results.csv")
    res = res[res.split == "test"]

    def acc(types):
        r = res[res.anomaly_type.isin(types) & res.detected]
        return round(float(r.verdict_correct.mean()), 3) if len(r) else None

    def rec(types):
        r = res[res.anomaly_type.isin(types)]
        return round(float(r.detected.mean()), 3) if len(r) else None

    return {"node": node, "head": head, "recall": test["event_recall"],
            "verdict_accuracy": test["verdict_accuracy_on_detected"],
            "false_alerts_per_feeder_per_day": test["false_alerts_per_feeder_per_day"],
            "upstream_recall": rec(UPSTREAM), "upstream_verdict_accuracy": acc(UPSTREAM),
            "local_physical_recall": rec(LOCAL_PHYSICAL), "local_physical_verdict_accuracy": acc(LOCAL_PHYSICAL)}


def main() -> None:
    df = pd.DataFrame([row(n, h, run_one(n, h)) for n in NODES for h in HEADS])
    w = df.set_index(["node", "head"])
    checks = []
    for n in NODES:
        fa = w.loc[(n, "network"), "false_alerts_per_feeder_per_day"] - w.loc[(n, "none"), "false_alerts_per_feeder_per_day"]
        checks.append(f"- {n}: false alerts per feeder per day, network minus none = {fa:+.2f} "
                      f"({'PASS' if fa <= 0.05 else 'FAIL'}, limit +0.05)")
        for col in ("upstream_verdict_accuracy", "local_physical_verdict_accuracy"):
            a, b = w.loc[(n, "network"), col], w.loc[(n, "none"), col]
            ok = a is None or b is None or a >= b
            checks.append(f"- {n}: {col}: network {a} vs none {b} ({'PASS' if ok else 'FAIL'})")
    drops = [f"{n} ({w.loc[(n, 'none'), 'verdict_accuracy']} to {w.loc[(n, 'network'), 'verdict_accuracy']})"
             for n in NODES if w.loc[(n, "network"), "verdict_accuracy"] < w.loc[(n, "none"), "verdict_accuracy"]]
    if drops:
        checks += ["", "Overall verdict accuracy (all detected events) drops with the network witness, "
                       f"none to network, on {' and '.join(drops)}."]
    out = ROOT / "results/network/year_eval.md"
    out.write_text("\n".join(["# Full year, test months (Aug to Dec), three neighborhoods", "",
                              "Rebuild: `PYTHONPATH=src python scripts/network_year_eval.py`.", "",
                              md_table(df, index=False), "", "## Success criteria 2 and 3", "", *checks, ""]))
    df.to_csv(ROOT / "results/network/year_eval.csv", index=False)
    print(out.read_text())


if __name__ == "__main__":
    main()
