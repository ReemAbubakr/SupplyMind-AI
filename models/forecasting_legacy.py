"""
Phase 6 — Demand Forecasting, version 1 (kept as the legacy baseline; the pipeline uses models/forecasting.py)

Predict next month's demand for every product.

Evaluation protocol: walk-forward (expanding window)
    For every month m in the validation/test period the model is
    re-trained on all rows whose month is before m, then predicts the
    rows of month m. This mirrors production use (retrain monthly) and
    lets the model adapt to the mid-2024 regime change in AdventureWorks.

Recency weighting: training rows are weighted 0.5 ** (age / half-life),
age in months (FORECAST_RECENCY_HALF_LIFE, default 12), so recent months
count more and the model catches up faster after a demand shift.

Candidates:
    HGB-Poisson         gradient boosting with Poisson loss on demand
    HGB-Poisson-Scaled  same, but predicts demand / recent level
                        (scale-free: robust when a product's volume shifts)
    RF-Scaled           random forest on the scale-free target
    Ensemble            mean of HGB-Poisson and HGB-Poisson-Scaled

The model is chosen on the VALIDATION period only. The test period is
used once, to report the final score next to the Day 2 baselines.

Prediction intervals: split-conformal, multiplicative. The ratio
(actual + 1) / (forecast + 1) is measured on the selected model's
validation predictions; its 10th/90th percentiles scale every forecast
into an 80% interval. Intervals are therefore always centred on the
forecast, wider for volatile volumes, and calibrated without touching
the test set (test coverage is reported as a check).

The ratios are calibrated separately per recent-volume group (Mondrian
conformal): small products are relatively more volatile than large ones,
and one global factor over-protected large products while under-
protecting small ones. As many groups are used (up to 4) as keep at least
100 validation rows each, so finer groups appear as the data grows. On
AdventureWorks (2 groups) the inventory safety buffers built from these
intervals keep the same backtested service level with 11% less stock value.

Outputs
    outputs/forecasting/model_comparison.csv
    outputs/forecasting/test_predictions.csv
    outputs/forecasting/demand_forecast.csv    next-month forecast per product
    outputs/forecasting/metrics.json
    reports/forecasting_results.md
    artifacts/demand_forecaster.pkl

    python -m models.forecasting_legacy
"""

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin, clone
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from threadpoolctl import threadpool_limits

from config.config import FEATURE_DIR, FORECAST_INTERVAL, FORECAST_RECENCY_HALF_LIFE, RANDOM_STATE
from models.utils import (
    df_to_markdown,
    regression_metrics,
    save_metrics,
    save_model,
    save_output,
    write_report,
)
from scripts.forecasting.evaluate_baselines import BASELINES, create_predictions

DATASET_PATH = FEATURE_DIR / "demand" / "forecasting_dataset.csv"
INFERENCE_PATH = FEATURE_DIR / "demand" / "forecast_inference.csv"

TARGET = "target_next_month_demand"
LEVEL = "demand_mean_6_incl"

BASE_FEATURES = [
    "quantity_sold", "sales", "orders",
    "demand_lag_1", "demand_lag_2", "demand_lag_3", "demand_lag_6",
    "demand_rolling_mean_3", "demand_rolling_mean_6",
    "demand_rolling_std_3", "demand_rolling_std_6",
    "demand_mean_3_incl", "demand_mean_6_incl", "demand_expanding_mean",
    "months_since_first_sale", "demand_trend_3",
    "month_sin", "month_cos", "quarter",
    "log_listprice", "standardcost", "daystomanufacture", "category_code",
]

# Demand columns divided by the recent level -> scale-free versions
RATIO_SOURCES = [
    "quantity_sold", "demand_lag_1", "demand_lag_2", "demand_lag_3",
    "demand_lag_6", "demand_mean_3_incl", "demand_rolling_std_6",
]
RATIO_FEATURES = [f"ratio_{c}" for c in RATIO_SOURCES]
FEATURES = BASE_FEATURES + RATIO_FEATURES


def add_ratio_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    level = df[LEVEL] + 1
    for col in RATIO_SOURCES:
        df[f"ratio_{col}"] = df[col] / level
    return df


