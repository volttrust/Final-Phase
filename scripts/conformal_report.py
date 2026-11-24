"""A4: the "I don't know" verdict. Split conformal fitted on May to Jul, reported on Aug to Dec.

    python scripts/conformal_report.py

Reads results/alerts.csv, results/event_results.csv, results/fitted_models.json and the split of
each timestamp from data/meters.parquet (read only). Writes:
    results/conformal_sets.csv     alert_id, prediction_set, uncertain   (read by the dashboard)
    results/conformal_table.json   the fitted thresholds
    results/conformal_report.csv   the numbers, one row per metric
results/alerts.csv is not changed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "escalation")]

from volttrust.detect import calibrate  # noqa: E402
from explain import read_alerts  # noqa: E402
from router import Event, Router  # noqa: E402

RESULTS, DATA = ROOT / "results", ROOT / "data"
PERSON = ("T3", "T4")


def load():
    al = read_alerts(RESULTS / "alerts.csv")
    res = pd.read_csv(RESULTS / "event_results.csv")
    cal = json.loads((RESULTS / "fitted_models.json").read_text())["confidence_by_rule"]
    ts = pd.read_parquet(DATA / "meters.parquet", columns=["timestamp", "split"]).drop_duplicates("timestamp")
    ts = ts.sort_values("timestamp")
    idx = pd.DatetimeIndex(ts.timestamp)
    split = ts.split.astype(str).to_numpy()
    al["start_idx"] = idx.get_indexer(al.t_start)
    assert (al.start_idx >= 0).all(), "alert start not on the data's time grid"
    return al, res, cal, split


def route_all(al: pd.DataFrame, n_feeder: dict, with_conformal: bool) -> pd.Series:
    """The tier each alert gets, built the way the dashboard builds it (clock = when it was detected)."""
    now = [0.0]
    r = Router(ROOT / "escalation" / "policy.yaml", clock=lambda: now[0])
    tiers = []
    for _, a in al.iterrows():
        now[0] = a.detected_at.timestamp()
        rec = {"event_id": a.alert_id, "verdict": a.verdict, "subtype": a.subtype,
               "confidence": float(a.confidence), "assets": [a.asset],
               "evidence": {"neighbors_affected": float(a.neighbors_affected), "gap_kw": a.get("gap_kw")}}
        if with_conformal:
            rec["uncertain"], rec["prediction_set"] = bool(a.uncertain), list(a.prediction_set)
        tiers.append(r.route(Event.from_verdict(rec, meters_on_feeder=int(n_feeder.get(a.feeder, 50)))).tier)
    return pd.Series(tiers, index=al.index)


def main():
    al, res, cal, split = load()
    conf = calibrate.fit_conformal(al, res, split, cal, window="val")
    al = calibrate.apply_conformal(al, cal, conf)

    rep = {"test": calibrate.conformal_report(al, res, split, ("test",)),
           "val": calibrate.conformal_report(al, res, split, ("val",))}
    # for comparison only: one threshold for all rules (plain split conformal)
    one = calibrate.fit_conformal(al, res, split, cal, window="val", min_group=10 ** 9)
    r1 = calibrate.conformal_report(calibrate.apply_conformal(al, cal, one), res, split, ("test",))
    rep["test_one_threshold"] = {k: r1[k] for k in ("coverage", "share_uncertain", "accuracy_not_uncertain")}

    n_feeder = pd.read_csv(DATA / "meters.csv").feeder.value_counts().to_dict()
    before, after = route_all(al, n_feeder, False), route_all(al, n_feeder, True)
    sp = pd.Series(split[al.start_idx.to_numpy()], index=al.index)
    for name, sel in (("all_year", sp.notna()), ("test", sp == "test")):
        b, a = before[sel].isin(PERSON), after[sel].isin(PERSON)
        rep.setdefault(name, {}).update({
            "alerts_routed": int(sel.sum()),
            "to_person_before": int(b.sum()), "to_person_after": int(a.sum()),
            "share_to_person_before": round(float(b.mean()), 3), "share_to_person_after": round(float(a.mean()), 3),
            "newly_to_person": int((a & ~b).sum())})

    # which rules the uncertain test alerts come from
    t = al[sp == "test"]
    by_rule = (t.assign(ok=calibrate.correct(t, res))
               .groupby("rule").agg(alerts=("ok", "size"), uncertain=("uncertain", "sum"), right=("ok", "mean"))
               .round(3).reset_index())
    by_rule = by_rule[by_rule.uncertain > 0].sort_values("uncertain", ascending=False)

    rows = [{"months": m, "metric": k, "value": v} for m, d in rep.items() for k, v in d.items()]
    rows += [{"months": "test", "metric": f"uncertain_by_rule:{r.rule}",
              "value": f"{int(r.uncertain)} of {int(r.alerts)} (rule right {r.right:.3f})"} for r in by_rule.itertuples()]
    pd.DataFrame(rows).to_csv(RESULTS / "conformal_report.csv", index=False)
    al[["alert_id", "prediction_set", "uncertain"]].assign(
        prediction_set=lambda x: x.prediction_set.map(";".join)).to_csv(RESULTS / "conformal_sets.csv", index=False)
    (RESULTS / "conformal_table.json").write_text(json.dumps(conf, indent=1, default=float))
    print(json.dumps({**rep, "thresholds": conf["thresholds"]}, indent=1, default=float))
    print(by_rule.to_string(index=False))


if __name__ == "__main__":
    main()
