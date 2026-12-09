"""Arena campaign: run every attack many times, so each detection rate comes with a 95% range.

    PYTHONPATH=src python scripts/arena_campaign.py --runs 200
    PYTHONPATH=src python scripts/arena_campaign.py --attacks replay stuck --runs 50

Each run injects one attack on one home at one clean test-month moment, at one of three sizes
(low, middle and high of the simulator's own range), and records what VoltTrust said
(arena.self_test). Runs are spread evenly over the moments and sizes.

Every row carries a code version: a hash of the detector, the Arena and the attack code. A rerun
skips every run already in the output with the same code version, so only new attacks, more runs
or changed code cost time; an interrupted run picks up where it stopped.

Writes results/arena_campaign.csv (one row per run, all code versions kept) and
results/arena_campaign_summary.csv (current code only: per attack, pooled and per size).
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TEST_MONTHS = ("2025-08-01", "2025-12-31")
CODE_FILES = ("src/volttrust/arena.py", "src/volttrust/sim/anomalies.py", "src/volttrust/sim/blind_attacks.py")
# low, middle and high of the range the simulator draws each attack's size from (sim/anomalies.py);
# an attack not listed has no size. theft_bypass / tamper_report: the share still metered or reported.
SIZES = {
    "bias_voltage": (2.0, 5.0, 8.0),
    "drift_voltage": (0.05, 0.2, 0.5),
    "drift_current": (0.05, 0.2, 0.5),
    "bias_ct_gain": (1.03, 1.08, 1.12),
    "noise_growth": (3.0, 6.0, 10.0),
    "clock_skew": (1, 2, 4),
    "theft_bypass": (0.7, 0.5, 0.3),
    "tamper_report": (0.7, 0.5, 0.3),
    "replay": (1, 3, 7),
    "coordinated_fdi": (8.0, 11.0, 14.0),
    "pv_inflated_report": (1.2, 1.35, 1.5),
}
KEY = ["code", "attack", "size", "hours", "moment", "meter"]
# A home is judged only if every reading of the attack span was collected. About 1 read in 10 is
# never collected, so past three days almost no home qualifies: longer attacks run 72 h, and spans
# over a day accept moments where fewer homes are clean (the rest are skipped, never counted).
MAX_HOURS = 72.0
# take days to show (Phase 1 needed 38 to 190 h for these): run at the longest fair span, not 6 h
SLOW_ATTACKS = {"theft_bypass", "bias_ct_gain", "noise_growth", "drift_current", "drift_voltage"}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% range of a rate seen k times in n runs (Wilson score interval)."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def sizes_for(attack: str, arena_like=None) -> tuple:
    if attack in SIZES:
        return SIZES[attack]
    extra = getattr(arena_like, "CAMPAIGN_SIZES", {})
    return tuple(extra.get(attack, (None,)))


def attackable_meters(arena_like, attack: str) -> set | None:
    """Meter ids an attack can change at all, or None for every home. An inverter attack changes the
    inverter's own reading, which only the homes that share it report."""
    if attack not in getattr(arena_like, "INVERTER_ATTACKS", ()):
        return None
    D = arena_like._require()
    return {D.meters[j] for j in np.flatnonzero(np.isfinite(D.m["pv_power_kw"]).any(0))}


def default_hours(arena_like, attack: str) -> float:
    hours = getattr(arena_like, "DEFAULT_HOURS", {}).get(attack)
    if hours is not None:
        return min(float(hours), MAX_HOURS)
    if attack in SLOW_ATTACKS:
        return MAX_HOURS
    return 24.0 if attack in arena_like.NEEDS_DAY_ATTACKS else 6.0


def code_version() -> str:
    from volttrust.provenance import detector_version
    h = hashlib.sha256(detector_version().encode())
    for rel in CODE_FILES:
        p = ROOT / rel
        h.update(rel.encode())
        h.update(p.read_bytes() if p.exists() else b"")
    return h.hexdigest()[:12]


def _key(code, attack, size, hours, moment, meter) -> tuple:
    size = "" if size is None or (isinstance(size, float) and np.isnan(size)) else f"{float(size):g}"
    return (str(code), str(attack), size, f"{float(hours):g}", str(moment), str(meter))


def _done(out: Path) -> set:
    if not out.exists():
        return set()
    df = pd.read_csv(out, usecols=KEY, dtype={"code": str, "moment": str, "meter": str})
    return {_key(*r) for r in df.itertuples(index=False)}


