"""
build_segmentation_dataset.py

Model-ready matrix for customer clustering.

Spending and frequency are heavily right-skewed (a few resellers buy
millions), so they are log-transformed before scaling. Scaling itself
happens inside the model pipeline so it is fitted only once, in one place.

Output: features/customers/segmentation_dataset.csv
"""

import numpy as np
import pandas as pd

from scripts.feature_engineering.feature_utils import (
    CUSTOMER_FEATURES,
    load_feature_data,
    log,
    save_feature_data,
)

SEGMENTATION_FEATURES = [
    "log_recency_days",
    "log_frequency",
    "log_monetary",
    "log_avg_order_value",
    "distinct_categories",
    "online_ratio",
    "is_store",
]


def build_segmentation_dataset() -> pd.DataFrame:
    log("Loading customer features...")
    customers = load_feature_data(CUSTOMER_FEATURES, "customer_features.csv")

    df = customers[["customerid"]].copy()
    df["log_recency_days"] = np.log1p(customers["recency_days"])
    df["log_frequency"] = np.log1p(customers["frequency"])
    df["log_monetary"] = np.log1p(customers["monetary"])
    df["log_avg_order_value"] = np.log1p(customers["avg_order_value"])
    df["distinct_categories"] = customers["distinct_categories"]
    df["online_ratio"] = customers["online_ratio"]
    df["is_store"] = (customers["customer_type"] == "Store").astype(int)

    assert df[SEGMENTATION_FEATURES].isna().sum().sum() == 0, "NaNs in segmentation features"

    log(f"Segmentation dataset: {len(df):,} customers x {len(SEGMENTATION_FEATURES)} features")
    save_feature_data(df, CUSTOMER_FEATURES, "segmentation_dataset.csv")
    return df


if __name__ == "__main__":
    build_segmentation_dataset()
