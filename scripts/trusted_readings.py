"""A3: trusted data stream. Suspect readings behind an automatic (T1/T2) decision are replaced by the
physics estimate; the error against the true readings is measured raw vs cleaned on Aug to Dec.

    python scripts/trusted_readings.py [--truth path/to/meters_true.parquet]

The true readings: data/meters_true.parquet if present, else --truth, else they are rebuilt with
the simulator from data/config.json into a temporary folder, and used only after checking that the
rebuilt meters.parquet is identical to data/meters.parquet. data/ is never written.

The guard factor K is chosen on May to Jul (validation); the test months are only measured.

Writes:
    results/trusted_readings.parquet       every reading; cleaned values, flagged / replaced / why
    results/trusted_readings_report.csv    MAE raw vs cleaned per channel, worse / better counts
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "escalation")]

import incidents as I  # noqa: E402
from explain import read_alerts, with_conformal  # noqa: E402
from router import Router  # noqa: E402
from volttrust.detect import clean as C  # noqa: E402
from volttrust.detect import features  # noqa: E402
from volttrust.detect.site import Site  # noqa: E402

RESULTS, DATA = ROOT / "results", ROOT / "data"
MEASURED = ("voltage_v", "current_a", "active_power_kw")      # the channels the report measures
K_GRID = (2.0, 3.0, 4.0, 5.0, 6.0)


def truth_arrays(D, path: Path | None) -> dict:
    """True values as (T, H) arrays in D's order."""
    if path is None and (DATA / "meters_true.parquet").exists():
        path = DATA / "meters_true.parquet"
    if path is None:
        from volttrust.sim.config import SimConfig
        from volttrust.sim.simulate import simulate, write
        with tempfile.TemporaryDirectory(prefix="volttrust_truth_") as tmp:   # removed afterwards
            tmp = Path(tmp)
            print("rebuilding the true readings with the simulator (data/config.json) ...")
            write(simulate(SimConfig.from_json(DATA / "config.json"), verbose=False), tmp)
            cols = ["timestamp", "meter_id", "voltage_v", "current_a", "active_power_kw"]
            if not pd.read_parquet(tmp / "meters.parquet", columns=cols).equals(
                    pd.read_parquet(DATA / "meters.parquet", columns=cols)):
                raise SystemExit("rebuilt meters.parquet differs from data/meters.parquet: refusing to use it")
            t = pd.read_parquet(tmp / "meters_true.parquet", columns=["timestamp", "meter_id", *MEASURED])
    else:
        t = pd.read_parquet(path, columns=["timestamp", "meter_id", *MEASURED])
    return {c: t.pivot(index="timestamp", columns="meter_id", values=c).loc[D.idx, D.meters].to_numpy(np.float64)
            for c in MEASURED}


def alerts_with_tiers(D) -> pd.DataFrame:
    al = with_conformal(read_alerts(RESULTS / "alerts.csv"), RESULTS / "conformal_sets.csv")
    al["start_idx"] = D.idx.get_indexer(al.t_start)
    al["end_idx"] = D.idx.get_indexer(al.t_end - pd.Timedelta(minutes=15)) + 1
    assert (al.start_idx >= 0).all() and (al.end_idx > al.start_idx).all()
    al["incident_id"] = I.group(al)
    now = [0.0]
    r = Router(ROOT / "escalation" / "policy.yaml", clock=lambda: now[0])
    n_feeder = pd.read_csv(DATA / "meters.csv").feeder.value_counts().to_dict()
    tiers = I.route_all(al, r, n_feeder, set_time=lambda s: now.__setitem__(0, s))
    assert r.verify_log()
    al["tier"] = al.incident_id.map(tiers)
    return al


