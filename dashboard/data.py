"""
Data access for the dashboard: reads the files written by run_pipeline.py and derives the
figures the pages show. No Streamlit layout here, so everything can be tested on its own.

Files are cached by (path, modification time): a pipeline run that rewrites a file is picked
up on the next page run, without restarting the dashboard.
"""

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from config.config import ARTIFACT_DIR, FEATURE_DIR, HOLDING_COST_RATE, OUTPUT_DIR, PROCESSED_DIR, REPORTS_DIR
from dashboard import impact
from dashboard.impact import Impact

STATE_FILE = OUTPUT_DIR / "pipeline_state.json"   # written by run_pipeline.py when results are ready

PRIORITY_ORDER = ["High", "Medium", "Low"]
STATUS_ORDER = ["Stockout Risk", "Reorder", "Healthy", "Overstock", "Dead Stock", "Discontinued", "Inactive", "Component"]
# Statuses of products that are still sold: the base for every "share of active products" figure
ACTIVE_STATUSES = ["Stockout Risk", "Reorder", "Healthy", "Overstock", "Dead Stock"]


class MissingResults(Exception):
    """A result file has not been written yet."""


@st.cache_data(max_entries=64, show_spinner="Loading results…")
def _read_csv(path: Path, dates: tuple, modified: float) -> pd.DataFrame:
    return pd.read_csv(path, parse_dates=list(dates))


@st.cache_data(max_entries=16, show_spinner=False)
def _read_json(path: Path, modified: float):
    return json.loads(path.read_text())


