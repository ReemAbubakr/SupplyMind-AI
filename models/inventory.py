"""
Phase 7 — Inventory Optimization

Turn demand forecasts into stock decisions for every product.

For each product (all quantities in units, time in months):

    D      forecast demand next month (ML forecast; falls back to the
           12-month average for products the model cannot forecast)
    sigma  demand uncertainty: from the forecast's own past errors when
           available (models/intervals.py), otherwise the 12-month standard deviation
    L      lead time in months: observed work-order duration (manufactured) or vendor
           lead time (purchased); DaysToManufacture + procurement days if not observed
    sigma_L lead-time standard deviation (work-order p90 - p50 spread)

    Safety stock    SS  = z * sqrt(L * sigma^2 + D^2 * sigma_L^2)
    Reorder point   ROP = D * L + SS
    EOQ                 = sqrt(2 * annual demand * ordering cost / holding cost)

Status rules (first match wins):
    Component       not a finished good (FinishedGoodsFlag = 0): consumed via
                    the bill of materials, not sold -> out of scope for
                    sales-driven planning
    Discontinued    SellEndDate set: never reorder; any stock is clearance
    Stockout Risk   stock < SS                           -> order now, High
    Reorder         stock <= ROP                         -> order, Medium/High
    Dead Stock      stock > 0, no demand in 12 months    -> clear stock, Low/Medium
    Overstock       cover > OVERSTOCK_MONTHS_OF_COVER    -> pause orders, Low
    Inactive        no stock and no demand
    Healthy         otherwise

Outputs
    outputs/inventory/inventory_recommendations.csv
    outputs/inventory/alerts.csv
    outputs/inventory/metrics.json
    reports/inventory_results.md

    python -m models.inventory
"""

import numpy as np
import pandas as pd
from scipy.stats import norm

from config.config import (
    FEATURE_DIR,
    FORECAST_INTERVAL,
    HOLDING_COST_RATE,
    ORDERING_COST,
    OUTPUT_DIR,
    OVERSTOCK_MONTHS_OF_COVER,
    SERVICE_LEVEL_Z,
)
from models.utils import df_to_markdown, save_metrics, save_output, write_report

INVENTORY_DATASET = FEATURE_DIR / "inventory" / "inventory_dataset.csv"
FORECAST_PATH = OUTPUT_DIR / "forecasting" / "demand_forecast.csv"
TEST_PREDICTIONS_PATH = OUTPUT_DIR / "forecasting" / "test_predictions.csv"

DAYS_PER_MONTH = 30.4


def load_inputs() -> pd.DataFrame:
    df = pd.read_csv(INVENTORY_DATASET)
    if FORECAST_PATH.exists():
        forecast = pd.read_csv(FORECAST_PATH)
        columns = ["productid", "forecast_quantity", "lower_bound", "upper_bound", "safety_sigma"]
        forecast = forecast[[c for c in columns if c in forecast]]      # files from older runs have no safety_sigma
        df = df.merge(forecast, on="productid", how="left")
    else:
        print("No demand forecast found — using historical averages only.")
        df[["forecast_quantity", "lower_bound", "upper_bound"]] = np.nan
    return df


def interval_sigma(lower: pd.Series, upper: pd.Series) -> pd.Series:
    """Std dev implied by a central prediction interval (normal approximation)."""
    low_q, high_q = FORECAST_INTERVAL
    z_width = norm.ppf(high_q) - norm.ppf(low_q)
    return (upper - lower) / z_width


def forecast_sigma(df: pd.DataFrame) -> pd.Series:
    """Demand uncertainty of a forecast: the calibrated value, or the interval's width in older files."""
    from_interval = interval_sigma(df["lower_bound"], df["upper_bound"])
    return df["safety_sigma"].fillna(from_interval) if "safety_sigma" in df else from_interval


def backtest_service_level(path=TEST_PREDICTIONS_PATH) -> dict:
    """
    Check the safety-stock rule on the forecasting test months: how often is
    actual demand <= forecast + z * sigma (sigma as known in that month)?
    Target = norm.cdf(z), e.g. 95.1% for z = 1.65. One month of demand, before
    lead-time scaling, so it isolates how well the uncertainty is sized.
    """
    if not path.exists():
        return {}
    t = pd.read_csv(path)
    if not {"lower_bound", "upper_bound"} <= set(t.columns):
        return {}
    buffer = SERVICE_LEVEL_Z * forecast_sigma(t)
    covered = t["actual"] <= t["prediction_model"] + buffer
    small = t["prediction_model"] < t["prediction_model"].median()
    return {
        "target": float(norm.cdf(SERVICE_LEVEL_Z)),
        "achieved": float(covered.mean()),
        "achieved_small_products": float(covered[small].mean()),
        "achieved_large_products": float(covered[~small].mean()),
        "buffer_units_vs_forecast": float(buffer.sum() / t["prediction_model"].sum()),
        "product_months": int(len(t)),
    }


