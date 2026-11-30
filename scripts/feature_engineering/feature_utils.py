"""
feature_utils.py

Reusable utility functions for the Feature Engineering pipeline.

These functions are shared across all feature engineering scripts.
"""

from pathlib import Path

import pandas as pd

from config.config import (
    FEATURE_DIR,
    INCOMPLETE_MONTH_THRESHOLD,
    PROCESSED_DIR,
    PROJECT_ROOT,
    RAW_DIR,
)

# ==========================================================
# Project Paths
# ==========================================================

RAW_DATA = RAW_DIR
PROCESSED_DATA = PROCESSED_DIR
FEATURE_DATA = FEATURE_DIR

# Feature output directories
SHARED_FEATURES = FEATURE_DATA / "shared"
DEMAND_FEATURES = FEATURE_DATA / "demand"
INVENTORY_FEATURES = FEATURE_DATA / "inventory"
CUSTOMER_FEATURES = FEATURE_DATA / "customers"
RECOMMENDATION_FEATURES = FEATURE_DATA / "products"
PRODUCT_FEATURES = RECOMMENDATION_FEATURES

__all__ = [
    "PROJECT_ROOT", "RAW_DATA", "PROCESSED_DATA", "FEATURE_DATA",
    "SHARED_FEATURES", "DEMAND_FEATURES", "INVENTORY_FEATURES",
    "CUSTOMER_FEATURES", "RECOMMENDATION_FEATURES", "PRODUCT_FEATURES",
    "create_feature_directories", "load_processed_data", "load_feature_data",
    "save_feature_data", "validate_columns", "log", "complete_month_range",
]


# ==========================================================
# Directory Management
# ==========================================================

def create_feature_directories():
    """Create all feature output directories if they do not already exist."""
    for directory in [
        FEATURE_DATA,
        SHARED_FEATURES,
        DEMAND_FEATURES,
        INVENTORY_FEATURES,
        CUSTOMER_FEATURES,
        RECOMMENDATION_FEATURES,
    ]:
        directory.mkdir(parents=True, exist_ok=True)


# ==========================================================
# Data Loading
# ==========================================================

def load_processed_data(filename: str, parse_dates: list | None = None) -> pd.DataFrame:
    """Load a processed CSV file from database/data/processed/."""
    filepath = PROCESSED_DATA / filename
    if not filepath.exists():
        raise FileNotFoundError(f"Processed file not found: {filepath}")
    return pd.read_csv(filepath, parse_dates=parse_dates)


def load_feature_data(folder: Path, filename: str, parse_dates: list | None = None) -> pd.DataFrame:
    """Load a feature CSV created by an earlier feature script."""
    filepath = folder / filename
    if not filepath.exists():
        raise FileNotFoundError(
            f"Feature file not found: {filepath}. Run the script that builds it first."
        )
    return pd.read_csv(filepath, parse_dates=parse_dates)


# ==========================================================
# Save Features
# ==========================================================

def save_feature_data(df: pd.DataFrame, folder: Path, filename: str):
    """Save engineered feature dataset."""
    folder.mkdir(parents=True, exist_ok=True)
    filepath = folder / filename
    df.to_csv(filepath, index=False)
    print(f"Feature dataset saved: {filepath} {df.shape}")


# ==========================================================
# Validation
# ==========================================================

def validate_columns(df: pd.DataFrame, required_columns: list):
    """Validate that all required columns exist."""
    missing = [column for column in required_columns if column not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")


# ==========================================================
# Time helpers
# ==========================================================

def complete_month_range(
    monthly_quantity: pd.Series,
    threshold: float = INCOMPLETE_MONTH_THRESHOLD,
    window: int = 6,
    last_order_date=None,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """
    Return (first_month, last_complete_month) for a series of total
    quantity indexed by month start.

    If `last_order_date` is given and is not the last day of its month,
    that month is still in progress (live database) and is dropped.
    Trailing months are then dropped while their quantity is below
    `threshold` x the median of the `window` months before them.
    The first month is dropped if it is a partial month (data starts
    mid-month), detected the same way against the following months.
    """
    s = monthly_quantity.sort_index()
    months = list(s.index)

    if last_order_date is not None:
        last_order_date = pd.Timestamp(last_order_date)
        in_progress = last_order_date.to_period("M").to_timestamp()
        if not last_order_date.is_month_end and len(months) > 1 and months[-1] == in_progress:
            months.pop()

    while len(months) > window + 1:
        last = months[-1]
        reference = s.loc[months[-window - 1:-1]].median()
        if s.loc[last] < threshold * reference:
            months.pop()
        else:
            break

    first = months[0]
    following = s.loc[months[1:window + 1]].median()
    if len(months) > window + 1 and s.loc[first] < threshold * following:
        months.pop(0)

    return months[0], months[-1]


# ==========================================================
# Logging
# ==========================================================

def log(message: str):
    """Print a standardized log message."""
    print(f"[Feature Engineering] {message}")
