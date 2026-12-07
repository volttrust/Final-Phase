"""Rebuild every governance result (Role 3) in the right order, with one command.

    python scripts/rebuild_governance.py

Run it after the detector (python -m volttrust.detect.run) has written results/alerts.csv,
results/event_results.csv and results/fitted_models.json. Each step reads what the one before it
wrote, so the order matters:

    1. conformal_report.py   A4  "I don't know" sets      -> results/conformal_sets.csv, conformal_report.csv
    2. incidents_report.py   B1  incident grouping        -> results/incidents.csv, incidents_report.csv
    3. trusted_readings.py   A3  trusted data stream      -> results/trusted_readings.parquet, ..._report.csv
    4. operator_learning.py  B2  learning from operators  -> results/operator_learning_report.csv

Stops at the first step that fails.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = [
    ("A4", "conformal_report.py"),
    ("B1", "incidents_report.py"),
    ("A3", "trusted_readings.py"),
    ("B2", "operator_learning.py"),
]


def main() -> int:
    for task, script in STEPS:
        print(f"=== {task}: scripts/{script}", flush=True)
        t0 = time.perf_counter()
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT,
                              stdout=subprocess.DEVNULL)
        if done.returncode:
            print(f"!!! {task} failed (exit {done.returncode}); later steps not run", flush=True)
            return done.returncode
        print(f"    ok in {time.perf_counter() - t0:.0f} s", flush=True)
    print("all governance results rebuilt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
