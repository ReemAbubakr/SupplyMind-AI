"""
SupplyMind-AI
Day 2 — Forecasting Baselines

Evaluates simple forecasting strategies against the same test period
used for all future forecasting models.

Forecasting definition:
    At the end of month t, predict demand for month t+1.

Baselines:
    1. Naive:
       next-month demand = current-month demand (month t)

    2. Lag-2:
       next-month demand = demand from month t-1
       (two months before the target month)

    3. Moving Average 3:
       next-month demand = average of months t-2 .. t

    4. Moving Average 6:
       next-month demand = average of months t-5 .. t

Fix (Nov 2026): the first version used `demand_lag_1` (month t-1) for the
naive baseline and the shifted rolling means for MA-3/MA-6, so every
baseline ignored the most recent month. Month t is fully known when we
forecast t+1, so it is now included.

Metrics:
    MAE
    RMSE
    R2
    WAPE

Important:
    Baseline predictions use the forecasting features already created
    by Day 1. This prevents the baseline from accidentally using rows
    from the filtered modeling dataset as if they were consecutive
    calendar months.

    The test set is the `split == "test"` rows saved by Day 1, so no
    date is hard-coded and the evaluation works for any AdventureWorks
    version (2011-2014 or the newer shifted dates).
"""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)


# ============================================================
# PATHS
# ============================================================

from config.config import FEATURE_DIR, OUTPUT_DIR as MODEL_OUTPUT_DIR

DATASET_PATH = FEATURE_DIR / "demand" / "forecasting_dataset.csv"

OUTPUT_DIR = MODEL_OUTPUT_DIR / "forecasting"

RESULTS_PATH = OUTPUT_DIR / "baseline_results.csv"

BASELINES = {
    "Naive": "prediction_naive",
    "Lag-2": "prediction_lag_2",
    "Moving Average 3": "prediction_ma_3",
    "Moving Average 6": "prediction_ma_6",
}


# ============================================================
# LOAD DATASET
# ============================================================

def load_dataset() -> pd.DataFrame:
    """
    Load and validate the forecasting dataset.
    """

    if not DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Forecasting dataset not found:\n{DATASET_PATH}"
        )

    df = pd.read_csv(DATASET_PATH)

    # Convert month to datetime.
    df["month"] = pd.to_datetime(df["month"])

    # Sort chronologically by product.
    df = df.sort_values(
        ["productid", "month"]
    ).reset_index(drop=True)

    # Required columns.
    required_columns = {
        "month",
        "productid",
        "quantity_sold",
        "demand_lag_1",
        "demand_mean_3_incl",
        "demand_mean_6_incl",
        "target_next_month_demand",
        "split",
    }

    missing_columns = (
        required_columns - set(df.columns)
    )

    if missing_columns:
        raise ValueError(
            "The forecasting dataset is missing "
            f"required columns: {sorted(missing_columns)}"
        )

    return df


# ============================================================
# CREATE BASELINE PREDICTIONS
# ============================================================

def create_predictions(df: pd.DataFrame) -> pd.DataFrame:
    """
    Create predictions for all baseline methods.

    We intentionally use the features generated during Day 1.

    This is important because Day 1 created a continuous
    product-month dataset before calculating lags and rolling
    statistics.

    Therefore:

        quantity_sold
            = demand in the current month t

        demand_lag_1
            = demand in month t-1

        demand_mean_3_incl / demand_mean_6_incl
            = mean demand of the last 3 / 6 months, including month t
    """

    df = df.copy()

    # --------------------------------------------------------
    # Baseline 1 — Naive
    # --------------------------------------------------------
    #
    # Predict next month's demand using the current month's
    # demand.
    #
    # Example:
    #
    # Current month demand = 100
    # Prediction for next month = 100
    #
    df["prediction_naive"] = (
        df["quantity_sold"]
    )

    # --------------------------------------------------------
    # Baseline 2 — Lag-2
    # --------------------------------------------------------
    #
    # Predict next month's demand using demand from two
    # months before the target month (t-1).
    #
    df["prediction_lag_2"] = (
        df["demand_lag_1"]
    )

    # --------------------------------------------------------
    # Baseline 3 — Moving Average 3
    # --------------------------------------------------------
    #
    # Predict next month's demand using the average demand
    # of the last 3 months (t-2 .. t).
    #
    df["prediction_ma_3"] = (
        df["demand_mean_3_incl"]
    )

    # --------------------------------------------------------
    # Baseline 4 — Moving Average 6
    # --------------------------------------------------------
    #
    # Predict next month's demand using the average demand
    # of the last 6 months (t-5 .. t).
    #
    df["prediction_ma_6"] = (
        df["demand_mean_6_incl"]
    )

    return df


# ============================================================
# WAPE
# ============================================================

def calculate_wape(
    actual: pd.Series,
    predicted: pd.Series,
) -> float:
    """
    Calculate Weighted Absolute Percentage Error.

    WAPE:

        sum(|actual - prediction|)
        --------------------------
              sum(|actual|)

    WAPE is preferable to ordinary MAPE here because our
    dataset contains zero-demand observations.
    """

    denominator = actual.abs().sum()

    if denominator == 0:
        return np.nan

    numerator = (
        actual - predicted
    ).abs().sum()

    return numerator / denominator


# ============================================================
# EVALUATION METRICS
# ============================================================

