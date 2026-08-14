"""
SupplyMind-AI
Day 2 — Forecasting Baselines

Evaluates simple forecasting strategies against the same test period
used for all future forecasting models.

Forecasting definition:
    At the end of month t, predict demand for month t+1.

Baselines:
    1. Naive:
       next-month demand = current-month demand

    2. Lag-2:
       next-month demand = demand from two months ago

    3. Moving Average 3:
       next-month demand = average of previous 3 months

    4. Moving Average 6:
       next-month demand = average of previous 6 months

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
"""

from pathlib import Path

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

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATASET_PATH = (
    PROJECT_ROOT
    / "database"
    / "data"
    / "features"
    / "demand"
    / "forecasting_dataset.csv"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "database"
    / "data"
    / "features"
    / "demand"
    / "forecasting"
)

RESULTS_PATH = OUTPUT_DIR / "baseline_results.csv"


# ============================================================
# CONFIGURATION
# ============================================================

# This must match the Day 1 test period.
TEST_START = pd.Timestamp("2014-01-01")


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
        "demand_lag_2",
        "demand_rolling_mean_3",
        "demand_rolling_mean_6",
        "target_next_month_demand",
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

        demand_lag_1
            = previous calendar month's demand

        demand_lag_2
            = demand from two calendar months ago

        demand_rolling_mean_3
            = rolling mean of the previous 3 months

        demand_rolling_mean_6
            = rolling mean of the previous 6 months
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
        df["demand_lag_1"]
    )

    # --------------------------------------------------------
    # Baseline 2 — Lag-2
    # --------------------------------------------------------
    #
    # Predict next month's demand using demand from two
    # months ago.
    #
    df["prediction_lag_2"] = (
        df["demand_lag_2"]
    )

    # --------------------------------------------------------
    # Baseline 3 — Moving Average 3
    # --------------------------------------------------------
    #
    # Predict next month's demand using the average demand
    # from the previous 3 months.
    #
    df["prediction_ma_3"] = (
        df["demand_rolling_mean_3"]
    )

    # --------------------------------------------------------
    # Baseline 4 — Moving Average 6
    # --------------------------------------------------------
    #
    # Predict next month's demand using the average demand
    # from the previous 6 months.
    #
    df["prediction_ma_6"] = (
        df["demand_rolling_mean_6"]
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
    # Day 1 test period:
    #
    # 2014-01-01 → 2014-05-01
    #

    test = df[
        df["month"] >= TEST_START
    ].copy()

    if test.empty:
        raise ValueError(
            "Test dataset is empty. "
            f"No rows found from {TEST_START.date()} onward."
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

    baselines = {
        "Naive": "prediction_naive",
        "Lag-2": "prediction_lag_2",
        "Moving Average 3": "prediction_ma_3",
        "Moving Average 6": "prediction_ma_6",
    }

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