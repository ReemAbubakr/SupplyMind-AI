"""Request and response models (validated by FastAPI / Pydantic)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ModelInfo(BaseModel):
    module: str
    name: str | None
    version: int | None = None
    trained_at: str | None = None


class Forecast(BaseModel):
    product_id: int
    product_name: str | None
    as_of_month: str = Field(description="last complete month the forecast is based on")
    forecast_month: str
    forecast_quantity: float
    forecast_reseller: float | None = None
    forecast_online: float | None = None
    lower_bound: float = Field(description="80% prediction interval, lower")
    upper_bound: float = Field(description="80% prediction interval, upper")
    confidence_score: float
    last_month_demand: float
    history_months: int | None = None


class ForecastResponse(BaseModel):
    model: ModelInfo
    forecast: Forecast


class BatchForecastRequest(BaseModel):
    product_ids: list[int] = Field(min_length=1, max_length=1000)


class BatchForecastResponse(BaseModel):
    model: ModelInfo
    forecasts: list[Forecast]
    unknown_product_ids: list[int]


class InventoryRecommendation(BaseModel):
    product_id: int
    product_name: str | None
    status: str
    priority: str
    current_stock: float
    forecast_demand: float
    safety_stock: float | None
    reorder_point: float | None
    recommended_order: int
    order_value: float | None
    lead_time_days: float | None
    lead_time_source: str | None = None
    reason: str


class InventoryResponse(BaseModel):
    model: ModelInfo
    recommendation: InventoryRecommendation


class Alert(BaseModel):
    product_id: int
    alert_type: str
    severity: str
    title: str
    description: str
    recommended_order: int
    order_value: float
    excess_value: float


class AlertsResponse(BaseModel):
    model: ModelInfo
    count: int
    alerts: list[Alert]


class RecommendationRequest(BaseModel):
    product_ids: list[int] = Field(default_factory=list, max_length=50,
                                   description="products in the basket / on the page")
    customer_id: int | None = Field(default=None, description="adds the customer's history and type")
    top_n: int = Field(default=5, ge=1, le=20)


class Recommendation(BaseModel):
    rank: int
    product_id: int
    product_name: str | None
    reason: str


class RecommendationResponse(BaseModel):
    model: ModelInfo
    recommendations: list[Recommendation]
    ignored_product_ids: list[int] = Field(description="unknown or never-sold products in the request")


class ChurnRisk(BaseModel):
    customer_id: int
    customer_type: str
    segment: str
    churn_risk: float = Field(ge=0, le=1, description="probability of no order in the next 180 days")
    at_risk: bool
    lifetime_value: float
    recency_days: float
    frequency: float


class ChurnResponse(BaseModel):
    model: ModelInfo
    customer: ChurnRisk


class ModelsResponse(BaseModel):
    models: list[ModelInfo]


class Health(BaseModel):
    status: str
    results_updated: str | None
