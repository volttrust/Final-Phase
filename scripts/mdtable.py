"""Markdown tables for the result files, without the optional tabulate package."""
from __future__ import annotations

import pandas as pd


def md_table(df: pd.DataFrame, index: bool = True) -> str:
    if index:
        df = df.reset_index()
    cols = [str(c) for c in df.columns]
    rows = [cols, ["---"] * len(cols)]
    rows += [["" if pd.isna(v) else str(v) for v in r] for r in df.itertuples(index=False)]
    return "\n".join("| " + " | ".join(r) + " |" for r in rows)
