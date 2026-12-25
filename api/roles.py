"""Role summaries for GET /roles/{role}/summary. Each role gets its own figures and items, and nothing else."""

from __future__ import annotations

import json
import math

import pandas as pd

from api.schemas import RoleMetric, RoleSummary
from api.store import store
from config.config import OUTPUT_DIR
from config.roles import ROLES
from models.segmentation import AT_RISK_THRESHOLD


def _value(v):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return None
    return v.item() if hasattr(v, "item") else v


def _metric(key: str, label: str, value, unit: str | None = None) -> RoleMetric:
    value = _value(value)
    return RoleMetric(key=key, label=label, value=round(value, 4) if isinstance(value, float) else value, unit=unit)


def _items(df: pd.DataFrame, columns: dict, limit: int) -> list[dict]:
    """The first rows with public names; missing values become null."""
    rows = df.reset_index()[list(columns)].rename(columns=columns).head(limit).to_dict(orient="records")
    return [{k: _value(v) for k, v in row.items()} for row in rows]


def _orders() -> pd.DataFrame:
    inv = store.inventory
    todo = inv[inv["recommended_order"] > 0]
    return todo.assign(rank=todo["priority"].map({"High": 0, "Medium": 1, "Low": 2})) \
        .sort_values(["rank", "order_value"], ascending=[True, False])


def _planner(limit):
    todo = _orders()
    backtest = store.metrics.get("inventory", {}).get("service_level_backtest") or {}
    return [
        _metric("products_to_order", "Products to order", len(todo)),
        _metric("out_of_stock", "Of these, out of stock", int((todo["current_stock"] <= 0).sum())),
        _metric("long_lead_time", "Orders with a lead time of 30 days or more", int((todo["lead_time_days"] >= 30).sum())),
        _metric("service_level", "Backtested service level", backtest.get("achieved"), "share"),
        _metric("service_level_target", "Service level target", backtest.get("target"), "share"),
    ], "Reorder first", _items(todo, {
        "productid": "product_id", "name": "product_name", "status": "status", "priority": "priority",
        "current_stock": "current_stock", "safety_stock": "safety_stock", "reorder_point": "reorder_point",
        "lead_time_days": "lead_time_days", "recommended_order": "recommended_order"}, limit)


def _finance(limit):
    inv, todo = store.inventory, _orders()
    bought = todo[todo["lead_time_source"] == "vendor"] if "lead_time_source" in todo else todo.iloc[:0]
    excess = inv[inv["excess_value"] > 0].sort_values("excess_value", ascending=False)
    return [
        _metric("order_value", "Recommended order spend", todo["order_value"].sum(), "USD"),
        _metric("vendor_order_value", "Of this, from vendors", bought["order_value"].sum(), "USD"),
        _metric("vendor_lead_time", "Median vendor lead time of these orders",
                bought["lead_time_days"].median() if len(bought) else None, "days"),
        _metric("excess_value", "Slow-moving or excess stock", inv["excess_value"].sum(), "USD"),
    ], "Largest excess positions", _items(excess, {
        "productid": "product_id", "name": "product_name", "status": "status", "excess_units": "excess_units",
        "excess_value": "excess_value"}, limit)


def _growth(limit):
    people = store.customers
    stores = people[people["customer_type"] == "Store"]
    risky = people[people["churn_risk"] >= AT_RISK_THRESHOLD].sort_values("lifetime_value", ascending=False)
    return [
        _metric("customers", "Customers", len(people)),
        _metric("segments", "Segments", people["segment"].nunique()),
        _metric("customers_at_risk", "Customers at risk of leaving", len(risky)),
        _metric("stores_at_risk", "Of these, stores", int((stores["churn_risk"] >= AT_RISK_THRESHOLD).sum())),
        _metric("revenue_at_risk", "Past revenue of customers at risk", risky["lifetime_value"].sum(), "USD"),
    ], "Contact first", _items(risky, {
        "customerid": "customer_id", "customer_type": "customer_type", "segment": "segment", "churn_risk": "churn_risk",
        "lifetime_value": "lifetime_value", "recency_days": "recency_days"}, limit)


def _mlops(limit):
    def read(name):
        try:
            return json.loads((OUTPUT_DIR / "monitoring" / name).read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return {}
    checks, validation = read("health.json").get("checks", []), read("validation.json")
    fc = store.metrics.get("forecasting", {})
    order = {"warning": 0, "n/a": 1, "ok": 2}
    return [
        _metric("health_warnings", "Model checks with a warning", sum(c["status"] == "warning" for c in checks) if checks else None),
        _metric("validation_errors", "Data validation errors", validation.get("errors")),
        _metric("validation_warnings", "Data validation warnings", validation.get("warnings")),
        _metric("forecast_wape", "Forecast error (WAPE)", (fc.get("test") or {}).get("WAPE"), "share"),
        _metric("interval_coverage", "Forecast range coverage (target 0.8)", fc.get("interval_coverage_test"), "share"),
        _metric("forecast_model_version", "Forecast model version", store.model_info("forecasting")["version"]),
    ], "Model checks", sorted(checks, key=lambda c: order.get(c["status"], 1))[:limit]


BUILDERS = {"planner": _planner, "finance": _finance, "growth": _growth, "mlops": _mlops}


def role_summary(role: str, limit: int, results_updated: str | None) -> RoleSummary:
    metrics, title, items = BUILDERS[role](limit)
    return RoleSummary(role=role, label=ROLES[role], results_updated=results_updated, metrics=metrics,
                       items_title=title, items=items)