def optimise(df: pd.DataFrame, service_level_z: float = SERVICE_LEVEL_Z, vendor_delay_days: float = 0) -> pd.DataFrame:
    """
    Stock policy per product. The two parameters are for what-if questions: another service level, or
    purchased products (makeflag 0) arriving `vendor_delay_days` later than usual.
    """
    df = df.copy()
    if vendor_delay_days:
        df["lead_time_days"] = df["lead_time_days"] + np.where(df["makeflag"] == 0, vendor_delay_days, 0)

    has_forecast = df["forecast_quantity"].notna()
    df["demand_source"] = np.where(has_forecast, "ML forecast", "12-month average")
    df["forecast_demand"] = df["forecast_quantity"].fillna(df["avg_monthly_demand"])

    df["demand_sigma"] = np.where(
        has_forecast,
        forecast_sigma(df),
        df["std_monthly_demand"],
    )
    df["demand_sigma"] = df["demand_sigma"].fillna(0)

    lead_months = df["lead_time_days"] / DAYS_PER_MONTH
    # Demand and lead-time uncertainty: z * sqrt(L * sigma_D^2 + D^2 * sigma_L^2).
    # With sigma_L = 0 (purchased items, or no lead-time data) this is z * sigma_D * sqrt(L).
    lead_sigma = df.get("lead_time_std_days", pd.Series(0.0, index=df.index)).fillna(0) / DAYS_PER_MONTH
    df["safety_stock"] = np.ceil(service_level_z * np.sqrt(
        lead_months * df["demand_sigma"] ** 2 + (df["forecast_quantity"].fillna(df["avg_monthly_demand"]) * lead_sigma) ** 2))
    df["reorder_point"] = np.ceil(df["forecast_demand"] * lead_months + df["safety_stock"])

    annual_demand = df["forecast_demand"] * 12
    holding_cost = HOLDING_COST_RATE * df["standardcost"]
    eoq = np.sqrt(2 * annual_demand * ORDERING_COST / holding_cost.where(holding_cost > 0))
    # Zero-cost items: fall back to one month of demand
    df["eoq"] = np.ceil(eoq.fillna(df["forecast_demand"])).clip(lower=0)

    df["months_of_cover"] = np.where(
        df["forecast_demand"] > 0, df["current_stock"] / df["forecast_demand"], np.inf
    )

    stock = df["current_stock"]
    demand = df["forecast_demand"]
    no_demand = (df["months_with_demand"] == 0) & (demand <= 0)

    component = df["finishedgoodsflag"] == 0
    discontinued = df["is_active"] == 0

    conditions = [
        component,
        discontinued & (stock > 0),
        discontinued,
        (demand > 0) & (stock < df["safety_stock"]),
        (demand > 0) & (stock <= df["reorder_point"]),
        no_demand & (stock > 0),
        (demand > 0) & (df["months_of_cover"] > OVERSTOCK_MONTHS_OF_COVER),
        no_demand & (stock == 0),
    ]
    statuses = ["Component", "Discontinued", "Inactive", "Stockout Risk", "Reorder",
                "Dead Stock", "Overstock", "Inactive"]
    df["status"] = np.select(conditions, statuses, default="Healthy")

    needs_order = df["status"].isin(["Stockout Risk", "Reorder"])
    df["recommended_order"] = np.where(
        needs_order, np.ceil(np.maximum(df["reorder_point"] + df["eoq"] - stock, 0)), 0
    ).astype(int)

    target_max = df["reorder_point"] + df["eoq"]
    df["excess_units"] = np.select(
        [df["status"] == "Discontinued", df["status"].isin(["Overstock", "Dead Stock"])],
        [stock, np.maximum(stock - target_max, 0)],
        default=0,
    )
    df["excess_value"] = df["excess_units"] * df["standardcost"]
    df["order_value"] = df["recommended_order"] * df["standardcost"]

    lead_cover = df["months_of_cover"] < lead_months
    df["priority"] = np.select(
        [
            df["status"] == "Stockout Risk",
            (df["status"] == "Reorder") & lead_cover,
            df["status"] == "Reorder",
            df["status"].isin(["Dead Stock", "Discontinued"]) & (df["excess_value"] > 10_000),
        ],
        ["High", "High", "Medium", "Medium"],
        default="Low",
    )

    df["reason"] = df.apply(reason_text, axis=1)
    df["agrees_with_aw_reorder_point"] = (
        (stock <= df["reorderpoint"]) == needs_order
    ).astype(int)
    if df["reorderpoint"].isna().any():         # the source system has no reorder point to compare with
        df["agrees_with_aw_reorder_point"] = df["agrees_with_aw_reorder_point"].where(df["reorderpoint"].notna())
    return df


