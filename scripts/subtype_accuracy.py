"""Score voltage_offset bias/drift subtypes against the true events (full year).

For every voltage_offset alert that overlaps a true bias_voltage / drift_voltage
event (same matching window as evaluate.match: alert start within
[event_start - TOL, event_end + TOL)), the alert's subtype must equal the event
type. Reports per-alert and first-alert-per-event accuracy, plus a per-alert
detail table with --details.

    PYTHONPATH=src python scripts/subtype_accuracy.py --data data --label current
    python scripts/subtype_accuracy.py --src <other>/src --data data --label main

--src imports volttrust from another tree (e.g. a git worktree of main) so the
same script scores any version of the detector. --out writes the alerts CSV
(give it a temp path; results/ is for stored metrics only).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TOL = 4  # intervals, same as evaluate.match
TYPES = {"bias_voltage": "bias", "drift_voltage": "drift"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data")
    ap.add_argument("--src", default=None,
                    help="path to a src/ dir to import volttrust from (default: this repo's)")
    ap.add_argument("--label", default="current")
    ap.add_argument("--out", default=None, help="write the full alerts CSV here")
    ap.add_argument("--details", action="store_true",
                    help="print one line per scored alert")
    a = ap.parse_args(argv)

    if a.src:
        sys.path.insert(0, str(Path(a.src).resolve()))
    from volttrust.detect import detectors, features          # noqa: E402
    from volttrust.detect.site import Site                  # noqa: E402

    D = features.load(a.data, Site())
    R = features.residuals(D)
    det = detectors.detect(D, R, detectors.Params(), use_iforest=False)
    al = det.alerts
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        al.to_csv(a.out, index=False)

    ev = pd.read_csv(Path(a.data) / "events.csv")
    ev = ev[ev.anomaly_type.isin(TYPES)]
    ev["s"] = D.idx.searchsorted(pd.to_datetime(ev.start))
    ev["e"] = ev.s + ev.duration_intervals

    off = al[(al.rule == "voltage_offset") & al.asset.isin(D.meters)].copy()
    rows = []
    for e in ev.itertuples():
        meters = set(filter(None, str(e.meters).split(";")))
        hits = off[(off.asset.isin(meters))
                   & (off.start_idx < e.e + TOL) & (off.start_idx >= e.s - TOL)]
        hits = hits.sort_values("start_idx")
        for k, r in enumerate(hits.itertuples()):
            rows.append({"event_id": e.event_id, "true": TYPES[e.anomaly_type],
                         "asset": r.asset, "alert_id": r.alert_id, "ordinal": k,
                         "is_first": k == 0, "subtype": r.subtype,
                         "start_idx": int(r.start_idx), "end_idx": int(r.end_idx),
                         "detected_idx": int(getattr(r, "detected_idx", -1)),
                         "correct": r.subtype == TYPES[e.anomaly_type]})
    sc = pd.DataFrame(rows)

    print(f"== {a.label} ({a.data}, no-iforest) ==")
    if not len(sc):
        print("  no voltage_offset alerts overlap bias/drift events")
        return
    for true in ("bias", "drift"):
        g = sc[sc.true == true]
        print(f"  {true:5s}: named correctly {int(g.correct.sum())}/{len(g)}"
              + (f"   first-alert-per-event {int(g[g.is_first].correct.sum())}/{int(g.is_first.sum())}"
                 if len(g) else ""))
    first = sc[sc.is_first]
    print(f"  first alerts: {int(first.correct.sum())}/{len(first)} correct")
    print(f"  subtype counts: {sc.subtype.value_counts().to_dict()}")
    if a.details:
        cols = ["event_id", "true", "asset", "alert_id", "ordinal", "is_first",
                "subtype", "start_idx", "end_idx", "detected_idx", "correct"]
        print(sc[cols].to_string(index=False))
    # also dump per-event event span for diagnosis
    if a.details:
        print("\nevents:")
        for e in ev.itertuples():
            print(f"  {e.event_id} {e.anomaly_type} {e.split} "
                  f"s={int(e.s)} e={int(e.e)} meters={str(e.meters)[:40]}")


if __name__ == "__main__":
    main()
