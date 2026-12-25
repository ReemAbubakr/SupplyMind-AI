"""Dashboard: figures derived from the outputs, and every page rendered with and without results."""

import json

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import data, views
from models.segmentation import AT_RISK_THRESHOLD

PAGES = ["overview", "demand", "inventory", "product", "customers", "recommendations", "model_health"]
ROLES = ["operations", "buyer", "warehouse", "finance", "sales"]


def render(page: str, profile: str = "operations") -> AppTest:
    app = AppTest.from_string(f"from dashboard import views\nviews.{page}()", default_timeout=60)
    app.session_state["profile"] = profile
    return app.run()


def text(app: AppTest) -> str:
    return " ".join(m.value for m in app.markdown)


@pytest.fixture
def empty(tmp_path, monkeypatch):
    for name in ("OUTPUT_DIR", "FEATURE_DIR", "ARTIFACT_DIR", "PROCESSED_DIR"):
        monkeypatch.setattr(data, name, tmp_path / name.lower())
    return tmp_path


@pytest.fixture
def results(empty):
    """A tiny, consistent set of pipeline outputs."""
    out, features = empty / "output_dir", empty / "feature_dir"

    def write(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, dict):
            path.write_text(json.dumps(content))
        else:
            content.to_csv(path, index=False)

    write(features / "products" / "product_features.csv", pd.DataFrame(
        {"productid": [1, 2, 3], "name": ["Helmet", "Bottle <b>", "Frame"], "category": ["Accessories"] * 2 + ["Components"],
         "productnumber": ["H-1", "B-1", "F-1"], "listprice": [20.0, 5.0, 0.0], "margin": [.5, .4, None],
         "avg_unit_price": [18.0, 4.0, None], "total_revenue": [300.0, 15.0, None], "makeflag": [0, 0, 1]}))
    write(empty / "processed_dir" / "inventory.csv", pd.DataFrame(
        {"productid": [1, 3], "location_name": ["Rack A", "Rack B"], "shelf": ["A", "N/A"], "bin": [1, 0], "quantity": [5, 100]}))
    write(empty / "processed_dir" / "lead_times.csv", pd.DataFrame(
        {"productid": [1, 3], "late_share": [None, .25], "vendors": [2, None]}))
    write(features / "demand" / "monthly_total_demand.csv", pd.DataFrame(
        {"month": ["2024-03-01", "2024-04-01", "2024-05-01", "2024-06-01"], "sales": [100.0, 120, 90, 5],
         "orders": [4, 5, 3, 1], "is_complete": [1, 1, 1, 0]}))
    write(features / "shared" / "territory_features.csv", pd.DataFrame(
        {"name": ["Canada"], "revenue": [315.0], "customers": [3], "orders": [13]}))
    write(out / "forecasting" / "demand_forecast.csv", pd.DataFrame(
        {"productid": [1, 2], "as_of_month": "2024-04-01", "forecast_month": "2024-05-01", "last_month_demand": [10, 10],
         "forecast_quantity": [12.0, 3.0], "lower_bound": [8.0, 1.0], "upper_bound": [15.0, 5.0], "confidence_score": [.8, .5]}))
    write(out / "forecasting" / "demand_history.csv", pd.DataFrame(
        {"month": ["2024-03-01", "2024-04-01"] * 2, "productid": [1, 1, 2, 2], "quantity_sold": [9, 10, 8, 10]}))
    write(out / "forecasting" / "model_comparison.csv", pd.DataFrame(
        {"model": ["M", "Naive"], "split": ["test"] * 2, "WAPE": [.18, .26]}))
    write(out / "forecasting" / "test_predictions.csv", pd.DataFrame(
        {"month": ["2024-03-01"], "forecast_month": ["2024-04-01"], "actual": [20], "prediction_model": [19], "prediction_naive": [17]}))
    write(out / "forecasting" / "metrics.json", {
        "selected_model": "M", "test": {"WAPE": .18}, "naive_test": {"WAPE": .26}, "wape_improvement_vs_naive": .3,
        "interval": [.1, .9], "interval_coverage_test": .94, "test_period": ["2024-03-01", "2024-03-01"]})
    write(out / "inventory" / "inventory_recommendations.csv", pd.DataFrame({
        "productid": [1, 2, 3], "name": ["Helmet", "Bottle <b>", "Frame"], "category": ["Accessories"] * 2 + ["Components"],
        "status": ["Reorder", "Stockout Risk", "Overstock"], "priority": ["Medium", "High", "Low"],
        "current_stock": [5.0, 0.0, 100.0], "forecast_demand": [12.0, 3.0, 1.0], "safety_stock": [4.0, 1.0, 1.0],
        "reorder_point": [9.0, 2.0, 2.0], "lead_time_days": [12.0] * 3, "lead_time_source": ["vendor", "rule", "work orders"],
        "demand_source": ["ML forecast"] * 3, "months_of_cover": [.4, 0.0, None], "excess_units": [0.0, 0.0, 80.0], "recommended_order": [20, 5, 0],
        "order_value": [200.0, 50.0, 0.0], "excess_value": [0.0, 0.0, 800.0], "standardcost": [10.0] * 3, "reason": ["r"] * 3}))
    write(out / "inventory" / "alerts.csv", pd.DataFrame(
        {"productid": [2, 1, 3], "severity": ["Critical", "Critical", "Info"], "order_value": [50.0, 200.0, 0.0]}))
    write(out / "inventory" / "metrics.json", {"high_priority": 1, "components_excluded": 7, "agreement_with_aw_reorder_points": .9})
    write(out / "segmentation" / "segment_profiles.csv", pd.DataFrame(
        {"segment": ["Loyal"], "customers": [2], "median_recency_days": [9], "avg_frequency": [2.0], "median_monetary": [50.0],
         "revenue_share": [1.0], "avg_churn_risk": [.5], "recommended_action": ["Call"]}))
    write(out / "segmentation" / "customer_segments.csv", pd.DataFrame(
        {"customerid": [100, 200], "customer_type": ["Individual", "Store"], "segment": ["Loyal"] * 2, "lifetime_value": [50.0, 150.0],
         "frequency": [1, 6], "recency_days": [30, 400], "churn_risk": [.1, .9], "favourite_category": ["Bikes"] * 2}))
    write(out / "segmentation" / "metrics.json", {})
    write(out / "recommendation" / "product_recommendations.csv", pd.DataFrame(
        {"productid": [1], "product_name": ["Helmet"], "rank": [1], "recommended_name": ["Bottle"], "reason": ["Bought together"]}))
    write(out / "recommendation" / "customer_recommendations.csv", pd.DataFrame(
        {"customerid": [200], "rank": [1], "recommended_name": ["Helmet"], "reason": ["Buy again"]}))
    write(out / "recommendation" / "evaluation.csv", pd.DataFrame(
        {"method": ["Hybrid"], "basket_hit@5": [.4], "next_purchase_hit@5": [.5]}))
    write(out / "recommendation" / "metrics.json", {"top_n": 5, "holdout_days": 90, "method": "Hybrid"})
    write(out / "monitoring" / "health.json", {"run_at": "2024-06-01T10:00:00", "checks": [
        {"check": "churn_model", "status": "warning", "detail": "AUC 0.55"}]})
    write(out / "monitoring" / "metrics_history.csv", pd.DataFrame(
        {"run_at": ["2024-05-01", "2024-06-01"], "forecast_wape": [.2, .18], "naive_wape": [.3, .26]}))
    return out


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(results, page):
    app = render(page)
    assert not app.exception and not app.error, app.error


