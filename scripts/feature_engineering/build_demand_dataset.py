"""
build_demand_dataset.py

Monthly demand per product — the input for scripts/forecasting/.

Only *complete* months are kept: the partial first month, the
incomplete trailing months at the end of AdventureWorks and, on a live
database, the month still in progress are removed
(see feature_utils.complete_month_range).

Outputs:
    features/demand/monthly_product_demand.csv   month, productid, quantity_sold, sales, orders
    features/demand/monthly_total_demand.csv     company-wide monthly totals (all months, flagged)
"""

import pandas as pd

from scripts.feature_engineering.feature_utils import (
    DEMAND_FEATURES,
    SHARED_FEATURES,
    complete_month_range,
    load_feature_data,
    log,
    save_feature_data,
)


def build_demand_dataset() -> pd.DataFrame:
    log("Loading enriched sales...")
    sales = load_feature_data(SHARED_FEATURES, "sales_features.csv", parse_dates=["order_month", "orderdate"])

    totals = sales.groupby("order_month").agg(
        quantity_sold=("orderqty", "sum"),
        sales=("revenue", "sum"),
        orders=("salesorderid", "nunique"),
    )
    first_month, last_month = complete_month_range(totals["quantity_sold"],
                                                   last_order_date=sales["orderdate"].max())
    log(f"Complete months: {first_month.date()} -> {last_month.date()}")

    excluded = [m.date().isoformat() for m in totals.index if m < first_month or m > last_month]
    if excluded:
        log(f"Excluded incomplete months: {excluded}")

    totals["is_complete"] = ((totals.index >= first_month) & (totals.index <= last_month)).astype(int)
    totals = totals.reset_index().rename(columns={"order_month": "month"})
    save_feature_data(totals, DEMAND_FEATURES, "monthly_total_demand.csv")

    window = sales[(sales["order_month"] >= first_month) & (sales["order_month"] <= last_month)]
    demand = window.groupby(["order_month", "productid"]).agg(
        quantity_sold=("orderqty", "sum"),
        sales=("revenue", "sum"),
        orders=("salesorderid", "nunique"),
    ).reset_index().rename(columns={"order_month": "month"})

    demand = demand.sort_values(["productid", "month"]).reset_index(drop=True)
    log(f"Product-month rows: {len(demand):,}; products: {demand['productid'].nunique()}")
    save_feature_data(demand, DEMAND_FEATURES, "monthly_product_demand.csv")
    return demand


if __name__ == "__main__":
    build_demand_dataset()
