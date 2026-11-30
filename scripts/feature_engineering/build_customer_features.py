"""
build_customer_features.py

RFM (Recency, Frequency, Monetary) and behavioural features per customer.

Recency is measured against the day after the last order in the data,
so the features are reproducible regardless of when the script runs.

Output: features/customers/customer_features.csv  (one row per customer with orders)
"""

import numpy as np
import pandas as pd

from scripts.feature_engineering.feature_utils import (
    CUSTOMER_FEATURES,
    SHARED_FEATURES,
    load_feature_data,
    load_processed_data,
    log,
    save_feature_data,
)


def build_customer_features() -> pd.DataFrame:
    log("Loading enriched sales and customers...")
    sales = load_feature_data(SHARED_FEATURES, "sales_features.csv", parse_dates=["orderdate"])
    customers = load_processed_data("customers.csv")

    reference_date = sales["orderdate"].max() + pd.Timedelta(days=1)
    log(f"Reference date for recency: {reference_date.date()}")

    orders = sales.groupby(["customerid", "salesorderid"]).agg(
        orderdate=("orderdate", "first"),
        order_value=("revenue", "sum"),
        items=("orderqty", "sum"),
        online=("onlineorderflag", "max"),
    ).reset_index()

    df = orders.groupby("customerid").agg(
        first_order=("orderdate", "min"),
        last_order=("orderdate", "max"),
        frequency=("salesorderid", "nunique"),
        monetary=("order_value", "sum"),
        avg_order_value=("order_value", "mean"),
        avg_items_per_order=("items", "mean"),
        online_ratio=("online", "mean"),
    ).reset_index()

    df["recency_days"] = (reference_date - df["last_order"]).dt.days
    df["tenure_days"] = (reference_date - df["first_order"]).dt.days
    df["avg_days_between_orders"] = np.where(
        df["frequency"] > 1,
        (df["last_order"] - df["first_order"]).dt.days / (df["frequency"] - 1),
        np.nan,
    )

    lines = sales.groupby("customerid").agg(
        distinct_products=("productid", "nunique"),
        distinct_categories=("category", "nunique"),
        total_units=("orderqty", "sum"),
        total_profit=("gross_profit", "sum"),
        discount_share=("has_discount", "mean"),
    ).reset_index()
    df = df.merge(lines, on="customerid", how="left")

    favourite = (
        sales.groupby(["customerid", "category"])["revenue"].sum()
        .reset_index().sort_values("revenue", ascending=False)
        .drop_duplicates("customerid")[["customerid", "category"]]
        .rename(columns={"category": "favourite_category"})
    )
    df = df.merge(favourite, on="customerid", how="left")
    df = df.merge(customers[["customerid", "territoryid", "customer_type"]], on="customerid", how="left")

    # RFM scores 1-5 (5 = best). rank() avoids duplicate-edge errors in qcut.
    df["r_score"] = pd.qcut(df["recency_days"].rank(method="first", ascending=False), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    df["f_score"] = pd.qcut(df["frequency"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    df["m_score"] = pd.qcut(df["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    df["rfm_score"] = df["r_score"] + df["f_score"] + df["m_score"]

    log(f"Customers with orders: {len(df):,}")
    save_feature_data(df, CUSTOMER_FEATURES, "customer_features.csv")
    return df


if __name__ == "__main__":
    build_customer_features()
