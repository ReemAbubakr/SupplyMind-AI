"""
Profile the processed datasets and write reports/data_profile.md.

    python -m scripts.profile_data            # report only
    python -m scripts.profile_data --verbose  # also print full describe()
"""

import argparse

import pandas as pd

from config.config import PROCESSED_DIR, REPORTS_DIR


def profile(df: pd.DataFrame) -> pd.DataFrame:
    """One row per column: type, nulls, distinct values, min/max."""
    rows = []
    for col in df.columns:
        s = df[col]
        numeric = pd.api.types.is_numeric_dtype(s)
        rows.append({
            "column": col,
            "dtype": str(s.dtype),
            "nulls": int(s.isna().sum()),
            "null_%": round(100 * s.isna().mean(), 1),
            "distinct": int(s.nunique()),
            "min": s.min() if numeric else "",
            "max": s.max() if numeric else "",
        })
    return pd.DataFrame(rows)


def main(verbose: bool = False):
    lines = ["# Data Profile", ""]
    for file in sorted(PROCESSED_DIR.glob("*.csv")):
        df = pd.read_csv(file)
        lines += [
            f"## {file.stem}",
            "",
            f"Rows: **{len(df):,}** · Columns: **{df.shape[1]}** · Duplicate rows: **{df.duplicated().sum()}**",
            "",
            profile(df).to_markdown(index=False),
            "",
        ]
        print(f"{file.name}: {len(df):,} rows, {df.shape[1]} columns, {int(df.isna().sum().sum())} nulls")
        if verbose:
            print(df.describe(include="all"))

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "data_profile.md").write_text("\n".join(lines), encoding="utf-8")
    print("Report: reports/data_profile.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", action="store_true")
    main(parser.parse_args().verbose)
