"""Arena clean-moment self-test driver.

    PYTHONPATH=src python scripts/arena_selftest.py --data data --seed-label 42 \
        --attack bias_voltage --size 11 --n-moments 5

Picks fair injection moments with arena.find_clean_moments, runs
arena.self_test on each, and writes one row per home per moment to
results/arena_selftest_<seed-label>.csv (or --out).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from volttrust import arena  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data")
    ap.add_argument("--seed-label", default="run",
                    help="label used in the output filename arena_selftest_<label>.csv")
    ap.add_argument("--attack", default="bias_voltage")
    ap.add_argument("--size", type=float, default=11.0)
    ap.add_argument("--hours", type=float, default=None,
                    help="attack duration; default 24h for attacks that need a full day "
                         f"({sorted(arena.NEEDS_DAY_ATTACKS)}), else 6h")
    ap.add_argument("--n-moments", type=int, default=5)
    ap.add_argument("--search", nargs=2, default=["2025-05-01", "2025-12-31"],
                    metavar=("START", "END"))
    ap.add_argument("--step-hours", type=float, default=None)
    ap.add_argument("--min-testable-share", type=float, default=0.8)
    ap.add_argument("--out", default=None,
                    help="output CSV path (default results/arena_selftest_<seed-label>.csv)")
    a = ap.parse_args(argv)

    attack = arena.ALIASES.get(a.attack, a.attack)
    hours = a.hours if a.hours is not None else (24.0 if attack in arena.NEEDS_DAY_ATTACKS else 6.0)

    arena.load(a.data)
    moments = arena.find_clean_moments(hours=hours, n=a.n_moments, search=tuple(a.search),
                                       step_hours=a.step_hours,
                                       min_testable_share=a.min_testable_share)
    if not moments:
        print("no clean moments found - check --search/--hours/--min-testable-share")
        return 1
    print(f"{len(moments)} clean moment(s):")
    for m in moments:
        print(f"  {m['start']}  split={m['split']}  testable={m['n_testable']}/48 "
              f"(collected={m['n_collected']}, running={m['n_running']})")

    out = Path(a.out) if a.out else Path("results") / f"arena_selftest_{a.seed_label}.csv"
    frames = []
    for m in moments:
        summary, df = arena.self_test(m["start"], hours=hours, attack=attack,
                                      size=a.size, csv_path=None)
        df.insert(0, "moment", str(m["start"]))
        frames.append(df)
        print(f"  -> {out.name} rows so far: {sum(len(f) for f in frames)}")

    all_df = pd.concat(frames, ignore_index=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    all_df.to_csv(out, index=False)
    print(f"\nwrote {out} ({len(all_df)} rows)")

    # aggregate summary across moments
    tested = all_df[~all_df.reason_not_testable.isin(["no_collected_readings", "alert_already_running"])]
    agg = {
        "attack": attack, "size": a.size, "hours": hours, "seed_label": a.seed_label,
        "moments": len(moments), "homes_per_moment": int(all_df.groupby("moment").size().median()),
        "tested": int(len(tested)),
        "judged_right": int(tested.judged_right.sum()),
        "judged_right_strict": int(tested.judged_right_strict.sum()),
        "detected_but_wrong_verdict": int((tested.detected & ~tested.judged_right).sum()),
        "missed": int((tested.reason_not_testable == "missed").sum()),
        "not_testable": {k: int(v) for k, v in all_df.reason_not_testable.value_counts().items()
                         if k in ("no_collected_readings", "alert_already_running")},
        "total_spill": int(tested.spill.sum()),
        "phase_level_only": int(tested.phase_only.sum()),
        "median_time_to_first_alert_h": float(tested.time_to_first_alert_h.median())
        if tested.time_to_first_alert_h.notna().any() else None,
    }
    print("\naggregate:")
    for k, v in agg.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
