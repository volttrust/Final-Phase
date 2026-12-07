"""Do the three neighborhoods really share one MV line? Writes results/network/sim_check.md.

    PYTHONPATH=src python scripts/network_sim_check.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from mdtable import md_table

ROOT = Path(__file__).resolve().parents[1]
NODES = {"n1": ROOT / "data_net/n1", "n2": ROOT / "data_net/n2", "n3": ROOT / "data_net/n3"}
UPSTREAM = {"voltage_sag", "mv_undervoltage", "tap_swell", "frequency_excursion"}


def median_pu(d: Path) -> pd.Series:
    t = pd.read_parquet(d / "meters_true.parquet", columns=["timestamp", "meter_id", "voltage_v"])
    v = t[t.voltage_v > 50].groupby("timestamp").voltage_v.median()
    split = pd.read_parquet(d / "transformer.parquet", columns=["timestamp", "split"]).set_index("timestamp").split
    train = split.reindex(v.index) == "train"
    return v / v[train].median()


def yearly_kwh_no_pv(d: Path) -> float:
    src = "meters_true.parquet" if (d / "meters_true.parquet").exists() else "meters.parquet"
    t = pd.read_parquet(d / src, columns=["timestamp", "meter_id", "energy_import_kwh"])
    g = t.sort_values("timestamp").groupby("meter_id").energy_import_kwh
    kwh = g.last() - g.first()
    pv = pd.read_csv(d / "meters.csv").set_index("meter_id").has_pv
    return float(kwh[~pv.reindex(kwh.index).astype(bool)].median())


def main() -> None:
    ev = {k: pd.read_csv(d / "events.csv") for k, d in NODES.items()}
    up = {k: e[e.anomaly_type.isin(UPSTREAM)][["anomaly_type", "start", "end"]].reset_index(drop=True)
          for k, e in ev.items()}
    same_up = all(up[k].equals(up["n1"]) for k in up)
    loc = {k: set(zip(e.anomaly_type, e.start)) - set(zip(up[k].anomaly_type, up[k].start))
           for k, e in ev.items()}
    shared_local = len(loc["n1"] & loc["n2"]) + len(loc["n1"] & loc["n3"])
    v = pd.concat({k: median_pu(d) for k, d in NODES.items()}, axis=1).dropna()
    corr = v.corr().round(3)
    kwh = {k: round(yearly_kwh_no_pv(d)) for k, d in NODES.items()}
    kwh_phase1 = round(yearly_kwh_no_pv(ROOT / "data")) if (ROOT / "data/meters.parquet").exists() else "not measured"
    out = ROOT / "results/network/sim_check.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join([
        "# Network simulation check",
        "",
        "Rebuild: `PYTHONPATH=src python scripts/network_sim_check.py` after generating `data_net/`.",
        "",
        f"- Upstream events identical in all three neighborhoods: **{same_up}** ({len(up['n1'])} events)",
        f"- Local events shared between n1 and the others (should be 0): **{shared_local}**",
        "- Correlation of the 15-minute median per-unit voltage (true values):",
        "",
        md_table(corr),
        "",
        f"- Median yearly kWh, homes without solar, n1-n3 true readings: {kwh} (Phase 1 seed 42, reported readings: {kwh_phase1})",
        "",
    ]))
    print(out.read_text())


if __name__ == "__main__":
    main()
