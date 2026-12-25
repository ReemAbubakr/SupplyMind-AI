"""
SupplyMind-AI inference API.

    uvicorn api.main:app --reload            # http://127.0.0.1:8000/docs

Training happens only in the pipeline (`python run_pipeline.py`). The API serves its results:
demand forecasts are computed in batch for every product each month (batch inference, the right
pattern for monthly planning); recommendations are scored live from the saved recommender model
for any basket or customer. Every response names the model and version that produced it.
"""

from __future__ import annotations

import json
import math

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse

from api.schemas import (
    Alert, AlertsResponse, BatchForecastRequest, BatchForecastResponse, ChurnResponse, ChurnRisk, Forecast,
    ForecastResponse, Health, InventoryRecommendation, InventoryResponse, ModelInfo, ModelsResponse,
    Recommendation, RecommendationRequest, RecommendationResponse,
)
from api.store import MODULES, STATE_FILE, NotReady, store
from models.recommendation import recent_context
from models.segmentation import AT_RISK_THRESHOLD

app = FastAPI(
    title="SupplyMind-AI API",
    version="1.0.0",
    description="Demand forecasts, inventory decisions, product recommendations and churn risk for AdventureWorks.",
)
PREFIX = "/api/v1"


@app.exception_handler(NotReady)
def not_ready(_, exc: NotReady):
    return JSONResponse(status_code=503, content={"detail": f"Results not available ({exc}). "
                                                            "Run the pipeline first."})


def _clean(value):
    """NaN / inf -> None for JSON."""
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def _forecast(pid: int, row: pd.Series) -> Forecast:
    return Forecast(
        product_id=pid, product_name=store.product_name(pid), as_of_month=str(row["as_of_month"])[:10],
        forecast_month=str(row["forecast_month"])[:10], forecast_quantity=row["forecast_quantity"],
        forecast_reseller=_clean(row.get("forecast_reseller")), forecast_online=_clean(row.get("forecast_online")),
        lower_bound=row["lower_bound"], upper_bound=row["upper_bound"], confidence_score=row["confidence_score"],
        last_month_demand=row["last_month_demand"],
        history_months=int(row["history_months"]) if pd.notna(row.get("history_months")) else None,
    )


# ---------------------------------------------------------------------------------------------
# Health and models
# ---------------------------------------------------------------------------------------------

@app.get(f"{PREFIX}/health", response_model=Health, tags=["system"])
def health():
    try:
        finished = json.loads(STATE_FILE.read_text()).get("finished_at")
    except (FileNotFoundError, ValueError):     # never ran, or the file is being rewritten
        finished = None
    return Health(status="ok" if finished else "no results yet", results_updated=finished)


@app.get(f"{PREFIX}/models", response_model=ModelsResponse, tags=["models"])
def models():
    store.ensure_loaded()
    return ModelsResponse(models=[ModelInfo(**store.model_info(m)) for m in MODULES])


@app.get(f"{PREFIX}/models/metrics", tags=["models"])
def model_metrics(module: str | None = Query(default=None, description=", ".join(MODULES))):
    store.ensure_loaded()
    if module is not None and module not in MODULES:
        raise HTTPException(404, f"unknown module '{module}'; one of {MODULES}")
    selected = [module] if module else MODULES
    return {m: {"model": store.model_info(m), "versions": store.versions(m), "metrics": store.metrics.get(m, {})}
            for m in selected}


# ---------------------------------------------------------------------------------------------
# Forecasts
# ---------------------------------------------------------------------------------------------

@app.get(f"{PREFIX}/forecast/{{product_id}}", response_model=ForecastResponse, tags=["forecast"])
def forecast(product_id: int):
    store.ensure_loaded()
    if product_id not in store.forecast.index:
        known = product_id in store.products.index
        raise HTTPException(404, f"no forecast for product {product_id}: "
                                 + ("it is not currently selling (discontinued or never sold)" if known else "unknown product"))
    return ForecastResponse(model=ModelInfo(**store.model_info("forecasting")),
                            forecast=_forecast(product_id, store.forecast.loc[product_id]))


@app.post(f"{PREFIX}/forecast/batch", response_model=BatchForecastResponse, tags=["forecast"])
def forecast_batch(request: BatchForecastRequest):
    store.ensure_loaded()
    ids = list(dict.fromkeys(request.product_ids))
    found = [p for p in ids if p in store.forecast.index]
    return BatchForecastResponse(model=ModelInfo(**store.model_info("forecasting")),
                                 forecasts=[_forecast(p, store.forecast.loc[p]) for p in found],
                                 unknown_product_ids=[p for p in ids if p not in store.forecast.index])