def evaluate_model(
    actual: pd.Series,
    predicted: pd.Series,
) -> dict:
    """
    Calculate forecasting evaluation metrics.

    Rows with unavailable baseline predictions are excluded.
    """

    valid = (
        actual.notna()
        & predicted.notna()
    )

    actual_valid = actual[valid]
    predicted_valid = predicted[valid]

    if len(actual_valid) == 0:
        raise ValueError(
            "No valid observations available for evaluation."
        )

    # --------------------------------------------------------
    # MAE
    # --------------------------------------------------------

    mae = mean_absolute_error(
        actual_valid,
        predicted_valid,
    )

    # --------------------------------------------------------
    # RMSE
    # --------------------------------------------------------

    rmse = np.sqrt(
        mean_squared_error(
            actual_valid,
            predicted_valid,
        )
    )

    # --------------------------------------------------------
    # R²
    # --------------------------------------------------------

    r2 = r2_score(
        actual_valid,
        predicted_valid,
    )

    # --------------------------------------------------------
    # WAPE
    # --------------------------------------------------------

    wape = calculate_wape(
        actual_valid,
        predicted_valid,
    )

    return {
        "MAE": mae,
        "RMSE": rmse,
        "R2": r2,
        "WAPE": wape,
        "evaluated_rows": len(actual_valid),
    }


# ============================================================
# MAIN
# ============================================================

def main() -> None:

    print("=" * 70)
    print("SUPPLYMIND-AI — DAY 2 BASELINE EVALUATION")
    print("=" * 70)

    # --------------------------------------------------------
    # Load dataset
    # --------------------------------------------------------

    print("\nLoading forecasting dataset...")

    df = load_dataset()

    print(
        f"Dataset rows: {len(df)}"
    )

    print(
        f"Products: {df['productid'].nunique()}"
    )

    print(
        f"Date range: "
        f"{df['month'].min().date()} "
        f"→ "
        f"{df['month'].max().date()}"
    )

    # --------------------------------------------------------
    # Create predictions
    # --------------------------------------------------------

    print("\nCreating baseline predictions...")

    df = create_predictions(df)

    # --------------------------------------------------------
    # Select test set
    # --------------------------------------------------------
    #
    # Day 1 stored the chronological split in `split`.
    #

    test = df[
        df["split"] == "test"
    ].copy()

    if test.empty:
        raise ValueError(
            "Test dataset is empty. "
            "Re-run build_forecasting_dataset.py."
        )

    print("\nTest period:")
    print(
        f"{test['month'].min().date()} "
        f"→ "
        f"{test['month'].max().date()}"
    )

    print(
        f"Test rows: {len(test)}"
    )

    print(
        f"Test products: "
        f"{test['productid'].nunique()}"
    )

    # --------------------------------------------------------
    # Actual target
    # --------------------------------------------------------

    actual = test[
        "target_next_month_demand"
    ]

    print(
        f"Test target mean: "
        f"{actual.mean():.4f}"
    )

    print(
        f"Test target median: "
        f"{actual.median():.4f}"
    )

    print(
        f"Test zero targets: "
        f"{(actual == 0).sum()}"
    )

    # --------------------------------------------------------
    # Define baselines
    # --------------------------------------------------------

    baselines = BASELINES

    # --------------------------------------------------------
    # Evaluate
    # --------------------------------------------------------

    results = []

    print("\nEvaluating baselines...")

    for model_name, prediction_column in baselines.items():

        metrics = evaluate_model(
            actual,
            test[prediction_column],
        )

        metrics["model"] = model_name

        results.append(metrics)

    # --------------------------------------------------------
    # Results dataframe
    # --------------------------------------------------------

    results_df = pd.DataFrame(results)

    results_df = results_df[
        [
            "model",
            "MAE",
            "RMSE",
            "R2",
            "WAPE",
            "evaluated_rows",
        ]
    ]

    # Lower MAE is better.
    results_df = results_df.sort_values(
        "MAE",
        ascending=True,
    ).reset_index(drop=True)

    # --------------------------------------------------------
    # Print results
    # --------------------------------------------------------

    print("\n" + "=" * 70)
    print("BASELINE RESULTS")
    print("=" * 70)

    print(
        results_df.to_string(
            index=False,
            float_format=lambda x: f"{x:.4f}",
        )
    )

    # --------------------------------------------------------
    # Save results
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results_df.to_csv(
        RESULTS_PATH,
        index=False,
    )

    print("\nResults saved to:")
    print(RESULTS_PATH)

    # --------------------------------------------------------
    # Best baseline
    # --------------------------------------------------------

    best = results_df.iloc[0]

    print("\n" + "=" * 70)
    print("BEST BASELINE")
    print("=" * 70)

    print(
        f"Model: {best['model']}"
    )

    print(
        f"MAE: {best['MAE']:.4f}"
    )

    print(
        f"RMSE: {best['RMSE']:.4f}"
    )

    print(
        f"R2: {best['R2']:.4f}"
    )

    print(
        f"WAPE: {best['WAPE']:.4f}"
    )

    print(
        f"Evaluated rows: "
        f"{int(best['evaluated_rows'])}"
    )

    print("\n" + "=" * 70)
    print("DAY 2 BASELINE EVALUATION COMPLETE")
    print("=" * 70)


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()