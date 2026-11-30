"""
build_recommendation_dataset.py

Shopping baskets: which products were bought together in the same order.

Output: features/products/order_baskets.csv
        one row per (order, product) with customer and order date
"""

import pandas as pd

from scripts.feature_engineering.feature_utils import (
    RECOMMENDATION_FEATURES,
    SHARED_FEATURES,
    load_feature_data,
    log,
    save_feature_data,
)


def build_recommendation_dataset() -> pd.DataFrame:
    log("Loading enriched sales...")
    sales = load_feature_data(SHARED_FEATURES, "sales_features.csv", parse_dates=["orderdate"])

    baskets = (
        sales.groupby(["salesorderid", "productid"])
        .agg(customerid=("customerid", "first"), orderdate=("orderdate", "first"),
             quantity=("orderqty", "sum"), customer_type=("customer_type", "first"))
        .reset_index()
        .sort_values(["orderdate", "salesorderid"])
    )

    sizes = baskets.groupby("salesorderid")["productid"].count()
    log(f"Orders: {len(sizes):,}; multi-product orders: {(sizes > 1).mean():.1%}; "
        f"avg products/order: {sizes.mean():.2f}")

    save_feature_data(baskets, RECOMMENDATION_FEATURES, "order_baskets.csv")
    return baskets


if __name__ == "__main__":
    build_recommendation_dataset()
