"""
build_inventory_dataset.py

One row per product with everything inventory optimisation needs:
stock on hand, cost, lead time and recent demand statistics.

Includes products that sell but have no stock record (stock = 0),
because those are exactly the ones at risk of stock-outs.

Output: features/inventory/inventory_dataset.csv
"""

import pandas as pd

from config.config import DEMAND_HISTORY_MONTHS, PROCUREMENT_LEAD_DAYS
from scripts.feature_engineering.feature_utils import (
    DEMAND_FEATURES,
    INVENTORY_FEATURES,
    PRODUCT_FEATURES,
    load_feature_data,
    log,
    save_feature_data,
)


def demand_statistics(demand: pd.DataFrame, months: int) -> pd.DataFrame:
    """Mean/std of monthly demand over the last `months` complete months (zeros included)."""
    last_month = demand["month"].max()
    window = pd.date_range(end=last_month, periods=months, freq="MS")

    grid = pd.MultiIndex.from_product([demand["productid"].unique(), window], names=["productid", "month"])
    recent = (
        demand.set_index(["productid", "month"])["quantity_sold"]
        .reindex(grid, fill_value=0)
        .reset_index()
    )

    stats = recent.groupby("productid")["quantity_sold"].agg(
        avg_monthly_demand="mean",
        std_monthly_demand="std",
        months_with_demand=lambda q: int((q > 0).sum()),
    ).reset_index()

    last_qty = recent[recent["month"] == last_month].set_index("productid")["quantity_sold"]
    stats["last_month_demand"] = stats["productid"].map(last_qty).fillna(0)
    return stats


def build_inventory_dataset() -> pd.DataFrame:
    log("Loading product, inventory and demand features...")
    products = load_feature_data(PRODUCT_FEATURES, "product_features.csv")
    inventory = load_feature_data(INVENTORY_FEATURES, "inventory_features.csv")
    demand = load_feature_data(DEMAND_FEATURES, "monthly_product_demand.csv", parse_dates=["month"])

    stats = demand_statistics(demand, DEMAND_HISTORY_MONTHS)

    relevant = set(inventory["productid"]) | set(stats["productid"])
    df = products[products["productid"].isin(relevant)][
        ["productid", "name", "category", "subcategory", "standardcost", "listprice",
         "safetystocklevel", "reorderpoint", "daystomanufacture", "makeflag", "finishedgoodsflag",
         "abc_class", "is_active"]
    ].copy()

    inv_cols = ["productid", "current_stock", "location_count", "stock_value"]
    df = df.merge(inventory[inv_cols], on="productid", how="left")
    df[["current_stock", "location_count", "stock_value"]] = df[["current_stock", "location_count", "stock_value"]].fillna(0)
    df["has_stock_record"] = df["productid"].isin(inventory["productid"]).astype(int)

    df = df.merge(stats, on="productid", how="left")
    df[["avg_monthly_demand", "std_monthly_demand", "months_with_demand", "last_month_demand"]] = (
        df[["avg_monthly_demand", "std_monthly_demand", "months_with_demand", "last_month_demand"]].fillna(0)
    )

    df["lead_time_days"] = df["daystomanufacture"] + PROCUREMENT_LEAD_DAYS
    df["demand_as_of"] = demand["month"].max().date().isoformat()

    log(f"Inventory dataset: {len(df)} products ({int((df['has_stock_record'] == 0).sum())} sold but never stocked)")
    save_feature_data(df, INVENTORY_FEATURES, "inventory_dataset.csv")
    return df


if __name__ == "__main__":
    build_inventory_dataset()