def measure(D, raw: dict, cl: C.Cleaned, true: dict, rows: np.ndarray) -> list[dict]:
    out = []
    for c in MEASURED:
        r, k, t = raw[c][rows], cl.values[c][rows], true[c][rows]
        both = np.isfinite(r) & np.isfinite(t)                  # values the meter reported
        e_raw, e_cl = np.abs(r - t), np.abs(k - t)
        rep = cl.replaced[c][rows]
        changed = rep & both
        filled = rep & ~np.isfinite(r) & np.isfinite(t) & np.isfinite(k)
        tol = 1e-9
        mae_raw, mae_cl = float(e_raw[both].mean()), float(e_cl[both].mean())
        out.append({
            "channel": c, "values_reported": int(both.sum()),
            "mae_raw": mae_raw, "mae_cleaned": mae_cl,
            "error_cut_pct": round(100 * (1 - mae_cl / mae_raw), 2) if mae_raw else None,
            "values_replaced": int(changed.sum()),
            "replaced_better": int((changed & (e_cl < e_raw - tol)).sum()),
            "replaced_worse": int((changed & (e_cl > e_raw + tol)).sum()),
            "mae_raw_on_replaced": float(e_raw[changed].mean()) if changed.any() else None,
            "mae_cleaned_on_replaced": float(e_cl[changed].mean()) if changed.any() else None,
            "gaps_filled": int(filled.sum()),
            "mae_of_filled_gaps": float(e_cl[filled].mean()) if filled.any() else None,
            "flagged_values": int((cl.flagged[rows] & both).sum()),
        })
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--truth", default=None)
    a = ap.parse_args(argv)
    site = Site(**json.loads((RESULTS / "summary.json").read_text())["site"])
    D = features.load(DATA, site)
    R = features.residuals(D)
    al = alerts_with_tiers(D)
    true = truth_arrays(D, Path(a.truth) if a.truth else None)
    raw = {c: D.m[c] for c in MEASURED}
    val, test = D.split == "val", D.split == "test"

    # choose K on the validation months: lowest total relative error, fewest values made worse
    choice = []
    for k in K_GRID:
        m = measure(D, raw, C.clean(D, R, al, k), true, val)
        choice.append({"k": k, "score": sum(x["mae_cleaned"] / x["mae_raw"] for x in m),
                       "worse": sum(x["replaced_worse"] for x in m)})
    choice = pd.DataFrame(choice)
    k = float(choice.sort_values(["score", "worse", "k"], ascending=[True, True, False]).k.iloc[0])
    print(choice.to_string(index=False), f"\nK chosen on May to Jul: {k}")

    cl = C.clean(D, R, al, k)
    rows = []
    for name, sel in (("test", test), ("val", val)):
        rows += [{"months": name, "k": k, **x} for x in measure(D, raw, cl, true, sel)]
    rep = pd.DataFrame(rows)

    # T3 / T0 alerts must not be cleaned: no replaced value inside a window that only they cover
    col = {m: j for j, m in enumerate(D.meters)}
    auto, other = np.zeros((D.T, D.H), bool), np.zeros((D.T, D.H), bool)
    for x in al[al.asset.isin(col)].itertuples():
        (auto if x.tier in C.AUTO_TIERS and x.verdict == "data_quality" else other)[x.start_idx:x.end_idx, col[x.asset]] = True
    any_rep = np.zeros((D.T, D.H), bool)
    for c in C.CHANNELS:
        any_rep |= cl.replaced[c]
    checks = {"replaced_outside_automatic_data_alerts": int((any_rep & ~auto).sum()),
              "replaced_in_t3_or_t0_only_windows": int((any_rep & other & ~auto).sum()),
              "t3_alerts": int((al.tier == "T3").sum()), "t1_t2_data_alerts_cleaned":
              int((al.tier.isin(C.AUTO_TIERS) & (al.verdict == "data_quality") & al.asset.isin(col)).sum())}
    extra = pd.DataFrame([{"months": "all", "channel": "check", "metric": kk, "value": v} for kk, v in checks.items()])
    pd.concat([rep, extra], ignore_index=True).to_csv(RESULTS / "trusted_readings_report.csv", index=False)

    # the trusted stream: every reading, in the shape of data/meters.parquet, labels left out
    obs = pd.read_parquet(DATA / "meters.parquet", columns=["timestamp", "meter_id", "feeder", "phase", "power_factor",
                                                            "energy_import_kwh", "energy_export_kwh", "pv_power_kw"])
    ti = D.idx.get_indexer(obs.timestamp)
    mj = obs.meter_id.astype(str).map(col).to_numpy()
    for c in C.CHANNELS:
        obs[c] = cl.values[c][ti, mj].astype(np.float32)
    obs["flagged"] = cl.flagged[ti, mj]
    obs["replaced"] = pd.Series([",".join(c for c in C.CHANNELS if cl.replaced[c][t, j]) for t, j in zip(ti, mj)],
                                dtype="string").replace("", pd.NA)
    obs["why"] = pd.Series(cl.why[ti, mj], dtype="string").replace("", pd.NA)
    order = ["timestamp", "meter_id", "feeder", "phase", *C.CHANNELS, "power_factor", "energy_import_kwh",
             "energy_export_kwh", "pv_power_kw", "flagged", "replaced", "why"]
    obs[order].to_parquet(RESULTS / "trusted_readings.parquet", index=False, compression="zstd")

    t = rep[rep.months == "test"]
    print(t.drop(columns=["months"]).to_string(index=False))
    print(json.dumps(checks, indent=1))


if __name__ == "__main__":
    main()
