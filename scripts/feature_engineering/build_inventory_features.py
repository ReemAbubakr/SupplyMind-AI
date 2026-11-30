"""
build_inventory_features.py

Aggregate stock across warehouse locations.

Output: features/inventory/inventory_features.csv  (one row per product in stock tables)
"""

import pandas as pd

from scripts.feature_engineering.feature_utils import (
    INVENTORY_FEATURES,
    load_processed_data,
    log,
    save_feature_data,
)


def build_inventory_features() -> pd.DataFrame:
    log("Loading inventory and products...")
    inventory = load_processed_data("inventory.csv")
    products = load_processed_data("products.csv")

    df = inventory.groupby("productid").agg(
        current_stock=("quantity", "sum"),
        location_count=("locationid", "nunique"),
        max_location_stock=("quantity", "max"),
        empty_locations=("quantity", lambda q: int((q == 0).sum())),
    ).reset_index()

    df["stock_concentration"] = (df["max_location_stock"] / df["current_stock"]).where(df["current_stock"] > 0, 0)

    df = df.merge(
        products[["productid", "safetystocklevel", "reorderpoint", "standardcost", "daystomanufacture"]],
        on="productid", how="left",
    )
    df["stock_value"] = df["current_stock"] * df["standardcost"]
    df["below_aw_safety_stock"] = (df["current_stock"] < df["safetystocklevel"]).astype(int)
    df["below_aw_reorder_point"] = (df["current_stock"] <= df["reorderpoint"]).astype(int)

    log(f"Products with stock records: {len(df)}; total stock value: {df['stock_value'].sum():,.0f}")
    save_feature_data(df, INVENTORY_FEATURES, "inventory_features.csv")
    return df


if __name__ == "__main__":
    build_inventory_features()
