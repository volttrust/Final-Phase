"""V3/V4 verification for the bias/drift subtype change (step 3).

Run from repo root with PYTHONPATH=src:
    python scripts/verify_subtypes.py

1. self_test bias_voltage 11 V, 6 h on the five clean moments -> share named 'bias'.
2. drift_voltage injections (simulator rate_pct_per_day) on >=10 meters -> share 'drift'.
3. bias_voltage at 3 / 5 / 8 V on one moment -> report names.
4. M013 / EV0058 first-alert name.
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from volttrust import arena  # noqa: E402

MOMENTS = ["2025-05-05 00:00", "2025-06-11 12:00", "2025-07-23 00:00",
           "2025-08-09 12:00", "2025-09-23 00:00"]


def main():
    t0 = time.perf_counter()
    A = arena.load("data")

    # ---- 1. bias_voltage self_test on the five moments ---------------------
    print("== bias_voltage 11 V, 6 h ==")
    tot = {}
    for st in MOMENTS:
        _, df = arena.self_test(st, hours=6, attack="bias_voltage", size=11)
        det = df[df.detected == True]
        vc = det.subtype.value_counts().to_dict()
        for k, v in vc.items():
            tot[k] = tot.get(k, 0) + v
        print(f"  {st}: detected={len(det)} subtypes={vc}")
    n = sum(tot.values())
    print(f"  TOTAL named bias: {tot.get('bias', 0)}/{n}  {tot}")

    # ---- 2. drift_voltage on >=10 testable meters --------------------------
    # 0.5 %/day x 48 h stays under the detection limit, so use 1.0 %/day.
    # 2025-08-09 has a day-long collection gap (no meter testable for 24 h+);
    # 2025-10-14 has 23 testable homes over a 48 h span.
    print("== drift_voltage injections (rate 1.0 %/day, 48 h) ==")
    st = "2025-10-14 00:00"                       # test split
    reasons = arena.testable_meters(st, 48)
    ok = [m for m, r in reasons.items() if r == "ok"][:12]
    drift_res = []
    for m in ok:
        arena.reset()
        res = arena.inject(m, "drift_voltage", size=1.0, start=st, hours=48)
        own = [a for a in res["alerts"]
               if a["asset"] == m and a["rule"] == "voltage_offset"]
        drift_res.append((m, own[0]["subtype"] if own else "no_alert"))
        print(f"  {m}: {drift_res[-1][1]}")
    arena.reset()
    named = [s for _, s in drift_res if s != "no_alert"]
    print(f"  drift named 'drift': {named.count('drift')}/{len(named)} detected "
          f"({len(drift_res) - len(named)} no alert)")

    # ---- 3. bias_voltage at 3 / 5 / 8 V on one moment ----------------------
    print("== bias_voltage sizes on 2025-08-09 12:00 ==")
    reasons6 = arena.testable_meters("2025-08-09 12:00", 6)
    ok6 = [m for m, r in reasons6.items() if r == "ok"][:10]
    for size in (3, 5, 8):
        _, df = arena.self_test("2025-08-09 12:00", hours=6, attack="bias_voltage",
                                size=size, meters=ok6)
        det = df[df.detected == True]
        print(f"  size={size} V: detected={len(det)} subtypes={det.subtype.value_counts().to_dict()}")

    # ---- 4. M013 / EV0058 --------------------------------------------------
    print("== M013 (EV0058 drift_voltage, rate 0.369 %/day) ==")
    arena.reset()
    res = arena.inject("M013", "drift_voltage", size=0.3688,
                       start="2025-08-31 12:00", hours=96)
    own = [a for a in res["alerts"] if a["asset"] == "M013" and a["rule"] == "voltage_offset"]
    arena.reset()
    for a in own[:3]:
        print(f"  alert t_start={a['t_start']} subtype={a['subtype']} detected_at={a['detected_at']}")
    if not own:
        print("  no voltage_offset alert in 96 h probe")

    print(f"total {time.perf_counter() - t0:.0f}s")


if __name__ == "__main__":
    main()
