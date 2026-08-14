"""
Build the machine-learning-ready demand forecasting dataset.

Forecasting setup:
    Product × Month
    Features at month t
    Target = demand at month t+1

Important:
    - Missing months inside a product's observed lifetime are treated as
      zero observed demand.
    - Months before the first observed sale or after the last observed sale
      are not created.
    - All lag and rolling features use only historical information.
"""

from pathlib import Path

import pandas as pd


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEMAND_INPUT = (
    PROJECT_ROOT
    / "database"
    / "data"
    / "features"
    / "demand"
    / "monthly_product_demand.csv"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "database"
    / "data"
    / "features"
    / "demand"
)

OUTPUT_FILE = OUTPUT_DIR / "forecasting_dataset.csv"


# ---------------------------------------------------------------------------
# Load demand data
# ---------------------------------------------------------------------------

def load_demand_data() -> pd.DataFrame:
    """Load and validate the existing monthly product demand dataset."""

    if not DEMAND_INPUT.exists():
        raise FileNotFoundError(
            f"Demand dataset not found: {DEMAND_INPUT}"
        )

    df = pd.read_csv(DEMAND_INPUT)

    required_columns = {
        "month",
        "productid",
        "quantity_sold",
        "sales",
        "orders",
    }

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {sorted(missing_columns)}"
        )

    df["month"] = pd.to_datetime(df["month"])

    df = df.sort_values(
        ["productid", "month"]
    ).reset_index(drop=True)

    return df


# ---------------------------------------------------------------------------
# Build continuous product-month demand
# ---------------------------------------------------------------------------

def build_continuous_demand(df: pd.DataFrame) -> pd.DataFrame:
    """
    Create monthly observations between each product's first and last
    observed month.

    Missing months inside that active window are represented as zero demand.
    """

    continuous_frames = []

    for product_id, group in df.groupby("productid", sort=True):

        group = group.sort_values("month").copy()

        first_month = group["month"].min()
        last_month = group["month"].max()

        full_months = pd.date_range(
            start=first_month,
            end=last_month,
            freq="MS",
        )

        product_df = (
            group
            .set_index("month")
            .reindex(full_months)
        )

        product_df.index.name = "month"

        product_df["productid"] = product_id

        # Missing observations inside the active window mean
        # no recorded sales for that month.
        product_df["quantity_sold"] = (
            product_df["quantity_sold"]
            .fillna(0)
        )

        product_df["sales"] = (
            product_df["sales"]
            .fillna(0)
        )

        product_df["orders"] = (
            product_df["orders"]
            .fillna(0)
        )

        product_df = product_df.reset_index()

        continuous_frames.append(product_df)

    continuous_df = pd.concat(
        continuous_frames,
        ignore_index=True,
    )

    continuous_df = continuous_df[
        [
            "month",
            "productid",
            "quantity_sold",
            "sales",
            "orders",
        ]
    ]

    continuous_df = continuous_df.sort_values(
        ["productid", "month"]
    ).reset_index(drop=True)

    return continuous_df


# ---------------------------------------------------------------------------
# Create forecasting features
# ---------------------------------------------------------------------------