# ---------------------------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------------------------

@app.get(f"{PREFIX}/inventory/recommendations/{{product_id}}", response_model=InventoryResponse, tags=["inventory"])
def inventory_recommendation(product_id: int):
    store.ensure_loaded()
    if product_id not in store.inventory.index:
        raise HTTPException(404, f"product {product_id} has no inventory record or demand")
    r = store.inventory.loc[product_id]
    return InventoryResponse(model=ModelInfo(**store.model_info("inventory")), recommendation=InventoryRecommendation(
        product_id=product_id, product_name=r["name"], status=r["status"], priority=r["priority"],
        current_stock=r["current_stock"], forecast_demand=r["forecast_demand"],
        safety_stock=_clean(r["safety_stock"]), reorder_point=_clean(r["reorder_point"]),
        recommended_order=int(r["recommended_order"]), order_value=_clean(r["order_value"]),
        lead_time_days=_clean(r["lead_time_days"]), lead_time_source=_clean(r.get("lead_time_source")), reason=r["reason"],
    ))


@app.get(f"{PREFIX}/inventory/alerts", response_model=AlertsResponse, tags=["inventory"])
def inventory_alerts(severity: str | None = Query(default=None, pattern="^(Critical|Warning|Info)$"),
                     limit: int = Query(default=100, ge=1, le=1000)):
    store.ensure_loaded()
    alerts = store.alerts if severity is None else store.alerts[store.alerts["severity"] == severity]
    items = [Alert(product_id=int(a.productid), alert_type=a.alert_type, severity=a.severity, title=a.title,
                   description=a.description, recommended_order=int(a.recommended_order),
                   order_value=float(a.order_value), excess_value=float(a.excess_value))
             for a in alerts.head(limit).itertuples()]
    return AlertsResponse(model=ModelInfo(**store.model_info("inventory")), count=int(len(alerts)), alerts=items)


# ---------------------------------------------------------------------------------------------
# Recommendations (scored live from the saved model)
# ---------------------------------------------------------------------------------------------

@app.post(f"{PREFIX}/recommendations", response_model=RecommendationResponse, tags=["recommendations"])
def recommendations(request: RecommendationRequest):
    store.ensure_loaded()
    model = store.recommender
    weights = store.metrics.get("recommendation", {}).get("hybrid_weights", {"basket": 0.5, "customer": 0.5})
    context = [p for p in dict.fromkeys(request.product_ids) if p in model.index_]
    ignored = [p for p in request.product_ids if p not in model.index_]

    ctype, history, weight = None, set(), weights["basket"]
    if request.customer_id is not None:
        if request.customer_id not in store.customers.index:
            raise HTTPException(404, f"unknown customer {request.customer_id}")
        past = store.baskets[store.baskets["customerid"] == request.customer_id]
        ctype = store.customers.loc[request.customer_id, "customer_type"]
        history = set(past["productid"])
        context = list(dict.fromkeys(context + recent_context(past["productid"])))
        weight = weights["customer"]
    if not context and request.customer_id is None:
        raise HTTPException(422, "send at least one known product_id or a customer_id")

    recs = model.recommend(context, request.top_n, "Hybrid", weight, customer_type=ctype, history=history)
    items = [Recommendation(rank=i, product_id=int(p), product_name=store.product_name(p),
                            reason="Buy again" if p in history else
                            ("Bought together / similar customers" if context else "Popular now"))
             for i, p in enumerate(recs, start=1)]
    return RecommendationResponse(model=ModelInfo(**store.model_info("recommendation")), recommendations=items,
                                  ignored_product_ids=ignored)


# ---------------------------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------------------------

@app.get(f"{PREFIX}/customers/{{customer_id}}/churn-risk", response_model=ChurnResponse, tags=["customers"])
def churn_risk(customer_id: int):
    store.ensure_loaded()
    if customer_id not in store.customers.index:
        raise HTTPException(404, f"unknown customer {customer_id} (or no orders yet)")
    c = store.customers.loc[customer_id]
    return ChurnResponse(model=ModelInfo(**store.model_info("segmentation")), customer=ChurnRisk(
        customer_id=customer_id, customer_type=c["customer_type"], segment=c["segment"],
        churn_risk=float(c["churn_risk"]), at_risk=bool(c["churn_risk"] >= AT_RISK_THRESHOLD),
        lifetime_value=float(c["lifetime_value"]), recency_days=float(c["recency_days"]),
        frequency=float(c["frequency"]),
    ))