@pytest.mark.parametrize("page", PAGES)
def test_missing_results_show_how_to_create_them(empty, page):
    app = render(page)
    assert not app.exception and not app.error
    assert "run_pipeline.py" in app.info[0].value


def test_unreadable_results_show_a_message_not_a_traceback(results):
    (results / "inventory" / "inventory_recommendations.csv").write_text("productid\n1\n")
    app = render("inventory")
    assert not app.exception and "could not be read" in app.error[0].value


def test_critical_alerts_count_every_critical_alert_not_only_stockouts(results):
    summary = data.inventory_summary(data.inventory(), data.alerts())
    assert summary["critical"] == 2 and summary["to_order"] == 2 and summary["active"] == 3
    assert summary["out_of_stock"] == 1 and summary["excess_value"] == 800


def test_priority_order_is_high_medium_low_not_alphabetical(results):
    assert data.inventory()["priority"].tolist() == ["High", "Medium", "Low"]


def test_months_after_the_last_forecastable_month_are_partial(results):
    revenue = data.monthly_revenue(pd.Timestamp("2024-04-01"))
    assert revenue["complete"].tolist() == [True, True, False, False]      # May passes is_complete alone


def test_customer_without_orders_gets_an_explanation(results):
    app = render("recommendations")
    app.number_input(key="rec_customer").set_value(999).run()
    assert not app.exception and "no orders" in app.info[0].value


def test_filters_with_no_match_do_not_break_the_page(results):
    app = render("inventory")
    app.multiselect(key="inventory_priority").set_value(["Low"]).run()
    assert not app.exception and "Nothing matches" in app.info[0].value


def test_model_warnings_reach_the_overview(results):
    assert "AUC 0.55" in render("overview").warning[0].value


def test_at_risk_threshold_matches_the_model():
    assert views.AT_RISK == AT_RISK_THRESHOLD


@pytest.mark.parametrize("profile", ROLES)
@pytest.mark.parametrize("page", ["overview", "product"])
def test_every_profile_renders_its_home_and_product_view(results, page, profile):
    app = render(page, profile)
    assert not app.exception and not app.error, app.error


def test_profiles_change_what_the_home_page_shows(results):
    assert len({text(render("overview", p)) for p in ROLES}) == len(ROLES)
    assert "Purchasing" in text(render("overview", "buyer"))


def test_product_lookup_shows_every_fact_to_every_profile(results):
    for profile in ROLES:
        shown = text(render("product", profile))
        for heading in ("Stock and demand", "Replenishment", "Storage", "Value"):
            assert heading in shown, (profile, heading)


def test_profile_pages_and_fact_groups_exist():
    from dashboard.profiles import PROFILES
    assert set(PROFILES) == set(ROLES)
    everything = set(PROFILES["operations"].pages)
    assert all(set(p.pages) <= everything and p.pages[0] == "overview" for p in PROFILES.values())


def test_sales_at_risk_counts_only_products_without_stock(results):
    df = data.product_details().set_index("productid")
    assert df["exposed_revenue"].to_dict() == {2: 12.0, 1: 0.0, 3: 0.0}      # 3 units x $4
    assert df.loc[3, "holding_cost"] == pytest.approx(200)                    # 25% of 800


def test_unrecorded_shelves_are_named_as_such(results):
    places = data.locations().set_index("productid")
    assert places.loc[1, ["shelf", "bin"]].tolist() == ["A", "1"]
    assert places.loc[3, ["shelf", "bin"]].tolist() == ["Not recorded", "–"]