def _modified(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except FileNotFoundError as exc:
        raise MissingResults(path.name) from exc


def csv(path: Path, dates: tuple = ()) -> pd.DataFrame:
    return _read_csv(path, dates, _modified(path))


def output(module: str, filename: str, dates: tuple = ()) -> pd.DataFrame:
    return csv(OUTPUT_DIR / module / filename, dates)


def metrics(module: str) -> dict:
    path = OUTPUT_DIR / module / "metrics.json"
    return _read_json(path, _modified(path))


def results_version() -> float | None:
    return STATE_FILE.stat().st_mtime if STATE_FILE.exists() else None


def results_finished_at() -> str | None:
    """'1 Dec 2026, 15:51', or None when no run has finished (or the file is being rewritten)."""
    finished = results_time()
    if finished is None:
        return None
    return f"{finished.day} {finished:%b %Y, %H:%M}"


# ---------------------------------------------------------------------------------------------
# Demand
# ---------------------------------------------------------------------------------------------

def products() -> pd.DataFrame:
    return csv(FEATURE_DIR / "products" / "product_features.csv")


def forecast() -> pd.DataFrame:
    """Next-month forecast per product, with its name, category and change from the last month."""
    df = output("forecasting", "demand_forecast.csv", ("as_of_month", "forecast_month"))
    df = df.merge(products()[["productid", "name", "category"]], on="productid", how="left")
    df["name"] = df["name"].fillna("Product " + df["productid"].astype(str))
    df["change"] = df["forecast_quantity"] - df["last_month_demand"]
    return df


def demand_history() -> pd.DataFrame:
    """Monthly units per product exactly as the forecasting model sees them."""
    return output("forecasting", "demand_history.csv", ("month",))


def monthly_revenue(last_complete_month: pd.Timestamp) -> pd.DataFrame:
    """
    Revenue by calendar month of the order date. A month counts as complete only when it is also
    complete for the forecast, which checks each sales channel separately.
    """
    df = csv(FEATURE_DIR / "demand" / "monthly_total_demand.csv", ("month",)).copy()
    df["complete"] = (df["is_complete"] == 1) & (df["month"] <= last_complete_month)
    return df


def territories() -> pd.DataFrame:
    return csv(FEATURE_DIR / "shared" / "territory_features.csv").sort_values("revenue", ascending=False)


# ---------------------------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------------------------

def by_priority(df: pd.DataFrame) -> pd.DataFrame:
    """High → Medium → Low, then the largest order and excess values first."""
    rank = df["priority"].map({p: i for i, p in enumerate(PRIORITY_ORDER)})
    return (df.assign(_rank=rank).sort_values(["_rank", "order_value", "excess_value"], ascending=[True, False, False])
            .drop(columns="_rank"))


def inventory() -> pd.DataFrame:
    df = output("inventory", "inventory_recommendations.csv").copy()
    df["stock_value"] = df["current_stock"] * df["standardcost"]
    return by_priority(df)


def reorder_queue() -> pd.DataFrame:
    """Recommended orders, one row per product: id, name, quantity, value and the facts to store with a decision."""
    df = inventory()
    df = df[df["recommended_order"] > 0]
    return pd.DataFrame({"id": df["productid"], "name": df["name"], "quantity": df["recommended_order"].astype(int),
                         "value": df["order_value"], "priority": df["priority"], "status": df["status"],
                         "current_stock": df["current_stock"], "lead_time_days": df["lead_time_days"]}).reset_index(drop=True)


def reorder_impact() -> Impact | None:
    """What the recorded order decisions add up to, or None when the decision log cannot be read."""
    found = decisions("reorder")
    return None if found is None else impact.reorder_impact(reorder_queue(), found[0], results_time())


def product_details() -> pd.DataFrame:
    """Every stocked or sold product with its price, margin and observed lead-time facts."""
    extra = products()[["productid", "productnumber", "listprice", "margin", "total_revenue", "makeflag"]]
    df = inventory().merge(extra, on="productid", how="left")
    path = PROCESSED_DIR / "lead_times.csv"
    if path.exists():
        df = df.merge(csv(path)[["productid", "late_share", "vendors"]], on="productid", how="left")
    else:
        df[["late_share", "vendors"]] = float("nan")
    df["source"] = df["makeflag"].map({1: "Made in-house", 0: "Purchased"}).fillna("Unknown")
    df["holding_cost"] = df["excess_value"] * HOLDING_COST_RATE
    return df


def locations() -> pd.DataFrame:
    """Units per product and storage place, with the product's name and stock status."""
    df = csv(PROCESSED_DIR / "inventory.csv").copy()
    # AdventureWorks has no shelf for finished goods ("N/A", bin 0): say so instead of showing bin 0
    known = df["shelf"].notna()
    df["bin"] = df["bin"].map("{:.0f}".format).where(known, "–")
    df["shelf"] = df["shelf"].where(known, "Not recorded")
    return df.merge(inventory()[["productid", "name", "category", "status"]], on="productid", how="inner")


def alerts() -> pd.DataFrame:
    return output("inventory", "alerts.csv")


def inventory_summary(inv: pd.DataFrame, alert_list: pd.DataFrame) -> dict:
    active = inv[inv["status"].isin(ACTIVE_STATUSES)]
    to_order = inv[inv["recommended_order"] > 0]
    stock_value = inv["stock_value"].sum()
    return {
        "active": len(active),
        "to_order": len(to_order),
        "out_of_stock": int((to_order["current_stock"] <= 0).sum()),
        "critical": int((alert_list["severity"] == "Critical").sum()),
        "order_value": to_order["order_value"].sum(),
        "stock_value": stock_value,
        "excess_value": inv["excess_value"].sum(),
        "excess_share": inv["excess_value"].sum() / stock_value if stock_value else None,
        "healthy_share": (active["status"] == "Healthy").mean() if len(active) else None,
    }


def what_if(service_level: float | None, vendor_delay_days: int) -> pd.DataFrame:
    """The current plan next to a scenario, recalculated with the pipeline's own inventory logic."""
    from models import inventory as model      # loaded only when the page is used
    if not model.INVENTORY_DATASET.exists():
        raise MissingResults(model.INVENTORY_DATASET.name)
    return model.what_if(service_level, vendor_delay_days)


# ---------------------------------------------------------------------------------------------
# Decisions (PostgreSQL, ai.decision)
# ---------------------------------------------------------------------------------------------

@st.cache_data(ttl=30, show_spinner="Loading decisions…")
def decisions(kind: str | None) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """(standing decisions, full history), or None when the database cannot be reached. Checked again after 30 s."""
    from database import decisions as log
    try:
        everything = log.history(kind)
        return (log.current(kind) if kind else everything.iloc[:0]), everything
    except log.DecisionsUnavailable:
        return None


def results_time() -> pd.Timestamp | None:
    try:
        return pd.Timestamp(json.loads(STATE_FILE.read_text())["finished_at"])
    except (FileNotFoundError, KeyError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------
# Model health
# ---------------------------------------------------------------------------------------------

def health() -> dict:
    path = OUTPUT_DIR / "monitoring" / "health.json"
    return _read_json(path, _modified(path))


VALIDATION_FILE = "database/data/outputs/monitoring/validation.json"


class UnreadableResults(Exception):
    """A result file exists but its content cannot be used."""


def validation() -> dict:
    """
    Summary of the data validation, written by scripts/validate_data.py: run_at, checks, passed, errors, warnings and
    `failed` (level, table, check, detail per check that did not pass). Raises MissingResults or UnreadableResults.
    """
    path = OUTPUT_DIR / "monitoring" / "validation.json"
    try:
        report = _read_json(path, _modified(path))
        counts = {k: int(report[k]) for k in ("checks", "passed", "errors", "warnings")}
        failed = [{k: str(f.get(k) or "") for k in ("level", "table", "check", "detail")} for f in report["failed"]]
        ran = pd.Timestamp(report["run_at"]) if report.get("run_at") else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise UnreadableResults(path.name) from exc
    return {**counts, "failed": failed, "run_at": ran}


def metrics_summary() -> pd.DataFrame:
    """The results table of reports/metrics_summary.md: area, measure, result, compared_with."""
    path = REPORTS_DIR / "metrics_summary.md"
    _modified(path)
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in path.read_text(encoding="utf-8").partition("## Results")[2].partition("\n## ")[0].splitlines()
            if line.startswith("|")]
    if len(rows) < 3 or any(len(r) != 4 for r in rows):
        raise UnreadableResults(path.name)
    return pd.DataFrame(rows[2:], columns=["area", "measure", "result", "compared_with"])


def metrics_history() -> pd.DataFrame:
    return output("monitoring", "metrics_history.csv", ("run_at",))


def model_versions() -> pd.DataFrame:
    """The current version of every registered model."""
    rows = []
    for artifact, label in [("demand_forecaster", "Demand forecast"), ("customer_segmentation", "Customer segments"),
                            ("product_recommender", "Product recommendations")]:
        path = ARTIFACT_DIR / f"{artifact}.json"
        if path.exists():
            meta = _read_json(path, _modified(path))
            rows.append({"model": label, "version": f"v{meta.get('model_version', '?')}",
                         "trained": pd.to_datetime(meta.get("trained_at"))})
    return pd.DataFrame(rows, columns=["model", "version", "trained"])