def add_forecasting_features(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """Create historical lag, rolling, and calendar features."""

    df = df.sort_values(
        ["productid", "month"]
    ).copy()

    grouped_demand = df.groupby(
        "productid"
    )["quantity_sold"]

    # -------------------------------------------------------
    # Lag features
    # -------------------------------------------------------

    for lag in [1, 2, 3, 6]:

        df[f"demand_lag_{lag}"] = (
            grouped_demand.shift(lag)
        )

    # -------------------------------------------------------
    # Rolling features
    # -------------------------------------------------------

    for window in [3, 6]:

        df[f"demand_rolling_mean_{window}"] = (
            grouped_demand
            .shift(1)
            .rolling(window=window)
            .mean()
            .reset_index(level=0, drop=True)
        )

        df[f"demand_rolling_std_{window}"] = (
            grouped_demand
            .shift(1)
            .rolling(window=window)
            .std()
            .reset_index(level=0, drop=True)
        )

    # -------------------------------------------------------
    # Calendar features
    # -------------------------------------------------------

    df["year"] = df["month"].dt.year
    df["month_number"] = df["month"].dt.month
    df["quarter"] = df["month"].dt.quarter

    # Cyclical month representation
    import numpy as np

    df["month_sin"] = np.sin(
        2 * np.pi * df["month_number"] / 12
    )

    df["month_cos"] = np.cos(
        2 * np.pi * df["month_number"] / 12
    )

    return df


# ---------------------------------------------------------------------------
# Create target
# ---------------------------------------------------------------------------

def add_target(df: pd.DataFrame) -> pd.DataFrame:
    """
    Create the next-month demand target.

    For each product:
        target_next_month_demand(t)
        = quantity_sold(t+1)
    """

    df = df.sort_values(
        ["productid", "month"]
    ).copy()

    df["target_next_month_demand"] = (
        df.groupby("productid")["quantity_sold"]
        .shift(-1)
    )

    return df


# ---------------------------------------------------------------------------
# Remove rows without sufficient history
# ---------------------------------------------------------------------------

def prepare_modeling_dataset(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Remove rows that cannot be used for the forecasting model.

    We require:
        - 6 months of historical demand for the longest lag/rolling feature
        - a known next-month target
    """

    feature_columns = [
        "demand_lag_1",
        "demand_lag_2",
        "demand_lag_3",
        "demand_lag_6",
        "demand_rolling_mean_3",
        "demand_rolling_mean_6",
        "demand_rolling_std_3",
        "demand_rolling_std_6",
    ]

    df = df.dropna(
        subset=feature_columns + [
            "target_next_month_demand"
        ]
    ).copy()

    return df


# ---------------------------------------------------------------------------
# Chronological split
# ---------------------------------------------------------------------------

def create_time_split(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Create chronological train/validation/test sets.

    The split is based on calendar months, not random rows.
    """

    unique_months = sorted(
        df["month"].unique()
    )

    n_months = len(unique_months)

    train_end_index = int(n_months * 0.70)
    validation_end_index = int(n_months * 0.85)

    train_end_month = unique_months[
        train_end_index - 1
    ]

    validation_end_month = unique_months[
        validation_end_index - 1
    ]

    train = df[
        df["month"] <= train_end_month
    ].copy()

    validation = df[
        (df["month"] > train_end_month)
        & (df["month"] <= validation_end_month)
    ].copy()

    test = df[
        df["month"] > validation_end_month
    ].copy()

    return train, validation, test


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_dataset(
    df: pd.DataFrame,
    train: pd.DataFrame,
    validation: pd.DataFrame,
    test: pd.DataFrame,
) -> None:
    """Run validation checks and print a summary."""

    print("\n" + "=" * 70)
    print("FORECASTING DATASET VALIDATION")
    print("=" * 70)

    print(f"Final dataset shape: {df.shape}")
    print(
        f"Products: {df['productid'].nunique()}"
    )
    print(
        f"Date range: {df['month'].min().date()} "
        f"→ {df['month'].max().date()}"
    )

    print(
        f"Missing values: {df.isna().sum().sum()}"
    )

    print(
        f"Duplicate rows: {df.duplicated().sum()}"
    )

    print(
        f"Negative target values: "
        f"{(df['target_next_month_demand'] < 0).sum()}"
    )

    print("\nSplit sizes:")
    print(f"Train:      {len(train)}")
    print(f"Validation: {len(validation)}")
    print(f"Test:       {len(test)}")

    print("\nSplit date ranges:")

    print(
        f"Train:      "
        f"{train['month'].min().date()} "
        f"→ {train['month'].max().date()}"
    )

    print(
        f"Validation: "
        f"{validation['month'].min().date()} "
        f"→ {validation['month'].max().date()}"
    )

    print(
        f"Test:       "
        f"{test['month'].min().date()} "
        f"→ {test['month'].max().date()}"
    )

    # Chronological ordering checks

    assert (
        train["month"].max()
        < validation["month"].min()
    ), "Train/validation temporal leakage detected."

    assert (
        validation["month"].max()
        < test["month"].min()
    ), "Validation/test temporal leakage detected."

    # No missing values in modeling features/target

    assert (
        df.isna().sum().sum() == 0
    ), "Missing values remain in final dataset."

    # No negative demand

    assert (
        df["target_next_month_demand"] >= 0
    ).all(), "Negative target demand detected."

    print("\nAll validation checks passed.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:

    print("=" * 70)
    print("SUPPLYMIND-AI — BUILD FORECASTING DATASET")
    print("=" * 70)

    print("\nLoading monthly demand data...")

    df = load_demand_data()

    print(
        f"Original dataset: {df.shape}"
    )

    print("\nBuilding continuous product-month demand...")

    df = build_continuous_demand(df)

    print(
        f"Continuous dataset: {df.shape}"
    )

    print("\nCreating forecasting features...")

    df = add_forecasting_features(df)

    print("\nCreating next-month target...")

    df = add_target(df)

    print("\nPreparing modeling dataset...")

    df = prepare_modeling_dataset(df)

    print(
        f"Final modeling dataset: {df.shape}"
    )

    print("\nCreating chronological splits...")

    train, validation, test = create_time_split(df)

    validate_dataset(
        df,
        train,
        validation,
        test,
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    df.to_csv(
        OUTPUT_FILE,
        index=False,
    )

    print("\n" + "=" * 70)
    print("DATASET CREATED")
    print("=" * 70)

    print(f"\nSaved to:")
    print(OUTPUT_FILE)


if __name__ == "__main__":
    main()