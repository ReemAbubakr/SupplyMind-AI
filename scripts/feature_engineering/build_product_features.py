"""
build_product_features.py

Product master data + lifetime sales behaviour.

Output: features/products/product_features.csv  (one row per product)
"""

import numpy as np
import pandas as pd

from scripts.feature_engineering.feature_utils import (
    PRODUCT_FEATURES,
    SHARED_FEATURES,
    load_feature_data,
    load_processed_data,
    log,
    save_feature_data,
)


def build_product_features() -> pd.DataFrame:
    log("Loading products and enriched sales...")
    products = load_processed_data("products.csv")
    sales = load_feature_data(SHARED_FEATURES, "sales_features.csv", parse_dates=["orderdate", "order_month"])

    stats = sales.groupby("productid").agg(
        total_quantity=("orderqty", "sum"),
        total_revenue=("revenue", "sum"),
        total_profit=("gross_profit", "sum"),
        order_count=("salesorderid", "nunique"),
        customer_count=("customerid", "nunique"),
        avg_unit_price=("unitprice", "mean"),
        avg_discount=("unitpricediscount", "mean"),
        online_share=("onlineorderflag", "mean"),
        first_sale=("orderdate", "min"),
        last_sale=("orderdate", "max"),
        active_months=("order_month", "nunique"),
    ).reset_index()

    monthly = sales.groupby(["productid", "order_month"])["orderqty"].sum()
    variability = monthly.groupby("productid").agg(["mean", "std"])
    stats["avg_monthly_quantity"] = stats["productid"].map(variability["mean"])
    stats["demand_cv"] = stats["productid"].map(variability["std"] / variability["mean"])

    df = products.merge(stats, on="productid", how="left")

    numeric_fill = [
        "total_quantity", "total_revenue", "total_profit", "order_count",
        "customer_count", "active_months", "avg_monthly_quantity",
    ]
    df[numeric_fill] = df[numeric_fill].fillna(0)

    df["has_sales"] = (df["total_quantity"] > 0).astype(int)
    df["margin"] = np.where(df["listprice"] > 0, (df["listprice"] - df["standardcost"]) / df["listprice"], np.nan)
    df["price_band"] = pd.cut(
        df["listprice"], bins=[-0.01, 0, 50, 500, 1500, np.inf],
        labels=["Free/Component", "Low", "Medium", "High", "Premium"],
    ).astype(str)
    df["revenue_rank"] = df["total_revenue"].rank(ascending=False, method="min").astype(int)

    # ABC classification by revenue (A = top 80%, B = next 15%, C = rest)
    sold = df[df["total_revenue"] > 0].sort_values("total_revenue", ascending=False)
    cumulative = sold["total_revenue"].cumsum() / sold["total_revenue"].sum()
    abc = pd.Series(np.select([cumulative <= 0.80, cumulative <= 0.95], ["A", "B"], "C"), index=sold.index)
    df["abc_class"] = abc.reindex(df.index).fillna("N/A")

    log(f"ABC classes: {df['abc_class'].value_counts().to_dict()}")
    save_feature_data(df, PRODUCT_FEATURES, "product_features.csv")
    return df


if __name__ == "__main__":
    build_product_features()