def _shares(runs: int, cells: int) -> list[int]:
    return [runs // cells + (1 if i < runs % cells else 0) for i in range(cells)]


def _append(out: Path, df: pd.DataFrame) -> None:
    """Add rows to the runs file; when the self-test's columns changed, rewrite it with both sets."""
    if not out.exists():
        df.to_csv(out, index=False)
        return
    header = list(pd.read_csv(out, nrows=0).columns)
    if list(df.columns) == header:
        df.to_csv(out, mode="a", header=False, index=False)
    else:
        pd.concat([pd.read_csv(out, dtype={"code": str}), df], ignore_index=True).to_csv(out, index=False)


def run_campaign(arena_like, attacks, runs: int, n_moments: int, out: Path, code: str,
                 search=TEST_MONTHS, hours: float | None = None) -> int:
    """Run what is missing from `out` for this code version; returns the number of new runs."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = _done(out)
    moments_by_hours: dict[float, list] = {}
    new = 0
    for attack in attacks:
        h = float(hours) if hours is not None else default_hours(arena_like, attack)
        if h not in moments_by_hours:
            found = arena_like.find_clean_moments(hours=h, n=n_moments, search=search,
                                                  min_testable_share=0.8 if h <= 24 else 0.4)
            moments_by_hours[h] = [pd.Timestamp(m["start"]) for m in found]
        cells = [(m, sz) for m in moments_by_hours[h] for sz in sizes_for(attack, arena_like)]
        for (moment, size), share in zip(cells, _shares(runs, len(cells))):
            can = attackable_meters(arena_like, attack)
            ok = sorted(m for m, why in arena_like.testable_meters(moment, h, attack, size).items()
                        if why == "ok" and (can is None or m in can))
            rng = np.random.default_rng(zlib.crc32(f"{attack}|{moment}|{size}".encode()))
            pick = sorted(rng.choice(ok, size=min(share, len(ok)), replace=False).tolist()) if ok else []
            todo = [m for m in pick if _key(code, attack, size, h, moment, m) not in done]
            if not todo:
                continue
            print(f"{attack} size={size} @ {moment}: {len(todo)} run(s)", flush=True)
            _, df = arena_like.self_test(moment, hours=h, attack=attack, size=size, meters=todo)
            df = df.drop(columns=["start"], errors="ignore")
            for i, (col, val) in enumerate([("code", code), ("attack", attack), ("size", size),
                                            ("hours", h), ("moment", str(moment))]):
                df.insert(i, col, val)
            _append(out, df)
            done |= {_key(code, attack, size, h, moment, m) for m in df.meter}
            new += len(df)
    return new


def _rates(g: pd.DataFrame) -> dict:
    detected = g.detected.astype(bool)
    phase_only = g.phase_only.astype(bool) & ~detected
    n, home, phase, right = len(g), int(detected.sum()), int(phase_only.sum()), int(g.judged_right.astype(bool).sum())
    # the home is among the 3 an energy-gap alert names to check (theft is never pinned on one home)
    suspect = int(g.get("in_suspects", pd.Series(False, index=g.index)).fillna(False).astype(bool).sum())
    out = {"runs": n, "found_home": home, "found_phase_only": phase, "missed": n - home - phase,
           "right_verdict": right, "in_suspects": suspect}
    for name, k in (("found_home", home), ("found_any", home + phase), ("right", right), ("in_suspects", suspect)):
        lo, hi = wilson(k, n)
        out |= {f"{name}_rate": k / n if n else np.nan, f"{name}_lo": lo, f"{name}_hi": hi}
    return out


def summarize(df: pd.DataFrame, code: str, hours: dict | None = None, homes: dict | None = None) -> pd.DataFrame:
    """Per attack (size 'all') and per attack and size, for one code version; untestable homes left out.
    hours: attack -> its current length; homes: attack -> the homes it can change. Runs outside either
    (from an older setting) are left out."""
    df = df[(df.code.astype(str) == str(code)) & df.reason_not_testable.isin(["ok", "missed"])]
    if hours:
        df = df[df.hours.astype(float) == df.attack.map(hours).fillna(df.hours).astype(float)]
    if homes:
        df = df[[homes.get(a) is None or m in homes[a] for a, m in zip(df.attack, df.meter)]]
    label = df["size"].map(lambda v: "none" if pd.isna(v) else f"{float(v):g}")
    rows = []
    for attack, g in df.groupby("attack", sort=True):
        rows.append({"attack": attack, "size": "all"} | _rates(g))
        for size, gs in g.groupby(label[g.index], sort=True):
            rows.append({"attack": attack, "size": size} | _rates(gs))
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    from volttrust import arena
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--attacks", nargs="*", default=None, help="default: every Arena attack")
    ap.add_argument("--runs", type=int, default=200, help="runs per attack")
    ap.add_argument("--moments", type=int, default=10, help="clean test-month moments per attack")
    ap.add_argument("--hours", type=float, default=None, help="attack length (default: per attack)")
    ap.add_argument("--out", default=str(ROOT / "results" / "arena_campaign.csv"))
    ap.add_argument("--summary", default=str(ROOT / "results" / "arena_campaign_summary.csv"))
    a = ap.parse_args(argv)

    attacks = [arena.ALIASES.get(x, x) for x in a.attacks] if a.attacks else sorted(arena.ATTACKS)
    unknown = sorted(set(attacks) - set(arena.ATTACKS))
    if unknown:
        ap.error(f"unknown attacks {unknown}; choose from {sorted(arena.ATTACKS)}")
    code = code_version()
    arena.load(a.data)
    new = run_campaign(arena, attacks, a.runs, a.moments, Path(a.out), code, hours=a.hours)
    lengths = {x: float(a.hours) if a.hours else default_hours(arena, x) for x in arena.ATTACKS}
    homes = {x: attackable_meters(arena, x) for x in arena.ATTACKS}
    s = summarize(pd.read_csv(a.out, dtype={"code": str}), code, lengths, homes)
    s.to_csv(a.summary, index=False)
    print(f"\ncode {code}: {new} new run(s); summary -> {a.summary}\n")
    pooled = s[(s["size"] == "all") & s.attack.isin(attacks)]
    for r in pooled.itertuples():
        print(f"{r.attack:24s} {r.runs:4d} runs  found on the home {r.found_home_rate:4.0%} "
              f"({r.found_home_lo:.0%}-{r.found_home_hi:.0%})  anywhere {r.found_any_rate:4.0%}  "
              f"right verdict {r.right_rate:4.0%}  among 3 to check {r.in_suspects_rate:4.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
