"""
build_calendar_features.py

Generate reusable calendar features from the processed sales dataset.
"""

import pandas as pd

from feature_utils import (
    load_processed_data,
    save_feature_data,
    validate_columns,
    create_feature_directories,
    SHARED_FEATURES,
    log
)


def build_calendar_features():
    """
    Create reusable calendar features from sales order dates.
    """

    log("Creating feature directories...")
    create_feature_directories()

    log("Loading processed sales data...")
    sales = load_processed_data("sales.csv")
    log(f"Sales dataset shape: {sales.shape}")
    print(sales.head())

    validate_columns(
        sales,
        ["orderdate"]
    )

    log("Converting orderdate to datetime...")
    sales["orderdate"] = pd.to_datetime(sales["orderdate"])
    print(sales["orderdate"].head())
    print(sales["orderdate"].isna().sum())  

    log("Generating calendar features...")

    calendar_df = pd.DataFrame()

    calendar_df["orderdate"] = sales["orderdate"]

    calendar_df["year"] = sales["orderdate"].dt.year
    calendar_df["quarter"] = sales["orderdate"].dt.quarter
    calendar_df["month"] = sales["orderdate"].dt.month
    calendar_df["month_name"] = sales["orderdate"].dt.month_name()

    calendar_df["week_of_year"] = (
        sales["orderdate"]
        .dt.isocalendar()
        .week
        .astype(int)
    )

    calendar_df["day"] = sales["orderdate"].dt.day
    calendar_df["day_of_week"] = sales["orderdate"].dt.dayofweek
    calendar_df["day_name"] = sales["orderdate"].dt.day_name()

    calendar_df["is_weekend"] = (
        calendar_df["day_of_week"] >= 5
    ).astype(int)

    calendar_df["is_month_start"] = (
        sales["orderdate"]
        .dt.is_month_start
        .astype(int)
    )

    calendar_df["is_month_end"] = (
        sales["orderdate"]
        .dt.is_month_end
        .astype(int)
    )

    calendar_df["days_in_month"] = (
        sales["orderdate"]
        .dt.days_in_month
    )

    log("Removing duplicate dates...")
    print(calendar_df.head())
    print(calendar_df.shape)  
    calendar_df = calendar_df.drop_duplicates().sort_values("orderdate")

    log("Saving calendar feature dataset...")
    log(f"Number of dates: {len(calendar_df)}")
    log(f"Number of features: {calendar_df.shape[1]}")

    save_feature_data(
        calendar_df,
        SHARED_FEATURES,
        "calendar_features.csv"
    )

    log("Calendar feature engineering completed successfully!")


if __name__ == "__main__":
    build_calendar_features()