"""
Stage 9: signals shared across products (seasonal, hierarchical).

Stage 3 already rejected subcategory and company totals as LightGBM features. This stage tests them as
small, explicit adjustments, which cannot extrapolate the way tree features did.

    online: momentum      last month x (subcategory units this month / its previous-3-month mean) ** 0.5, capped
    online: top-down      subcategory's last month split by each product's 3-month share
    online: blend         mean of last month and top-down
    online: days          (adopted: config FORECAST_ONLINE) last month x days in the target month / days in this month
    reseller: reconciled  product forecasts scaled half-way to a subcategory forecast from the reseller cycle
    reseller: season      + month of year as a feature

"production" here is the model before this stage: last month's online units unchanged.

Protocol: validation origins choose. A candidate is adopted only if it beats production with a 95% product
bootstrap CI below zero there; only then is it scored on test.

    python -m experiments.run_stage9_shared_signals
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from experiments.backtest import RESULTS_DIR, Folds
from models.backtesting import bootstrap_wape_diff, metrics, run_backtest
from models.demand_models import FEATURES, ChannelSplitGBM
from models.forecasting import load_panel


def _subcategory(rows: pd.DataFrame, values: pd.Series) -> pd.Series:
    return values.groupby(rows["subcategory"].fillna("none")).transform("sum")


def online(kind: str, rows: pd.DataFrame) -> np.ndarray:
    last = rows["o_lag0"].fillna(0).astype(float)
    if kind == "days":
        return (last * rows["target_month"].dt.days_in_month / rows["month"].dt.days_in_month).to_numpy()
    if kind == "momentum":
        before = rows[["o_lag1", "o_lag2", "o_lag3"]].fillna(0).mean(axis=1)
        ratio = (_subcategory(rows, last) + 1) / (_subcategory(rows, before) + 1)
        return (last * np.sqrt(ratio).clip(0.8, 1.25)).to_numpy()
    mean3 = rows["o_mean3"].fillna(0).astype(float)
    down = _subcategory(rows, last) * mean3 / _subcategory(rows, mean3).replace(0, np.nan)
    down = down.fillna(last)
    return (down if kind == "top-down" else (last + down) / 2).to_numpy()


def make(kind: str):
    def forecast(train: pd.DataFrame, rows: pd.DataFrame) -> np.ndarray:
        if kind == "season":
            return ChannelSplitGBM(features=FEATURES + ["t_moy"], online="naive").fit(train).predict(rows)
        parts = ChannelSplitGBM(online="naive").fit(train).predict_channels(rows)
        if kind == "production":
            return parts["total"].to_numpy()
        if kind == "reconciled":
            group = _subcategory(rows, parts["reseller"])
            cycle = _subcategory(rows, rows["r_cycle_mean"].fillna(parts["reseller"]))
            factor = np.where(group > 0, (group + cycle) / 2 / group.replace(0, np.nan), 1.0)
            return (parts["reseller"] * factor + parts["online"]).to_numpy()
        return parts["reseller"].to_numpy() + online(kind, rows)
    return forecast


CANDIDATES = {"production": "production", "online: momentum": "momentum", "online: top-down": "top-down",
              "online: blend": "blend", "online: days": "days", "reseller: reconciled": "reconciled",
              "reseller: season": "season"}


def main() -> pd.DataFrame:
    df = load_panel()
    folds = Folds.for_panel(df)
    pred = {name: run_backtest(df, make(kind), folds, "validation") for name, kind in CANDIDATES.items()}
    rows = []
    for name, p in pred.items():
        diff = bootstrap_wape_diff(p, pred["production"])
        rows.append({"split": "validation", "method": name, **metrics(p), **{k: diff[k] for k in ("diff", "ci_low", "ci_high")}})
    winners = [r for r in rows if r["method"] != "production" and r["ci_high"] < 0]
    if winners:
        best = min(winners, key=lambda r: r["WAPE"])["method"]
        base = run_backtest(df, make("production"), folds, "test")
        for name in ("production", best):
            p = run_backtest(df, make(CANDIDATES[name]), folds, "test")
            diff = bootstrap_wape_diff(p, base)
            rows.append({"split": "test", "method": name, **metrics(p), **{k: diff[k] for k in ("diff", "ci_low", "ci_high")}})
    print("Candidates that beat production on validation:", [r["method"] for r in winners] or "none")
    table = pd.DataFrame(rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(RESULTS_DIR / "stage9_shared_signals.csv", index=False)
    print(table[["split", "method", "WAPE", "bias", "diff", "ci_low", "ci_high"]].round(4).to_string(index=False))
    return table


if __name__ == "__main__":
    main()
