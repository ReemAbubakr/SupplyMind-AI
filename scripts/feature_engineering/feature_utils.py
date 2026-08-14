"""
feature_utils.py

Reusable utility functions for the Feature Engineering pipeline.

These functions are shared across all feature engineering scripts.
"""

from pathlib import Path
import pandas as pd


# ==========================================================
# Project Paths
# ==========================================================

# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Data directories
RAW_DATA = PROJECT_ROOT / "database" / "data" / "raw"
PROCESSED_DATA = PROJECT_ROOT / "database" / "data" / "processed"
FEATURE_DATA = PROJECT_ROOT / "database" / "data" / "features"

# Feature output directories
SHARED_FEATURES = FEATURE_DATA / "shared"
DEMAND_FEATURES = FEATURE_DATA / "demand"
INVENTORY_FEATURES = FEATURE_DATA / "inventory"
CUSTOMER_FEATURES = FEATURE_DATA / "customers"
RECOMMENDATION_FEATURES = FEATURE_DATA / "products"


# ==========================================================
# Directory Management
# ==========================================================

def create_feature_directories():
    """
    Create all feature output directories if they do not already exist.
    """

    directories = [
        FEATURE_DATA,
        SHARED_FEATURES,
        DEMAND_FEATURES,
        INVENTORY_FEATURES,
        CUSTOMER_FEATURES,
        RECOMMENDATION_FEATURES,
    ]

    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)


# ==========================================================
# Data Loading
# ==========================================================

def load_processed_data(filename: str) -> pd.DataFrame:
    """
    Load a processed CSV file.

    Parameters
    ----------
    filename : str
        Name of the CSV file.

    Returns
    -------
    pandas.DataFrame
    """

    filepath = PROCESSED_DATA / filename

    if not filepath.exists():
        raise FileNotFoundError(f"Processed file not found: {filepath}")

    return pd.read_csv(filepath)


# ==========================================================
# Save Features
# ==========================================================

def save_feature_data(df: pd.DataFrame, folder: Path, filename: str):
    """
    Save engineered feature dataset.
    """

    folder.mkdir(parents=True, exist_ok=True)

    filepath = folder / filename

    df.to_csv(filepath, index=False)

    print(f"Feature dataset saved: {filepath}")


# ==========================================================
# Validation
# ==========================================================

def validate_columns(df: pd.DataFrame, required_columns: list):
    """
    Validate that all required columns exist.
    """

    missing = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing:
        raise ValueError(f"Missing required columns: {missing}")


# ==========================================================
# Logging
# ==========================================================

def log(message: str):
    """
    Print a standardized log message.
    """

    print(f"[Feature Engineering] {message}")