# ============================================================
# Model wrappers
# ============================================================

def hgb(loss="poisson", **kwargs):
    params = dict(loss=loss, learning_rate=0.03, max_leaf_nodes=15, max_iter=300,
                  min_samples_leaf=20, random_state=RANDOM_STATE)
    params.update(kwargs)
    return HistGradientBoostingRegressor(**params)


class ScaledTargetRegressor(BaseEstimator, RegressorMixin):
    """Fit `estimator` on y / (level + 1) and rescale predictions back."""

    def __init__(self, estimator, level_column=LEVEL):
        self.estimator = estimator
        self.level_column = level_column

    def fit(self, X, y, sample_weight=None):
        level = X[self.level_column].to_numpy() + 1
        self.estimator_ = clone(self.estimator).fit(X, np.asarray(y) / level, sample_weight=sample_weight)
        return self

    def predict(self, X):
        return self.estimator_.predict(X) * (X[self.level_column].to_numpy() + 1)


class AverageEnsemble(BaseEstimator, RegressorMixin):
    """Unweighted mean of several regressors."""

    def __init__(self, estimators):
        self.estimators = estimators

    def fit(self, X, y, sample_weight=None):
        self.estimators_ = [clone(e).fit(X, y, sample_weight=sample_weight) for e in self.estimators]
        return self

    def predict(self, X):
        return np.mean([e.predict(X) for e in self.estimators_], axis=0)


def candidate_models() -> dict:
    return {
        "HGB-Poisson": hgb(),
        "HGB-Poisson-Scaled": ScaledTargetRegressor(hgb()),
        "RF-Scaled": ScaledTargetRegressor(
            RandomForestRegressor(n_estimators=300, min_samples_leaf=10, random_state=RANDOM_STATE, n_jobs=-1)
        ),
        "Ensemble": AverageEnsemble([hgb(), ScaledTargetRegressor(hgb())]),
    }


# ============================================================
# Walk-forward evaluation
# ============================================================

def recency_weights(months: pd.Series, half_life=FORECAST_RECENCY_HALF_LIFE):
    """0.5 ** (months before the newest training month / half_life); None if disabled."""
    if not half_life:
        return None
    months = pd.to_datetime(months)
    newest = months.max()
    age = (newest.year - months.dt.year) * 12 + (newest.month - months.dt.month)
    return (0.5 ** (age / half_life)).to_numpy()


def fit_model(model, rows: pd.DataFrame):
    """Fit a fresh copy of `model` on `rows`, recency-weighted."""
    # The training sets are small (a few thousand rows): OpenMP threads cost
    # more than they save for weighted gradient boosting (measured 3x slower
    # with 4 threads than with 1), so fit single-threaded.
    with threadpool_limits(limits=1, user_api="openmp"):
        return clone(model).fit(rows[FEATURES], rows[TARGET], sample_weight=recency_weights(rows["month"]))


def walk_forward(model, df: pd.DataFrame, split: str) -> pd.Series:
    """Predict every row of `split`, retraining before each month."""
    evaluation = df[df["split"] == split]
    predictions = pd.Series(index=evaluation.index, dtype=float)

    for month in sorted(evaluation["month"].unique()):
        # Rows with month < m have targets <= m, i.e. known at month m.
        train = df[df["month"] < month]
        current = evaluation[evaluation["month"] == month]
        fitted = fit_model(model, train)
        predictions[current.index] = fitted.predict(current[FEATURES])

    return predictions.clip(lower=0)


def load_dataset() -> pd.DataFrame:
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"{DATASET_PATH} not found. Run scripts.forecasting.build_forecasting_dataset.")
    df = pd.read_csv(DATASET_PATH, parse_dates=["month"])
    return add_ratio_features(create_predictions(df))


