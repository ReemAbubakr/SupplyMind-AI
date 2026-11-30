import pandas as pd
import pytest

from scripts.feature_engineering.feature_utils import complete_month_range, validate_columns
from scripts.process_data import clean_customers, clean_sales, to_int_flag
from scripts.validate_data import run_checks


def test_to_int_flag_handles_postgres_and_csv_booleans():
    assert to_int_flag(pd.Series(["True", "False", "t", "f", "1", "0"])).tolist() == [1, 0, 1, 0, 1, 0]


def test_clean_sales_drops_invalid_lines_and_fills_line_total():
    sales = pd.DataFrame({
        "orderdate": ["2024-01-01"] * 3,
        "orderqty": [2, 0, 1],
        "unitprice": [10.0, 5.0, -1.0],
        "unitpricediscount": [0.5, 0.0, 0.0],
        "onlineorderflag": ["True", "False", "True"],
    })
    out = clean_sales(sales)
    assert len(out) == 1
    assert out["linetotal"].iloc[0] == pytest.approx(10.0)
    assert out["onlineorderflag"].iloc[0] == 1


def test_clean_customers_labels_stores():
    out = clean_customers(pd.DataFrame({"customerid": [1, 2], "storeid": [None, 7]}))
    assert out["customer_type"].tolist() == ["Individual", "Store"]


def test_complete_month_range_trims_partial_first_and_incomplete_last_months():
    months = pd.date_range("2023-01-01", periods=12, freq="MS")
    qty = pd.Series([10] + [100] * 9 + [40, 5], index=months)
    first, last = complete_month_range(qty, threshold=0.6)
    assert first == months[1]
    assert last == months[9]


def test_validate_columns_raises():
    with pytest.raises(ValueError):
        validate_columns(pd.DataFrame({"a": [1]}), ["a", "b"])


def _tables():
    return {
        "products": pd.DataFrame({"productid": [1, 2], "name": ["a", "b"], "standardcost": [1, 1], "listprice": [2, 2]}),
        "sales": pd.DataFrame({"salesorderid": [1], "salesorderdetailid": [1], "orderdate": ["2024-01-01"],
                               "customerid": [10], "productid": [1], "orderqty": [1], "unitprice": [2.0]}),
        "customers": pd.DataFrame({"customerid": [10], "territoryid": [1]}),
        "inventory": pd.DataFrame({"productid": [1], "locationid": [1], "quantity": [5]}),
        "territories": pd.DataFrame({"territoryid": [1], "name": ["X"]}),
    }


def test_validation_passes_clean_data():
    errors = [r for r in run_checks(_tables()) if r["level"] == "ERROR" and r["status"] == "FAIL"]
    assert errors == []


def test_validation_detects_orphan_foreign_key():
    tables = _tables()
    tables["sales"].loc[0, "productid"] = 999
    failed = [r["check"] for r in run_checks(tables) if r["status"] == "FAIL"]
    assert any("productid" in c and "products" in c for c in failed)
