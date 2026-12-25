"""
Stage 6: tighter forecast intervals.

Problem: the production 80% interval covers about 94% of test actuals. It is calibrated once on the six
validation origins, which contain the 2013 online launch.

Candidates (all split-conformal, no new dependency). Calibration rows for origin T are backtest
predictions of earlier origins whose actuals are known at T:

    fixed-ratio        production: actual / prediction ratios per volume group, six earlier origins, never updated
    rolling-ratio      the same, recalibrated at every origin on the latest six origins
    rolling-ratio-3    ... on the latest three origins
    rolling-scaled     |error| / (prediction + 1) ** 0.5 per side: width grows with the square root of volume
    rolling-scaled-3   ... on the latest three origins

Protocol
    choice   validation origins (2013-04 -> 2013-09), calibrated on origins before them
    test     test origins, reported for the choice and the production method only
    metrics  coverage, mean width, Winkler interval score (width plus a penalty for misses; lower is better)
    rule     lowest Winkler score among candidates that cover at least 78% on validation. It replaces
             production only if the 95% product-bootstrap CI of the score difference is below zero.

    python -m experiments.run_stage6_intervals
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from config.config import FORECAST_INTERVAL
from experiments.backtest import RESULTS_DIR, Folds
from models.backtesting import run_backtest
from models.demand_models import channel_split_forecaster
from models.forecasting import load_panel
from models.forecasting_legacy import apply_interval_groups, fit_interval_groups

ALPHA = 1 - (FORECAST_INTERVAL[1] - FORECAST_INTERVAL[0])
MIN_COVERAGE = 0.78
CANDIDATES = {"fixed-ratio": ("ratio", None), "rolling-ratio": ("ratio", 6), "rolling-ratio-3": ("ratio", 3),
              "rolling-scaled": ("scaled", 6), "rolling-scaled-3": ("scaled", 3)}


def scaled_bounds(cal: pd.DataFrame, rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Signed errors divided by sqrt(prediction + 1): conformal quantiles per side."""
    scale = np.sqrt(cal["prediction"] + 1)
    score = np.sort(((cal["actual"] - cal["prediction"]) / scale).to_numpy())
    n = len(score)
    low = score[max(int(np.floor(ALPHA / 2 * (n + 1))) - 1, 0)]
    high = score[min(int(np.ceil((1 - ALPHA / 2) * (n + 1))) - 1, n - 1)]
    size = np.sqrt(rows["prediction"].to_numpy() + 1)
    return (np.clip(rows["prediction"].to_numpy() + low * size, 0, None),
            np.clip(rows["prediction"].to_numpy() + high * size, 0, None))


def intervals(pred: pd.DataFrame, df: pd.DataFrame, origins: list, kind: str, window: int | None) -> pd.DataFrame:
    """Bounds for every prediction of `origins`, using only actuals known at each origin."""
    out, known_origins = [], sorted(pred["month"].unique())
    for origin in origins:
        reference = origins[0] if window is None else origin        # fixed: calibrated once, before the window
        earlier = [m for m in known_origins if m < reference]       # target month (m + 1) <= origin
        cal = pred[pred["month"].isin(earlier[-(window or 6):])]
        rows = pred[pred["month"] == origin].copy()
        if kind == "scaled":
            rows["lower"], rows["upper"] = scaled_bounds(cal, rows)
        else:
            levels = df.loc[df["month"] < cal["month"].min(), "mean6"]
            groups = fit_interval_groups(levels, cal["mean6"], cal["actual"], cal["prediction"])
            rows["lower"], rows["upper"] = apply_interval_groups(rows["prediction"], rows["mean6"], groups)
        out.append(rows)
    return pd.concat(out, ignore_index=True)


def winkler(p: pd.DataFrame) -> pd.Series:
    miss = (p["lower"] - p["actual"]).clip(lower=0) + (p["actual"] - p["upper"]).clip(lower=0)
    return (p["upper"] - p["lower"]) + 2 / ALPHA * miss


def summary(p: pd.DataFrame) -> dict:
    return {"coverage": float(((p["actual"] >= p["lower"]) & (p["actual"] <= p["upper"])).mean()),
            "mean_width": float((p["upper"] - p["lower"]).mean()), "winkler": float(winkler(p).mean())}


def bootstrap_diff(a: pd.DataFrame, b: pd.DataFrame, n: int = 1000, seed: int = 42) -> tuple[float, float, float]:
    """Product bootstrap of mean Winkler(a) - Winkler(b)."""
    per = pd.DataFrame({"productid": a["productid"], "d": winkler(a).to_numpy() - winkler(b).to_numpy()}) \
        .groupby("productid")["d"].agg(["sum", "size"])
    idx = np.random.default_rng(seed).integers(0, len(per), size=(n, len(per)))
    diff = per["sum"].to_numpy()[idx].sum(axis=1) / per["size"].to_numpy()[idx].sum(axis=1)
    return float(per["sum"].sum() / per["size"].sum()), *(float(v) for v in np.percentile(diff, [2.5, 97.5]))


def main() -> pd.DataFrame:
    df = load_panel()
    folds = Folds.for_panel(df)
    months = sorted(df.loc[df["target"].notna(), "month"].unique())
    first = months.index(folds.validation[0])
    inner = [pd.Timestamp(m) for m in months[first - 6:first]]
    everything = Folds(validation=inner + folds.validation, test=folds.test)
    pred = run_backtest(df, channel_split_forecaster(), everything, "all").merge(
        df[["month", "productid", "mean6"]], on=["month", "productid"])

    rows, val = [], {}
    for name, (kind, window) in CANDIDATES.items():
        val[name] = intervals(pred, df, folds.validation, kind, window)
        diff = bootstrap_diff(val[name], val["fixed-ratio"])
        rows.append({"split": "validation", "method": name, **summary(val[name]),
                     "winkler_vs_production": diff[0], "ci_low": diff[1], "ci_high": diff[2]})
    table = pd.DataFrame(rows)
    valid = table[table["coverage"] >= MIN_COVERAGE]
    choice = valid.loc[valid["winkler"].idxmin(), "method"] if len(valid) else "fixed-ratio"
    won = choice != "fixed-ratio" and table.set_index("method").loc[choice, "ci_high"] < 0
    print(f"Validation choice: {choice} (significantly better than production: {won})")

    production = intervals(pred, df, folds.test, *CANDIDATES["fixed-ratio"])
    for name in dict.fromkeys(["fixed-ratio", choice]):
        test = intervals(pred, df, folds.test, *CANDIDATES[name])
        diff = bootstrap_diff(test, production)
        rows.append({"split": "test", "method": name, **summary(test),
                     "winkler_vs_production": diff[0], "ci_low": diff[1], "ci_high": diff[2]})
    table = pd.DataFrame(rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(RESULTS_DIR / "stage6_intervals.csv", index=False)
    print(table.round(3).to_string(index=False))
    return table


if __name__ == "__main__":
    main()
