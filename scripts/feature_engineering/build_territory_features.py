"""
build_territory_features.py

Sales performance per sales territory, computed from order lines
(the SalesYTD columns in SalesTerritory are static snapshots).

Output: features/shared/territory_features.csv  (one row per territory)
"""

import pandas as pd

from scripts.feature_engineering.feature_utils import (
    SHARED_FEATURES,
    load_feature_data,
    load_processed_data,
    log,
    save_feature_data,
)


def build_territory_features() -> pd.DataFrame:
    log("Loading territories and enriched sales...")
    territories = load_processed_data("territories.csv")
    sales = load_feature_data(SHARED_FEATURES, "sales_features.csv", parse_dates=["orderdate"])

    stats = sales.groupby("territoryid").agg(
        revenue=("revenue", "sum"),
        gross_profit=("gross_profit", "sum"),
        orders=("salesorderid", "nunique"),
        customers=("customerid", "nunique"),
        units=("orderqty", "sum"),
        online_share=("onlineorderflag", "mean"),
    ).reset_index()

    stats["revenue_per_customer"] = stats["revenue"] / stats["customers"]
    stats["avg_order_value"] = stats["revenue"] / stats["orders"]
    stats["revenue_share"] = stats["revenue"] / stats["revenue"].sum()

    # Year-over-year growth using the last two full years in the data
    yearly = sales.groupby(["territoryid", sales["orderdate"].dt.year])["revenue"].sum().unstack()
    years = [y for y in yearly.columns if sales[sales["orderdate"].dt.year == y]["orderdate"].dt.month.nunique() == 12]
    if len(years) >= 2:
        prev, last = years[-2], years[-1]
        growth = (yearly[last] - yearly[prev]) / yearly[prev]
        stats["yoy_growth"] = stats["territoryid"].map(growth)
        log(f"YoY growth computed for {prev} -> {last}")
    else:
        stats["yoy_growth"] = pd.NA

    df = territories.merge(stats, on="territoryid", how="left")
    save_feature_data(df, SHARED_FEATURES, "territory_features.csv")
    return df


if __name__ == "__main__":
    build_territory_features()
