"""Tests for the demand panel, feature leakage, backtest protocol and observed lead times."""

import numpy as np
import pandas as pd
import pytest

from experiments.backtest import Folds, bootstrap_wape_diff, run_backtest, train_rows, wape
from experiments.features import TARGET, build_features
from experiments.panel import AS_DATED, REBUCKETED, assign_months, build_panel
from models.inventory import optimise
from scripts.feature_engineering.build_inventory_dataset import add_lead_times

MONTHS = pd.date_range("2012-01-01", "2013-12-01", freq="MS")


def make_sales(day1_reseller_month: str | None = "2013-03-01") -> pd.DataFrame:
    """Two products, steady online sales and end-of-month reseller batches every month."""
    rows, order = [], 0
    for month in MONTHS:
        month_end = month + pd.offsets.MonthEnd(0)
        for pid in (1, 2):
            for _ in range(20):
                order += 1
                rows.append(dict(salesorderid=order, orderdate=month + pd.Timedelta(days=10), customerid=1000 + order % 50,
                                 onlineorderflag=1, productid=pid, orderqty=1, linetotal=10.0))
            order += 1
            date = month_end
            if day1_reseller_month and month == pd.Timestamp(day1_reseller_month) - pd.offsets.MonthBegin(1):
                date = pd.Timestamp(day1_reseller_month)           # batch keyed on the 1st of next month
            rows.append(dict(salesorderid=order, orderdate=date, customerid=7, onlineorderflag=0, productid=pid,
                             orderqty=30, linetotal=300.0))
    sales = pd.DataFrame(rows)
    sales["channel"] = np.where(sales["onlineorderflag"] == 1, "online", "reseller")
    return sales


def make_products(sell_end: dict | None = None) -> pd.DataFrame:
    sell_end = sell_end or {}
    return pd.DataFrame({
        "productid": [1, 2], "listprice": [100.0, 50.0], "standardcost": [60.0, 30.0], "daystomanufacture": [1, 0],
        "makeflag": [1, 0], "category": ["Bikes", "Clothing"], "subcategory": ["Road", "Jerseys"],
        "productmodelid": [10, 20], "sellstartdate": pd.Timestamp("2011-01-01"),
        "sellenddate": [pd.Timestamp(sell_end.get(1)) if 1 in sell_end else pd.NaT,
                        pd.Timestamp(sell_end.get(2)) if 2 in sell_end else pd.NaT],
    })


# ---------------------------------------------------------------- representation

def test_rebucketing_moves_only_reseller_day1_orders():
    sales = make_sales()
    moved = assign_months(sales, REBUCKETED) != assign_months(sales, AS_DATED)
    assert moved.sum() == 2                                                   # one batch per product
    assert (sales.loc[moved, "channel"] == "reseller").all()
    assert (assign_months(sales, REBUCKETED)[moved] == pd.Timestamp("2013-02-01")).all()


def test_rebucketed_panel_restores_the_month_and_as_dated_does_not():
    sales, products = make_sales(), make_products()
    as_dated = build_panel(AS_DATED, sales, products).set_index(["productid", "month"])["units"]
    rebucketed = build_panel(REBUCKETED, sales, products).set_index(["productid", "month"])["units"]
    feb, mar = pd.Timestamp("2013-02-01"), pd.Timestamp("2013-03-01")
    assert as_dated[(1, feb)] == 20 and as_dated[(1, mar)] == 80            # artefact: empty Feb, double Mar
    assert rebucketed[(1, feb)] == 50 and rebucketed[(1, mar)] == 50        # every month 20 online + 30 reseller


def test_missing_reseller_batch_at_the_end_is_an_incomplete_month():
    sales = make_sales(day1_reseller_month=None)
    sales = sales[~((sales["channel"] == "reseller") & (sales["orderdate"] >= "2013-12-01"))]  # last batch missing
    panel = build_panel(REBUCKETED, sales, make_products())
    assert panel["month"].max() == pd.Timestamp("2013-11-01")


