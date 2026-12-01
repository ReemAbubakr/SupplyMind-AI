"""
Leakage-safe features for one-step-ahead demand forecasting on the product x month panel.

A row is (product, origin month t). Every feature uses data up to and including month t
(month t is complete when the forecast for t+h is made). The target is units at t+h.

Feature groups (lists below) are kept separate so experiments can add or drop a group
and the registry records exactly which groups a model used.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from scripts.forecasting.demand_panel import load_products

TARGET = "target"


def _lags(g: pd.core.groupby.SeriesGroupBy, lags) -> dict:
    return {lag: g.shift(lag) for lag in lags}


def build_features(panel: pd.DataFrame, horizon: int = 1, products: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return the panel with feature columns and `target` (NaN where t+h is beyond the data)."""
    products = load_products() if products is None else products
    df = panel.sort_values(["productid", "month"]).reset_index(drop=True).copy()
    by = df.groupby("productid", sort=False)

    # ---- own demand -------------------------------------------------------------
    for col, prefix in [("units", "lag"), ("units_reseller", "r_lag"), ("units_online", "o_lag")]:
        g = by[col]
        for k in range(0, 9 if col != "units_online" else 6):
            df[f"{prefix}{k}"] = g.shift(k)
    for w in (3, 6, 12):
        df[f"mean{w}"] = by["units"].transform(lambda s: s.rolling(w, min_periods=1).mean())
    df["std6"] = by["units"].transform(lambda s: s.rolling(6, min_periods=2).std())
    df["ewm"] = by["units"].transform(lambda s: s.ewm(alpha=0.5, adjust=False).mean())
    df["o_mean3"] = by["units_online"].transform(lambda s: s.rolling(3, min_periods=1).mean())
    df["expanding_mean"] = by["units"].transform(lambda s: s.expanding().mean())

    # ---- reseller cycle: resellers re-order every 3 months -----------------------
    # The resellers who bought at t-2 are due again at t+1 (for horizon 1).
    shift_due = 3 - horizon
    df["r_due"] = by["units_reseller"].shift(shift_due) if shift_due >= 0 else np.nan
    df["rc_due"] = by["reseller_customers"].shift(shift_due) if shift_due >= 0 else np.nan
    cyc = [by["units_reseller"].shift(shift_due + 3 * i) for i in range(3)]
    df["r_cycle_mean"] = pd.concat(cyc, axis=1).mean(axis=1)
    df["rc_lag0"] = df["reseller_customers"]

    # ---- intermittency and lifecycle (history up to t) ----------------------------
    df["age"] = by.cumcount()                                    # months since first sale
    nonzero = (df["units"] > 0).astype(int)
    df["nonzero_months"] = nonzero.groupby(df["productid"]).cumsum()
    df["zero_share"] = 1 - df["nonzero_months"] / (df["age"] + 1)
    last_sale = df["month"].where(df["units"] > 0).groupby(df["productid"]).ffill()
    df["months_since_sale"] = ((df["month"].dt.year - last_sale.dt.year) * 12
                               + (df["month"].dt.month - last_sale.dt.month))
    sizes = df["units"].where(df["units"] > 0)
    df["size_cv"] = (sizes.groupby(df["productid"]).transform(lambda s: s.expanding().std())
                     / sizes.groupby(df["productid"]).transform(lambda s: s.expanding().mean()))

    # ---- product attributes (static, known in advance) ---------------------------
    attrs = products[["productid", "listprice", "standardcost", "daystomanufacture", "makeflag",
                      "category", "subcategory", "productmodelid"]].copy()
    attrs["log_listprice"] = np.log1p(attrs["listprice"])
    for col in ["category", "subcategory"]:
        attrs[f"{col}_code"] = attrs[col].astype("category").cat.codes
    attrs["model_code"] = attrs["productmodelid"].fillna(-1).astype(int)
    df = df.merge(attrs.drop(columns=["listprice"]), on="productid", how="left")

    # ---- hierarchy: siblings' demand at t (sum over the group, same month) ----------
    for level, key in [("sub", "subcategory"), ("mdl", "productmodelid"), ("cat", "category")]:
        grp = df.groupby([key, "month"])
        df[f"{level}_units"] = grp["units"].transform("sum")
        df[f"{level}_products"] = grp["units"].transform("size")
        df[f"{level}_r_due"] = grp["r_due"].transform("sum")
    df["share_sub"] = df["mean3"] / (df.groupby(["subcategory", "month"])["mean3"].transform("sum") + 1e-9)

    # ---- company level at t ------------------------------------------------------------
    month_tot = df.groupby("month")[["units_online", "units_reseller"]].sum()
    df["co_online"] = df["month"].map(month_tot["units_online"])
    df["co_reseller_due"] = df["month"].map(df.groupby("month")["r_due"].sum())

    # ---- calendar of the TARGET month --------------------------------------------------
    target_month = df["month"] + pd.DateOffset(months=horizon)
    df["target_month"] = target_month
    df["t_moy"] = target_month.dt.month
    df["t_phase"] = target_month.dt.month % 3                  # position in the quarterly cycle

    # ---- legacy (current production) feature names -------------------------------------
    df["quantity_sold"] = df["lag0"]
    df["sales"] = df["revenue"]
    for k in (1, 2, 3, 6):
        df[f"demand_lag_{k}"] = df[f"lag{k}"]
    for w in (3, 6):
        shifted = by["units"].shift(1)
        df[f"demand_rolling_mean_{w}"] = shifted.groupby(df["productid"]).transform(lambda s: s.rolling(w).mean())
        df[f"demand_rolling_std_{w}"] = shifted.groupby(df["productid"]).transform(lambda s: s.rolling(w).std())
        df[f"demand_mean_{w}_incl"] = by["units"].transform(lambda s: s.rolling(w).mean())
    df["demand_expanding_mean"] = df["expanding_mean"]
    df["months_since_first_sale"] = df["age"]
    df["demand_trend_3"] = df["demand_mean_3_incl"] - df["demand_rolling_mean_6"]
    df["month_sin"] = np.sin(2 * np.pi * df["month"].dt.month / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["month"].dt.month / 12)
    df["quarter"] = df["month"].dt.quarter
    df["category_code_legacy"] = df["category_code"]
    level = df["demand_mean_6_incl"] + 1
    for col in ["quantity_sold", "demand_lag_1", "demand_lag_2", "demand_lag_3", "demand_lag_6",
                "demand_mean_3_incl", "demand_rolling_std_6"]:
        df[f"ratio_{col}"] = df[col] / level

    # ---- target ----------------------------------------------------------------------------
    df[TARGET] = df.groupby("productid")["units"].shift(-horizon)
    # the target month must exist in the product's panel (it is past the data otherwise)
    return df


