"""API tests on a small in-memory store (no database or pipeline outputs needed)."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main
from api.store import store
from models.recommendation import Recommender


@pytest.fixture
def client(monkeypatch):
    baskets = pd.DataFrame({
        "salesorderid": [1, 1, 2, 2, 3, 3, 4],
        "productid": [10, 11, 10, 11, 10, 12, 12],
        "customerid": [100, 100, 101, 101, 200, 200, 200],
        "orderdate": pd.to_datetime(["2024-01-05"] * 4 + ["2024-02-01"] * 3),
        "customer_type": ["Individual"] * 4 + ["Store"] * 3,
    })
    monkeypatch.setattr(store, "recommender", Recommender(min_pair_orders=1).fit(baskets))
    monkeypatch.setattr(store, "baskets", baskets)
    monkeypatch.setattr(store, "products", pd.DataFrame({"name": ["A", "B", "C", "Component"]},
                                                        index=pd.Index([10, 11, 12, 99], name="productid")))
    monkeypatch.setattr(store, "forecast", pd.DataFrame({
        "as_of_month": ["2024-04-01"] * 2, "forecast_month": ["2024-05-01"] * 2, "forecast_quantity": [12.0, 3.0],
        "forecast_reseller": [10.0, 0.0], "forecast_online": [2.0, 3.0], "lower_bound": [8.0, 1.0],
        "upper_bound": [15.0, 5.0], "confidence_score": [0.8, 0.5], "last_month_demand": [11, 2],
        "history_months": [20, 3]}, index=pd.Index([10, 11], name="productid")))
    monkeypatch.setattr(store, "inventory", pd.DataFrame({
        "name": ["A"], "status": ["Reorder"], "priority": ["Medium"], "current_stock": [5.0], "forecast_demand": [12.0],
        "safety_stock": [4.0], "reorder_point": [9.0], "recommended_order": [20], "order_value": [200.0],
        "lead_time_days": [12.0], "lead_time_source": ["work orders"], "reason": ["low stock"]},
        index=pd.Index([10], name="productid")))
    monkeypatch.setattr(store, "alerts", pd.DataFrame({
        "productid": [10, 11], "alert_type": ["Reorder", "Overstock"], "severity": ["Critical", "Info"],
        "title": ["t1", "t2"], "description": ["d1", "d2"], "recommended_order": [20, 0],
        "order_value": [200.0, 0.0], "excess_value": [0.0, 50.0]}))
    monkeypatch.setattr(store, "customers", pd.DataFrame({
        "customer_type": ["Individual", "Store"], "segment": ["New Low-Value", "Reseller Accounts"],
        "churn_risk": [0.9, 0.1], "lifetime_value": [50.0, 9000.0], "recency_days": [30, 20], "frequency": [1, 6]},
        index=pd.Index([100, 200], name="customerid")))
    monkeypatch.setattr(store, "metrics", {"forecasting": {"selected_model": "Test model"},
                                           "recommendation": {"hybrid_weights": {"basket": 0.5, "customer": 0.3}}})
    monkeypatch.setattr(store, "ensure_loaded", lambda: store)
    return TestClient(main.app)


def test_forecast_returns_model_and_interval(client):
    body = client.get("/api/v1/forecast/10").json()
    assert body["model"]["name"] == "Test model"
    f = body["forecast"]
    assert f["product_name"] == "A" and f["lower_bound"] <= f["forecast_quantity"] <= f["upper_bound"]


def test_forecast_unknown_and_not_selling_products_are_404(client):
    assert client.get("/api/v1/forecast/12345").status_code == 404
    response = client.get("/api/v1/forecast/99")                        # known product, no forecast
    assert response.status_code == 404 and "not currently selling" in response.json()["detail"]


def test_batch_forecast_reports_unknown_ids_and_validates_input(client):
    body = client.post("/api/v1/forecast/batch", json={"product_ids": [10, 10, 777]}).json()
    assert [f["product_id"] for f in body["forecasts"]] == [10] and body["unknown_product_ids"] == [777]
    assert client.post("/api/v1/forecast/batch", json={"product_ids": []}).status_code == 422
    assert client.post("/api/v1/forecast/batch", json={"product_ids": ["x"]}).status_code == 422


def test_alerts_filter_and_validate_severity(client):
    body = client.get("/api/v1/inventory/alerts", params={"severity": "Critical"}).json()
    assert body["count"] == 1 and body["alerts"][0]["product_id"] == 10
    assert client.get("/api/v1/inventory/alerts", params={"severity": "Huge"}).status_code == 422


def test_inventory_recommendation(client):
    assert client.get("/api/v1/inventory/recommendations/10").json()["recommendation"]["recommended_order"] == 20
    assert client.get("/api/v1/inventory/recommendations/11").status_code == 404


def test_recommendations_for_basket_customer_and_bad_input(client):
    basket = client.post("/api/v1/recommendations", json={"product_ids": [10], "top_n": 2}).json()
    ids = [r["product_id"] for r in basket["recommendations"]]
    assert 10 not in ids and set(ids) == {11, 12}                       # never the product already on the page
    store_customer = client.post("/api/v1/recommendations", json={"customer_id": 200}).json()
    assert store_customer["recommendations"][0]["reason"] == "Buy again"
    assert client.post("/api/v1/recommendations", json={"customer_id": 555}).status_code == 404
    assert client.post("/api/v1/recommendations", json={"product_ids": [999]}).status_code == 422
    assert client.post("/api/v1/recommendations", json={"product_ids": [10], "top_n": 0}).status_code == 422


def test_churn_risk(client):
    c = client.get("/api/v1/customers/100/churn-risk").json()["customer"]
    assert c["at_risk"] is True and c["segment"] == "New Low-Value"
    assert client.get("/api/v1/customers/7/churn-risk").status_code == 404


def test_missing_results_give_503(monkeypatch):
    from api.store import NotReady

    def not_ready():
        raise NotReady("missing demand_forecast.csv")
    monkeypatch.setattr(store, "ensure_loaded", not_ready)
    response = TestClient(main.app).get("/api/v1/forecast/10")
    assert response.status_code == 503 and "Run the pipeline" in response.json()["detail"]


def test_unreadable_model_gives_503_and_keeps_details_in_the_log(monkeypatch):
    from api.store import Store

    def broken():
        raise ModuleNotFoundError("secret/path/model.pkl")
    fresh = Store()
    monkeypatch.setattr(Store, "_read", staticmethod(broken))
    monkeypatch.setattr(main, "store", fresh)
    response = TestClient(main.app).get("/api/v1/forecast/10")
    assert response.status_code == 503 and "secret" not in response.text


def test_health_survives_a_half_written_state_file(tmp_path, monkeypatch):
    state = tmp_path / "pipeline_state.json"
    state.write_text("{")
    monkeypatch.setattr(main, "STATE_FILE", state)
    assert TestClient(main.app).get("/api/v1/health").json() == {"status": "no results yet", "results_updated": None}


# ---------------------------------------------------------------- roles and what-if

@pytest.fixture
def full_client(client, monkeypatch):
    """The columns the role summaries need on top of the basic fixture."""
    monkeypatch.setattr(store, "inventory", store.inventory.assign(excess_units=3.0, excess_value=30.0, lead_time_source="vendor"))
    return client


@pytest.mark.parametrize("role", ["planner", "finance", "growth", "mlops"])
def test_every_role_has_a_summary(full_client, role):
    body = full_client.get(f"/api/v1/roles/{role}/summary").json()
    assert body["role"] == role and body["metrics"] and body["items_title"]
    assert [r["role"] for r in full_client.get("/api/v1/roles").json()] == ["planner", "finance", "growth", "mlops"]


def test_a_role_summary_holds_only_that_role(full_client):
    planner = full_client.get("/api/v1/roles/planner/summary").text
    growth = full_client.get("/api/v1/roles/growth/summary").text
    assert "customer" not in planner and "order_value" not in planner
    assert "product" not in growth and "customer_id" in growth


def test_unknown_role_and_limit_are_422(full_client):
    assert full_client.get("/api/v1/roles/ceo/summary").status_code == 422
    assert full_client.get("/api/v1/roles/planner/summary", params={"limit": 0}).status_code == 422


def test_what_if_validates_input_and_reports_missing_data(client, monkeypatch):
    for bad in ({"service_level": 1.0}, {"service_level": 0.1}, {"vendor_delay_days": -5}, {"vendor_delay_days": 1000}):
        assert client.post("/api/v1/inventory/what-if", json=bad).status_code == 422

    def missing(*_):
        raise FileNotFoundError("inventory_dataset.csv")
    monkeypatch.setattr(main, "what_if", missing)
    assert client.post("/api/v1/inventory/what-if", json={}).status_code == 503
