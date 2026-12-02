"""Choose the network witness threshold on the validation months (May to July) of n1.

    PYTHONPATH=src python scripts/tune_network_k.py

The smallest k whose validation false alerts per feeder per day stay within 0.02 of the
no-substation-meter run: the witness switches as early as it can without adding false alerts.
The test months are never looked at. Writes results/network/tune_k.md.
"""
from __future__ import annotations

import json
from pathlib import Path

from volttrust.detect import run

ROOT = Path(__file__).resolve().parents[1]
DATA, PEERS = "data_net/n1", ["data_net/n2", "data_net/n3"]
KS = (2.0, 3.0, 4.0, 5.0, 6.0, 8.0)
MARGIN = 0.02


def val_false_alerts(out: Path) -> float:
    return json.loads((out / "summary.json").read_text())["val"]["false_alerts_per_feeder_per_day"]


def main() -> None:
    base = ROOT / "results/network/tune/none"
    run.main(["--data", DATA, "--out", str(base), "--head-meter", "none"])
    fa_none = val_false_alerts(base)
    rows = []
    for k in KS:
        out = ROOT / f"results/network/tune/k{k:g}"
        run.main(["--data", DATA, "--out", str(out), "--head-meter", "network",
                  "--peers", *PEERS, "--network-k", str(k)])
        rows.append((k, val_false_alerts(out)))
    ok = [k for k, fa in rows if fa <= fa_none + MARGIN]
    chosen = min(ok) if ok else max(KS)
    lines = ["# Network witness threshold, validation months of n1", "",
             f"No substation meter: {fa_none} false alerts per feeder per day.", "",
             "| k | false alerts per feeder per day |", "|---|---|"]
    lines += [f"| {k:g} | {fa} |" for k, fa in rows]
    lines += ["", f"**Chosen k = {chosen:g}** (smallest within {MARGIN} of no meter)."]
    out = ROOT / "results/network/tune_k.md"
    out.write_text("\n".join(lines) + "\n")
    print(out.read_text())


if __name__ == "__main__":
    main()
