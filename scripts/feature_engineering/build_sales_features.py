"""
build_sales_features.py

Enrich every sales order line with product, customer and calendar
attributes. This is the shared "fact table" that the other feature
scripts aggregate from.

Output: features/shared/sales_features.csv  (one row per order line)
"""

import pandas as pd

from scripts.feature_engineering.feature_utils import (
    SHARED_FEATURES,
    create_feature_directories,
    load_processed_data,
    log,
    save_feature_data,
    validate_columns,
)


def build_sales_features() -> pd.DataFrame:
    create_feature_directories()

    log("Loading processed sales, products and customers...")
    sales = load_processed_data("sales.csv", parse_dates=["orderdate"])
    products = load_processed_data("products.csv")
    customers = load_processed_data("customers.csv")

    validate_columns(sales, ["salesorderid", "orderdate", "customerid", "productid", "orderqty", "unitprice"])

    df = sales.copy()

    # ---- revenue & margin ------------------------------------------------
    df["revenue"] = df["linetotal"]
    df["gross_amount"] = df["orderqty"] * df["unitprice"]
    df["discount_amount"] = df["gross_amount"] - df["revenue"]
    df["has_discount"] = (df["unitpricediscount"] > 0).astype(int)

    product_cols = ["productid", "standardcost", "listprice", "category", "subcategory"]
    df = df.merge(products[product_cols], on="productid", how="left")
    df["cost"] = df["orderqty"] * df["standardcost"]
    df["gross_profit"] = df["revenue"] - df["cost"]

    # ---- customer --------------------------------------------------------
    df = df.merge(customers[["customerid", "customer_type"]], on="customerid", how="left")

    # ---- calendar --------------------------------------------------------
    df["order_month"] = df["orderdate"].dt.to_period("M").dt.to_timestamp()
    df["year"] = df["orderdate"].dt.year
    df["quarter"] = df["orderdate"].dt.quarter
    df["day_of_week"] = df["orderdate"].dt.dayofweek

    # ---- order context ---------------------------------------------------
    order_lines = df.groupby("salesorderid")["productid"].transform("count")
    df["lines_in_order"] = order_lines

    df = df.drop(columns=["standardcost", "listprice"])

    save_feature_data(df, SHARED_FEATURES, "sales_features.csv")
    return df


if __name__ == "__main__":
    build_sales_features()