WHAT_IF_SERVICE_LEVELS = (0.80, 0.995)
WHAT_IF_MAX_DELAY = 90


def what_if(service_level: float | None = None, vendor_delay_days: int = 0, df: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    The current plan next to a scenario, one row per product. Nothing is saved. `service_level` is the target
    share of cycles without a stockout (None = the current setting).
    """
    if service_level is not None and not WHAT_IF_SERVICE_LEVELS[0] <= service_level <= WHAT_IF_SERVICE_LEVELS[1]:
        raise ValueError(f"service_level must be between {WHAT_IF_SERVICE_LEVELS[0]} and {WHAT_IF_SERVICE_LEVELS[1]}")
    if not 0 <= vendor_delay_days <= WHAT_IF_MAX_DELAY:
        raise ValueError(f"vendor_delay_days must be between 0 and {WHAT_IF_MAX_DELAY}")
    df = load_inputs() if df is None else df
    z = SERVICE_LEVEL_Z if service_level is None else float(norm.ppf(service_level))
    changing = ["status", "priority", "safety_stock", "reorder_point", "recommended_order", "order_value", "excess_value"]
    now = optimise(df)
    then = optimise(df, z, vendor_delay_days)
    result = now[["productid", "name", "category", "makeflag", "current_stock", "forecast_demand", *changing]].copy()
    for column in changing:
        result[f"new_{column}"] = then[column].to_numpy()
    result["order_change"] = result["new_recommended_order"] - result["recommended_order"]
    return result


def reason_text(row) -> str:
    demand = f"{row['forecast_demand']:.0f}/month ({row['demand_source']})"
    if row["status"] == "Stockout Risk":
        return (f"Stock {row['current_stock']:.0f} is below safety stock {row['safety_stock']:.0f}; "
                f"expected demand {demand}, lead time {row['lead_time_days']:.0f} days.")
    if row["status"] == "Reorder":
        return (f"Stock {row['current_stock']:.0f} at/below reorder point {row['reorder_point']:.0f}; "
                f"order {row['recommended_order']} units (EOQ {row['eoq']:.0f}).")
    if row["status"] == "Overstock":
        return (f"{row['months_of_cover']:.1f} months of cover at {demand}; "
                f"{row['excess_units']:.0f} units above target.")
    if row["status"] == "Dead Stock":
        return f"No sales in 12 months; {row['current_stock']:.0f} units (${row['current_stock'] * row['standardcost']:,.0f}) held."
    if row["status"] == "Inactive":
        return "No stock and no recent demand."
    if row["status"] == "Component":
        return "Manufacturing component: demand comes from the bill of materials, not sales orders."
    if row["status"] == "Discontinued":
        return (f"Discontinued product still holding {row['current_stock']:.0f} units "
                f"(${row['current_stock'] * row['standardcost']:,.0f}); do not reorder, clear stock.")
    return f"Stock {row['current_stock']:.0f} covers {row['months_of_cover']:.1f} months at {demand}."


def build_alerts(df: pd.DataFrame) -> pd.DataFrame:
    """Alerts in the shape of the ai.AIAlert table."""
    severity = {"Stockout Risk": "Critical", "Reorder": "Warning", "Dead Stock": "Info",
                "Overstock": "Info", "Discontinued": "Info"}
    alerts = df[df["status"].isin(severity)].copy()
    alerts["alert_type"] = alerts["status"]
    alerts["severity"] = alerts["status"].map(severity)
    alerts.loc[(alerts["status"] == "Reorder") & (alerts["priority"] == "High"), "severity"] = "Critical"
    alerts["title"] = alerts["status"] + ": " + alerts["name"]
    alerts["description"] = alerts["reason"]
    order = {"Critical": 0, "Warning": 1, "Info": 2}
    alerts = alerts.sort_values(["severity", "order_value", "excess_value"],
                                key=lambda s: s.map(order) if s.name == "severity" else -s)
    return alerts[["productid", "alert_type", "severity", "title", "description", "recommended_order", "order_value", "excess_value"]]


def main():
    print("=" * 70)
    print("SUPPLYMIND-AI — INVENTORY OPTIMIZATION")
    print("=" * 70)

    df = optimise(load_inputs())

    columns = [
        "productid", "name", "category", "abc_class", "current_stock", "forecast_demand", "demand_source",
        "demand_sigma", "lead_time_days", "lead_time_std_days", "lead_time_source", "safety_stock", "reorder_point", "eoq", "months_of_cover",
        "status", "priority", "recommended_order", "order_value", "excess_units", "excess_value",
        "reorderpoint", "safetystocklevel", "agrees_with_aw_reorder_point", "standardcost", "reason",
    ]
    out = df[columns].rename(columns={"reorderpoint": "aw_reorder_point", "safetystocklevel": "aw_safety_stock"})
    out = out.replace([np.inf], np.nan).round(2)
    save_output(out, "inventory", "inventory_recommendations.csv")

    alerts = build_alerts(df)
    save_output(alerts, "inventory", "alerts.csv")

    summary = df.groupby("status").agg(
        products=("productid", "count"),
        stock_units=("current_stock", "sum"),
        order_units=("recommended_order", "sum"),
        order_value=("order_value", "sum"),
        excess_value=("excess_value", "sum"),
    ).reset_index().sort_values("products", ascending=False)

    active = df[~df["status"].isin(["Inactive", "Component", "Discontinued"])]
    agreement = active["agrees_with_aw_reorder_point"].mean()
    metrics = {
        "products_evaluated": int(len(active)),
        "components_excluded": int((df["status"] == "Component").sum()),
        "status_counts": df["status"].value_counts().to_dict(),
        "high_priority": int((df["priority"] == "High").sum()),
        "total_order_value": float(df["order_value"].sum()),
        "total_excess_value": float(df["excess_value"].sum()),
        "stock_value": float((df["current_stock"] * df["standardcost"]).sum()),
        "agreement_with_aw_reorder_points": None if pd.isna(agreement) else float(agreement),
        "service_level_z": SERVICE_LEVEL_Z,
        "service_level_backtest": backtest_service_level(),
    }
    save_metrics("inventory", metrics)
    backtest = metrics["service_level_backtest"]

    top_orders = out[out["recommended_order"] > 0].sort_values(["priority", "order_value"], ascending=[True, False]).head(10)
    top_excess = out[out["excess_value"] > 0].sort_values("excess_value", ascending=False).head(10)

    write_report("inventory_results.md", [
        "# Inventory Optimization Results",
        "",
        f"Service level z = {SERVICE_LEVEL_Z} (~95%), ordering cost ${ORDERING_COST:.0f}, "
        f"holding cost {HOLDING_COST_RATE:.0%} of unit cost per year.",
        "",
        f"- Finished goods evaluated: **{metrics['products_evaluated']}** "
        f"({metrics['components_excluded']} manufacturing components excluded, plus discontinued/inactive items)",
        f"- High-priority actions: **{metrics['high_priority']}**",
        f"- Recommended purchase/production value: **${metrics['total_order_value']:,.0f}**",
        f"- Excess stock value (overstock + dead + discontinued stock): **${metrics['total_excess_value']:,.0f}** "
        f"of ${metrics['stock_value']:,.0f} total stock value",
        "- Agreement with the source system's own reorder decision (order / don't order) on active finished goods: "
        + ("not available, it has no reorder points" if pd.isna(agreement) else f"{agreement:.0%}"),
        (f"- Safety-stock backtest on {backtest['product_months']:,} held-out product-months: forecast + safety "
         f"buffer covered actual demand **{backtest['achieved']:.1%}** of the time (target {backtest['target']:.1%}; "
         f"smaller products {backtest['achieved_small_products']:.1%}, larger {backtest['achieved_large_products']:.1%})"
         if backtest else "- Safety-stock backtest: not available (run models.forecasting first)"),
        "",
        "## Status summary",
        "",
        df_to_markdown(summary, floatfmt=",.0f"),
        "",
        "## Top orders",
        "",
        df_to_markdown(top_orders[["productid", "name", "status", "priority", "current_stock",
                                   "forecast_demand", "reorder_point", "recommended_order", "order_value"]], floatfmt=",.0f"),
        "",
        "## Largest excess stock",
        "",
        df_to_markdown(top_excess[["productid", "name", "status", "current_stock", "forecast_demand",
                                   "excess_units", "excess_value"]], floatfmt=",.0f"),
        "",
        "> Note: AdventureWorks' ProductInventory is a static snapshot that is not updated by the",
        "> sales history, so absolute stock levels are illustrative. The logic is what carries over to real data.",
    ])
    print(df["status"].value_counts().to_string())
    return metrics


if __name__ == "__main__":
    main()
