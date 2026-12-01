"""
Product x month demand panel, with the demand representation as an explicit, testable choice.

Representation options (see docs/Database_Analysis.md section 4):

    rebucket_reseller_day1
        Reseller orders run on a quarterly cycle and are keyed on the last day of a month,
        but some batches are dated the 1st of the following month (e.g. 2014-03-01 is the
        cohort that last ordered on 2013-11-30). With this option, reseller orders dated
        the 1st are assigned to the previous month, i.e. to the replenishment cycle they
        close. Online orders are never moved.

    complete months per channel
        A month is complete only if *both* channels are complete. Each channel's monthly
        units go through feature_utils.complete_month_range, so a truncated reseller
        batch at the end of the data is detected even when online orders look normal.

Lifecycle (row existence uses only information available at month t):
    - a product enters the panel in the month of its first sale
    - it leaves after its SellEndDate month (known once reached) or, if it kept selling
      after the SellEndDate, after its last sale; otherwise it stays until the panel end
    - months without sales inside that window are zero demand
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config.config import PROCESSED_DIR
from scripts.feature_engineering.feature_utils import complete_month_range

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class PanelConfig:
    """Demand representation choices. `name` identifies the representation in results."""

    rebucket_reseller_day1: bool = True
    channel_complete_months: bool = True
    keep_lifecycle_zeros: bool = True

    @property
    def name(self) -> str:
        return ("rebucketed" if self.rebucket_reseller_day1 else "as-dated") + (
            "" if self.channel_complete_months else "+total-complete")


AS_DATED = PanelConfig(rebucket_reseller_day1=False)
REBUCKETED = PanelConfig(rebucket_reseller_day1=True)


def load_sales() -> pd.DataFrame:
    """Order lines with the columns the panel needs."""
    sales = pd.read_csv(PROCESSED_DIR / "sales.csv", parse_dates=["orderdate"],
                        usecols=["salesorderid", "orderdate", "customerid", "onlineorderflag",
                                 "productid", "orderqty", "linetotal"])
    sales["channel"] = np.where(sales["onlineorderflag"] == 1, "online", "reseller")
    return sales


def load_products() -> pd.DataFrame:
    return pd.read_csv(PROCESSED_DIR / "products.csv", parse_dates=["sellstartdate", "sellenddate"])


def assign_months(sales: pd.DataFrame, config: PanelConfig) -> pd.Series:
    """Demand month of every order line under `config`."""
    month = sales["orderdate"].dt.to_period("M").dt.to_timestamp()
    if config.rebucket_reseller_day1:
        moved = (sales["channel"] == "reseller") & (sales["orderdate"].dt.day == 1)
        month = month.where(~moved, month - pd.offsets.MonthBegin(1))
    return month


def complete_window(sales: pd.DataFrame, config: PanelConfig) -> tuple[pd.Timestamp, pd.Timestamp]:
    """First and last complete month (both channels complete when configured)."""
    last_order = sales["orderdate"].max()
    if not config.channel_complete_months:
        totals = sales.groupby("month")["orderqty"].sum()
        return complete_month_range(totals, last_order_date=last_order)

    starts, ends = [], []
    for _, group in sales.groupby("channel"):
        totals = group.groupby("month")["orderqty"].sum()
        # every month of the data must be present, otherwise a missing month reads as complete
        totals = totals.reindex(pd.date_range(sales["month"].min(), sales["month"].max(), freq="MS"), fill_value=0)
        first, last = complete_month_range(totals, last_order_date=last_order)
        starts.append(first)
        ends.append(last)
    return max(starts), min(ends)


def build_panel(config: PanelConfig = REBUCKETED, sales: pd.DataFrame | None = None,
                products: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Product x month panel: one row per product per month of its selling life.

    Columns: month, productid, units, units_reseller, units_online, orders,
    reseller_customers (distinct resellers buying the product that month).
    """
    sales = load_sales() if sales is None else sales.copy()
    products = load_products() if products is None else products
    sales["month"] = assign_months(sales, config)

    first_month, last_month = complete_window(sales, config)
    log.info("[%s] complete months %s -> %s", config.name, first_month.date(), last_month.date())
    sales = sales[(sales["month"] >= first_month) & (sales["month"] <= last_month)]

    by_channel = (sales.pivot_table(index=["productid", "month"], columns="channel", values="orderqty",
                                    aggfunc="sum", fill_value=0)
                  .reindex(columns=["reseller", "online"], fill_value=0)
                  .rename(columns={"reseller": "units_reseller", "online": "units_online"}))
    orders = sales.groupby(["productid", "month"]).agg(orders=("salesorderid", "nunique"),
                                                        revenue=("linetotal", "sum"))
    resellers = (sales[sales["channel"] == "reseller"].groupby(["productid", "month"])["customerid"]
                 .nunique().rename("reseller_customers"))
    observed = by_channel.join(orders).join(resellers).fillna({"reseller_customers": 0}).reset_index()

    months = pd.date_range(first_month, last_month, freq="MS")
    sell_end = products.set_index("productid")["sellenddate"].dt.to_period("M").dt.to_timestamp()
    frames = []
    for pid, group in observed.groupby("productid"):
        start = group["month"].min()
        end = last_month
        if config.keep_lifecycle_zeros and pd.notna(sell_end.get(pid)):
            end = min(last_month, max(sell_end[pid], group["month"].max()))
        elif not config.keep_lifecycle_zeros:
            end = group["month"].max()
        index = months[(months >= start) & (months <= end)]
        frame = group.set_index("month").reindex(index).drop(columns="productid")
        frame.index.name = "month"
        frames.append(frame.fillna(0).assign(productid=pid).reset_index())

    panel = pd.concat(frames, ignore_index=True)
    panel["units"] = panel["units_reseller"] + panel["units_online"]
    int_cols = ["units", "units_reseller", "units_online", "orders", "reseller_customers"]
    panel[int_cols] = panel[int_cols].astype(int)
    panel = panel.sort_values(["productid", "month"]).reset_index(drop=True)
    panel.attrs.update(representation=config.name, first_month=first_month, last_month=last_month)
    return panel[["month", "productid"] + int_cols + ["revenue"]]


def reseller_cohorts(config: PanelConfig = REBUCKETED, sales: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Reseller product purchases per (customer, product, month): the raw material for
    "who is due to re-order" features (resellers re-order on a 3-month cycle).
    """
    sales = load_sales() if sales is None else sales.copy()
    sales = sales[sales["channel"] == "reseller"]
    sales["month"] = assign_months(sales, config)
    return sales.groupby(["customerid", "productid", "month"], as_index=False)["orderqty"].sum()