def compare_models(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    rows, predictions = [], {"validation": {}, "test": {}}

    for split in ["validation", "test"]:
        actual = df.loc[df["split"] == split, TARGET]
        for name, column in BASELINES.items():
            preds = df.loc[actual.index, column]
            rows.append({"model": name, "type": "baseline", "split": split, **regression_metrics(actual, preds)})

    for name, model in candidate_models().items():
        for split in ["validation", "test"]:
            print(f"  walk-forward {name:20s} on {split}")
            preds = walk_forward(model, df, split)
            actual = df.loc[preds.index, TARGET]
            rows.append({"model": name, "type": "ml", "split": split, **regression_metrics(actual, preds)})
            predictions[split][name] = preds

    return pd.DataFrame(rows), predictions


# ============================================================
# Prediction intervals (split-conformal, multiplicative)
# ============================================================

def fit_interval(actual: pd.Series, predicted: pd.Series) -> tuple[float, float]:
    """Quantiles of (actual+1)/(pred+1) on calibration (validation) predictions."""
    ratio = (actual + 1) / (predicted + 1)
    low, high = FORECAST_INTERVAL
    return float(ratio.quantile(low)), float(ratio.quantile(high))


def apply_interval(predicted, factors: tuple[float, float]):
    lower = np.clip((np.asarray(predicted) + 1) * factors[0] - 1, 0, None)
    upper = np.clip((np.asarray(predicted) + 1) * factors[1] - 1, 0, None)
    return np.minimum(lower, predicted), np.maximum(upper, predicted)


MIN_CALIBRATION_ROWS = 100
MAX_INTERVAL_GROUPS = 4


def fit_interval_groups(train_levels, levels, actual, predicted) -> dict:
    """
    Interval factors per recent-volume group (Mondrian conformal). Group
    boundaries are quantiles of the training rows' level; uses the most
    groups (up to MAX_INTERVAL_GROUPS) that keep MIN_CALIBRATION_ROWS
    calibration rows in every group.
    """
    actual, predicted = pd.Series(np.asarray(actual, float)), pd.Series(np.asarray(predicted, float))
    for n in range(MAX_INTERVAL_GROUPS, 0, -1):
        edges = np.quantile(train_levels, np.linspace(0, 1, n + 1)[1:-1])
        groups = np.searchsorted(edges, levels, side="right")
        if n == 1 or np.bincount(groups, minlength=n).min() >= MIN_CALIBRATION_ROWS:
            factors = [fit_interval(actual[groups == g], predicted[groups == g]) for g in range(n)]
            return {"edges": [float(e) for e in edges], "factors": factors}


def apply_interval_groups(predicted, levels, calibration: dict):
    predicted = np.asarray(predicted, float)
    groups = np.searchsorted(calibration["edges"], levels, side="right")
    lower, upper = np.zeros_like(predicted), np.zeros_like(predicted)
    for g, factors in enumerate(calibration["factors"]):
        rows = groups == g
        lower[rows], upper[rows] = apply_interval(predicted[rows], factors)
    return lower, upper


def confidence_score(rows: pd.DataFrame) -> np.ndarray:
    """
    Heuristic 0-1 score from the product's own demand stability:
    1 / (1 + coefficient of variation of the last 6 months).
    Steady sellers score high; erratic or near-zero sellers score low.
    """
    cv = rows["demand_rolling_std_6"] / (rows["demand_mean_6_incl"] + 1)
    return np.clip(1 / (1 + cv), 0, 1).round(3).to_numpy()


# ============================================================
# Main
# ============================================================

def main():
    print("=" * 70)
    print("SUPPLYMIND-AI — DEMAND FORECASTING MODELS")
    print("=" * 70)

    df = load_dataset()
    print(f"Rows: {len(df):,} | products: {df['productid'].nunique()} | "
          f"{df['month'].min().date()} -> {df['month'].max().date()}")

    comparison, predictions = compare_models(df)
    test_predictions = predictions["test"]
    save_output(comparison, "forecasting", "model_comparison.csv")

    validation = comparison[(comparison["split"] == "validation") & (comparison["type"] == "ml")]
    best_name = validation.sort_values("WAPE").iloc[0]["model"]
    print(f"\nSelected on validation WAPE: {best_name}")

    test_scores = comparison[comparison["split"] == "test"].set_index("model")
    naive_wape = test_scores.loc["Naive", "WAPE"]
    best_wape = test_scores.loc[best_name, "WAPE"]
    improvement = (naive_wape - best_wape) / naive_wape

    # --- test predictions for the dashboard --------------------------------
    test = df[df["split"] == "test"]
    test_out = test[["month", "productid", TARGET, "prediction_naive"]].copy()
    test_out["forecast_month"] = test_out["month"] + pd.offsets.MonthBegin(1)
    test_out["prediction_model"] = test_predictions[best_name]
    test_out = test_out.rename(columns={TARGET: "actual"})

    validation_rows = df[df["split"] == "validation"]
    calibration = fit_interval_groups(df.loc[df["split"] == "train", LEVEL], validation_rows[LEVEL],
                                      validation_rows[TARGET], predictions["validation"][best_name])
    test_lower, test_upper = apply_interval_groups(test_out["prediction_model"], test[LEVEL], calibration)
    test_out["lower_bound"], test_out["upper_bound"] = test_lower, test_upper
    save_output(test_out, "forecasting", "test_predictions.csv")
    coverage = float(((test_out["actual"] >= test_lower) & (test_out["actual"] <= test_upper)).mean())
    low, high = FORECAST_INTERVAL
    factors_text = "; ".join(f"x{lo:.2f}-x{hi:.2f}" for lo, hi in calibration["factors"])
    print(f"Interval factors by volume group ({factors_text}); "
          f"{int((high - low) * 100)}% interval coverage on test: {coverage:.1%}")

    # --- feature importance (last walk-forward fold of the level model) -----
    last_month = test["month"].max()
    fold_model = fit_model(hgb(), df[df["month"] < last_month])
    fold_rows = test[test["month"] == last_month]
    importance = permutation_importance(
        fold_model, fold_rows[FEATURES], fold_rows[TARGET],
        scoring="neg_mean_absolute_error", n_repeats=5, random_state=RANDOM_STATE,
    )
    importance_df = (
        pd.DataFrame({"feature": FEATURES, "importance_mae": importance.importances_mean})
        .sort_values("importance_mae", ascending=False)
    )
    save_output(importance_df, "forecasting", "feature_importance.csv")

    # --- final model on all labelled data -> real next-month forecast -------
    final_model = fit_model(candidate_models()[best_name], df)
    save_model(final_model, "demand_forecaster",
               {"model": best_name, "features": FEATURES, "test_wape": best_wape, "interval_groups": calibration,
                "recency_half_life_months": FORECAST_RECENCY_HALF_LIFE})

    inference = add_ratio_features(pd.read_csv(INFERENCE_PATH, parse_dates=["month"]))
    forecast = inference[["productid", "month", "quantity_sold"]].rename(
        columns={"month": "as_of_month", "quantity_sold": "last_month_demand"})
    forecast["forecast_month"] = inference["month"] + pd.offsets.MonthBegin(1)
    forecast["forecast_quantity"] = final_model.predict(inference[FEATURES]).clip(min=0)
    forecast["lower_bound"], forecast["upper_bound"] = apply_interval_groups(
        forecast["forecast_quantity"], inference[LEVEL], calibration)
    forecast["confidence_score"] = confidence_score(inference)
    forecast["model"] = best_name
    forecast = forecast.round({"forecast_quantity": 1, "lower_bound": 1, "upper_bound": 1})
    save_output(forecast, "forecasting", "demand_forecast.csv")

    metrics = {
        "selected_model": best_name,
        "selection": "lowest validation WAPE (walk-forward)",
        "recency_half_life_months": FORECAST_RECENCY_HALF_LIFE,
        "test": test_scores.loc[best_name, ["MAE", "RMSE", "R2", "WAPE"]].to_dict(),
        "naive_test": test_scores.loc["Naive", ["MAE", "RMSE", "R2", "WAPE"]].to_dict(),
        "wape_improvement_vs_naive": improvement,
        "interval": list(FORECAST_INTERVAL),
        "interval_coverage_test": coverage,
        "interval_groups": calibration,
        "test_period": [str(test["month"].min().date()), str(test["month"].max().date())],
        "forecast_month": str(forecast["forecast_month"].max().date()),
        "products_forecast": int(len(forecast)),
    }
    save_metrics("forecasting", metrics)

    # --- report --------------------------------------------------------------
    table = comparison.pivot_table(index=["model", "type"], columns="split", values=["WAPE", "MAE"]).reset_index()
    table.columns = [" ".join(c).strip() if isinstance(c, tuple) else c for c in table.columns]
    table = table.sort_values("WAPE validation")
    write_report("forecasting_results.md", [
        "# Demand Forecasting Results",
        "",
        "Target: next-month units per product. Protocol: walk-forward (retrain every month), "
        + (f"training rows recency-weighted (half-life {FORECAST_RECENCY_HALF_LIFE} months)."
           if FORECAST_RECENCY_HALF_LIFE else "unweighted training."),
        f"Test months (feature month t): {metrics['test_period'][0]} → {metrics['test_period'][1]}, "
        f"{len(test):,} product-months.",
        "",
        f"**Selected model: {best_name}** (chosen on validation WAPE only)",
        "",
        f"- Test WAPE **{best_wape:.3f}** vs Naive **{naive_wape:.3f}** "
        f"→ **{improvement:.1%}** lower error",
        f"- Test MAE {metrics['test']['MAE']:.2f} units vs Naive {metrics['naive_test']['MAE']:.2f}",
        f"- {int((high - low) * 100)}% prediction interval (split-conformal, calibrated on validation separately "
        f"for {len(calibration['factors'])} recent-volume group(s): {factors_text}) covers **{coverage:.1%}** "
        "of test actuals",
        "",
        "## All models",
        "",
        df_to_markdown(table),
        "",
        "## Top 10 features (permutation importance, MAE increase)",
        "",
        df_to_markdown(importance_df.head(10)),
        "",
        f"## Next-month forecast ({metrics['forecast_month']})",
        "",
        f"{len(forecast)} products, total forecast **{forecast['forecast_quantity'].sum():,.0f} units** "
        f"(last month actual: {forecast['last_month_demand'].sum():,.0f}).",
    ])

    print(f"\nTest WAPE {best_name}: {best_wape:.3f} | Naive: {naive_wape:.3f} | improvement {improvement:.1%}")
    return metrics


if __name__ == "__main__":
    main()


# ============================================================
# Adapter: run a legacy candidate in the v2 rolling-origin backtest
# ============================================================

def backtest_forecaster(model_name: str, half_life=FORECAST_RECENCY_HALF_LIFE, fallback: str = "mean3"):
    """
    forecaster(train, rows) for models/backtesting.py, using the legacy candidate `model_name`
    with its original features (renamed in scripts/forecasting/demand_features.py: LEGACY).
    The legacy dataset needs 6 months of history, so it trains on those rows only; rows it
    cannot score (< 7 months of history) get `fallback` (3-month mean) so every method is
    scored on the same rows. The coverage gap is reported by the caller.
    """
    from scripts.forecasting.demand_features import LEGACY

    names = ["category_code" if c == "category_code_legacy" else c for c in LEGACY]
    model = candidate_models()[model_name]

    def forecast(train: pd.DataFrame, rows: pd.DataFrame) -> np.ndarray:
        fit_rows = train.dropna(subset=["demand_lag_6", "demand_rolling_std_6"])
        months = pd.to_datetime(fit_rows["month"])
        weights = None
        if half_life:
            age = (months.max().year - months.dt.year) * 12 + (months.max().month - months.dt.month)
            weights = (0.5 ** (age / half_life)).to_numpy()
        with threadpool_limits(limits=1, user_api="openmp"):
            fitted = clone(model).fit(fit_rows[LEGACY].set_axis(names, axis=1), fit_rows["target"],
                                      sample_weight=weights)
        pred = rows[fallback].to_numpy(float).copy()
        ok = (rows["demand_lag_6"].notna() & rows["demand_rolling_std_6"].notna()).to_numpy()
        if ok.any():
            pred[ok] = fitted.predict(rows.loc[ok, LEGACY].set_axis(names, axis=1))
        return pred

    return forecast
