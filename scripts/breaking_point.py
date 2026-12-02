"""Breaking point: how many colluding meters, and how big a lie, before VoltTrust stops seeing it.

    PYTHONPATH=src python scripts/breaking_point.py

For each head option (a real substation meter, none, the network witness), 1 to 8 colluders on the
largest phase of n1, three offsets and five clean test-month moments, the Arena injects coordinated
false voltage for 6 hours and arena.outcome classifies what VoltTrust did.
Writes results/network/breaking_point.csv and .md, and docs/img/breaking_point.png.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from mdtable import md_table  # noqa: E402

from volttrust import arena  # noqa: E402
from volttrust.detect.site import Site  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data_net/n1"
PEERS = (str(ROOT / "data_net/n2"), str(ROOT / "data_net/n3"))
HEADS = ("concentrator", "none", "network")
OFFSETS = (5.0, 11.0, 20.0)
HOURS = 6.0
N_MOMENTS = 5
N_CANDIDATES = 20
READ_SHARE = 0.95
COLORS = {"caught, falsified": "#2e7d32", "caught, misnamed": "#f9a825",
          "honest blamed": "#c62828", "invisible": "#9e9e9e"}


def site(head: str) -> Site:
    return Site(head_meter=head, peers=PEERS if head == "network" else ())


def pick_moments() -> tuple[list, int, int]:
    """First N_MOMENTS clean moments whose attack window has >= READ_SHARE finite voltage for every
    meter of the largest phase group under any of the three heads (a gap makes the attack a no-op)."""
    pool: set[str] = set()
    for head in HEADS:
        arena.load(DATA, site(head))
        pool |= set(arena.largest_phase_group()[:8])
    D = arena.load(DATA, Site())
    cols = [D.meters.index(m) for m in sorted(pool)]
    cands = arena.find_clean_moments(hours=HOURS, n=N_CANDIDATES, search=("2025-08-01", "2025-12-31"))
    kept = []
    for c in cands:
        s, e = arena._attack_span(c["start"], HOURS, D)
        if np.isfinite(D.m["voltage_v"][s:e, cols]).mean(axis=0).min() >= READ_SHARE:
            kept.append(c["start"])
        if len(kept) == N_MOMENTS:
            break
    return kept, len(cands), len(pool)


def main() -> None:
    moments, n_cands, n_pool = pick_moments()
    print(f"moments ({len(moments)} of {n_cands} candidates, {n_pool} pool meters): {[str(m) for m in moments]}")
    rows = []
    for head in HEADS:
        arena.load(DATA, site(head))
        group = arena.largest_phase_group()[:8]
        for k in range(1, len(group) + 1):
            liars = group[:k]
            for off in OFFSETS:
                for t in moments:
                    res = arena.inject(liars[0], "coordinated_fdi", size=off, start=t, hours=HOURS,
                                       colluders=liars)
                    rows.append({"head": head, "colluders": k, "group_size": len(group), "offset_v": off,
                                 "moment": str(t), "outcome": arena.outcome(res, liars),
                                 "alerts": len(res["alerts"])})
                    print(rows[-1])
    df = pd.DataFrame(rows)
    out = ROOT / "results/network"
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "breaking_point.csv", index=False)
    write_md(df, out / "breaking_point.md")
    plot(df, ROOT / "docs/img/breaking_point.png")


def majority(s: pd.Series) -> str:
    c = s.value_counts()
    return f"{c.index[0]} ({c.iloc[0]}/{len(s)})"


def write_md(df: pd.DataFrame, path: Path) -> None:
    lines = ["# Breaking point: coordinated false voltage on one phase of n1", "",
             f"Each cell: most frequent outcome over {df.moment.nunique()} clean test-month moments, 6-hour attack.",
             f"Moment rule: first {N_MOMENTS} of {N_CANDIDATES} clean candidates where every meter of the largest phase group (union over the three heads) has finite voltage on at least {READ_SHARE:.0%} of the attack intervals.",
             "Rebuild: `PYTHONPATH=src python scripts/breaking_point.py`.", ""]
    for head in HEADS:
        t = df[df["head"] == head].pivot_table(index="offset_v", columns="colluders", values="outcome",
                                            aggfunc=majority)
        lines += [f"## Head: {head}", "", md_table(t), ""]
    tot = df.groupby(["head", "outcome"]).size().unstack(fill_value=0)
    lines += ["## Runs per outcome", "", md_table(tot), ""]
    path.write_text("\n".join(lines))


def plot(df: pd.DataFrame, path: Path) -> None:
    order = list(COLORS)
    fig, axes = plt.subplots(1, len(HEADS), figsize=(13, 3.6), sharey=True)
    for ax, head in zip(axes, HEADS):
        t = df[df["head"] == head].groupby(["offset_v", "colluders"]).outcome.agg(lambda s: s.value_counts().index[0])
        grid = t.unstack().reindex(index=list(OFFSETS))
        codes = grid.apply(lambda col: col.map(order.index)).to_numpy(float)
        ax.imshow(codes, cmap=ListedColormap([COLORS[o] for o in order]), vmin=0, vmax=len(order) - 1,
                  aspect="auto", origin="lower")
        ax.set_xticks(range(grid.shape[1]), [str(c) for c in grid.columns])
        ax.set_yticks(range(len(OFFSETS)), [f"+{o:g} V" for o in OFFSETS])
        ax.set_xlabel("meters lying together")
        ax.set_title({"concentrator": "With a substation meter", "none": "No substation meter",
                      "network": "No meter, network witness"}[head])
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[o]) for o in order]
    fig.legend(handles, order, loc="lower center", ncol=4, frameon=False)
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)


if __name__ == "__main__":
    main()