# Feature groups -------------------------------------------------------------------------------

LEGACY = [
    "quantity_sold", "sales", "orders",
    "demand_lag_1", "demand_lag_2", "demand_lag_3", "demand_lag_6",
    "demand_rolling_mean_3", "demand_rolling_mean_6", "demand_rolling_std_3", "demand_rolling_std_6",
    "demand_mean_3_incl", "demand_mean_6_incl", "demand_expanding_mean",
    "months_since_first_sale", "demand_trend_3", "month_sin", "month_cos", "quarter",
    "log_listprice", "standardcost", "daystomanufacture", "category_code_legacy",
    "ratio_quantity_sold", "ratio_demand_lag_1", "ratio_demand_lag_2", "ratio_demand_lag_3",
    "ratio_demand_lag_6", "ratio_demand_mean_3_incl", "ratio_demand_rolling_std_6",
]

OWN = [f"lag{k}" for k in range(6)] + ["mean3", "mean6", "mean12", "std6", "ewm", "expanding_mean"]
CHANNEL = [f"r_lag{k}" for k in range(6)] + [f"o_lag{k}" for k in range(6)] + ["o_mean3", "rc_lag0"]
CYCLE = ["r_due", "rc_due", "r_cycle_mean", "t_phase"]
LIFECYCLE = ["age", "zero_share", "months_since_sale", "size_cv", "nonzero_months"]
PRODUCT = ["log_listprice", "standardcost", "daystomanufacture", "makeflag", "category_code",
           "subcategory_code"]
HIERARCHY = ["sub_units", "sub_products", "sub_r_due", "mdl_units", "mdl_r_due", "cat_units", "share_sub",
             "co_online", "co_reseller_due"]
CALENDAR = ["t_moy"]

GROUPS = {"own": OWN, "channel": CHANNEL, "cycle": CYCLE, "lifecycle": LIFECYCLE, "product": PRODUCT,
          "hierarchy": HIERARCHY, "calendar": CALENDAR}


def feature_list(groups) -> list[str]:
    cols: list[str] = []
    for g in groups:
        cols += [c for c in GROUPS[g] if c not in cols]
    return cols