def test_lifecycle_rows_continue_until_sell_end_with_zero_demand():
    sales = make_sales(day1_reseller_month=None)
    sales = sales[~((sales["productid"] == 2) & (sales["orderdate"] >= "2013-06-01"))]   # product 2 stops selling
    panel = build_panel(REBUCKETED, sales, make_products(sell_end={2: "2013-09-15"}))
    p2 = panel[panel["productid"] == 2].set_index("month")["units"]
    assert p2.index.max() == pd.Timestamp("2013-09-01")                     # kept until its SellEndDate
    assert (p2.loc["2013-06-01":] == 0).all()                               # zeros after the last sale are in


# ---------------------------------------------------------------- leakage

def test_features_at_origin_do_not_change_when_the_future_changes():
    sales, products = make_sales(day1_reseller_month=None), make_products()
    base = build_features(build_panel(REBUCKETED, sales, products), products=products)
    future = sales["orderdate"] >= "2013-07-01"
    changed = sales.copy()
    changed.loc[future, "orderqty"] = changed.loc[future, "orderqty"] * 5
    other = build_features(build_panel(REBUCKETED, changed, products), products=products)

    origin = pd.Timestamp("2013-05-01")                                      # target month 2013-06: still unchanged
    cols = [c for c in base.columns if c not in ("month", "productid", "target_month", "category", "subcategory")]
    a = base[base["month"] == origin].set_index("productid")[cols]
    b = other[other["month"] == origin].set_index("productid")[cols]
    pd.testing.assert_frame_equal(a, b)


def test_training_rows_only_contain_targets_known_at_the_origin():
    products = make_products()
    df = build_features(build_panel(REBUCKETED, make_sales(), products), products=products)
    origin = pd.Timestamp("2013-06-01")
    train = train_rows(df, origin)
    assert train["target_month"].max() <= origin
    assert train[TARGET].notna().all()


def test_backtest_never_passes_future_rows_to_the_forecaster():
    products = make_products()
    df = build_features(build_panel(REBUCKETED, make_sales(), products), products=products)
    folds = Folds.for_panel(df)
    seen = []

    def spy(train, rows):
        seen.append((train["target_month"].max(), rows["month"].iloc[0]))
        return rows["lag0"].to_numpy()

    run_backtest(df, spy, folds, "all")
    assert all(latest_target <= origin for latest_target, origin in seen)
    assert set(folds.validation).isdisjoint(folds.test) and max(folds.validation) < min(folds.test)


def test_bootstrap_diff_is_negative_when_a_is_better():
    rng = np.random.default_rng(0)
    rows = pd.DataFrame({"month": pd.Timestamp("2013-01-01"), "productid": range(200),
                         "actual": rng.integers(10, 50, 200).astype(float)})
    a = rows.assign(prediction=rows["actual"] * 1.05)
    b = rows.assign(prediction=rows["actual"] * 1.40)
    result = bootstrap_wape_diff(a, b)
    assert result["diff"] == pytest.approx(wape(a["actual"], a["prediction"]) - wape(b["actual"], b["prediction"]))
    assert result["ci_high"] < 0


# ---------------------------------------------------------------- lead times

def test_observed_lead_times_replace_the_rule():
    df = pd.DataFrame({"productid": [1, 2, 3], "makeflag": [1, 0, 1], "daystomanufacture": [4, 0, 1]})
    lead = pd.DataFrame({"productid": [1, 2], "production_days_p50": [12.0, np.nan],
                         "production_days_p90": [24.8, np.nan], "vendor_lead_days": [np.nan, 25.0]})
    out = add_lead_times(df, lead).set_index("productid")
    assert out.loc[1, "lead_time_days"] == 12 and out.loc[1, "lead_time_std_days"] == pytest.approx(12.8 / 1.2816)
    assert out.loc[2, "lead_time_days"] == 25 and out.loc[2, "lead_time_std_days"] == 0
    assert out.loc[3, "lead_time_source"] == "rule" and out.loc[3, "lead_time_days"] == 1 + 14


def test_lead_time_variability_raises_safety_stock():
    from tests.test_models import inventory_row
    steady = pd.DataFrame([inventory_row(productid=1, lead_time_std_days=0.0)])
    variable = pd.DataFrame([inventory_row(productid=1, lead_time_std_days=10.0)])
    assert optimise(variable)["safety_stock"].iloc[0] > optimise(steady)["safety_stock"].iloc[0]
