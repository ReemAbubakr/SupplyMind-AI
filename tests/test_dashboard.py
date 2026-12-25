"""Dashboard: figures derived from the outputs, and every page rendered with and without results."""

import json
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import data, views
from dashboard.assistant import LocalAssistant
from database import decisions
from models.segmentation import AT_RISK_THRESHOLD

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["overview", "demand", "inventory", "product", "customers", "recommendations", "model_health"]
ROLES = ["planner", "finance", "growth", "mlops"]


def render(page: str, profile: str = "planner", module: str = "views") -> AppTest:
    app = AppTest.from_string(f"from dashboard import {module}\n{module}.{page}()", default_timeout=60)
    app.session_state["profile"] = profile
    return app.run()


def text(app: AppTest) -> str:
    return " ".join(m.value for m in app.markdown)


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    """Pages must work without PostgreSQL; the decision tests below provide their own log."""
    def refuse(*_):
        raise decisions.DecisionsUnavailable("no database in tests")
    monkeypatch.setattr(decisions, "_run", refuse)
    data.decisions.clear()


@pytest.fixture
def empty(tmp_path, monkeypatch):
    for name in ("OUTPUT_DIR", "FEATURE_DIR", "ARTIFACT_DIR", "PROCESSED_DIR", "REPORTS_DIR"):
        monkeypatch.setattr(data, name, tmp_path / name.lower())
    monkeypatch.setattr(data, "STATE_FILE", tmp_path / "pipeline_state.json")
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
    assert "Procurement" in text(render("overview", "finance"))


def test_product_lookup_shows_every_fact_to_every_profile(results):
    for profile in ROLES:
        shown = text(render("product", profile))
        for heading in ("Stock and demand", "Replenishment", "Storage", "Value"):
            assert heading in shown, (profile, heading)


def test_profile_pages_and_fact_groups_exist():
    from dashboard.profiles import PROFILES
    assert set(PROFILES) == set(ROLES)
    app = (ROOT / "dashboard" / "app.py").read_text(encoding="utf-8")
    assert all(p.pages[0] == "overview" and all(f'"{page}": st.Page(' in app for page in p.pages) for p in PROFILES.values())


def test_holding_cost_is_a_yearly_share_of_the_excess(results):
    assert data.product_details().set_index("productid").loc[3, "holding_cost"] == pytest.approx(200)      # 25% of 800


def test_unrecorded_shelves_are_named_as_such(results):
    places = data.locations().set_index("productid")
    assert places.loc[1, ["shelf", "bin"]].tolist() == ["A", "1"]
    assert places.loc[3, ["shelf", "bin"]].tolist() == ["Not recorded", "–"]


# ------------------------------------------------------------------------------- roles

@pytest.mark.parametrize("old, new", [("buyer", "finance"), ("sales", "growth"), ("warehouse", "planner"),
                                      ("MLOPS", "mlops"), ("nobody", "planner"), (None, "planner")])
def test_old_and_unknown_role_names_lead_to_a_valid_role(old, new):
    from config.roles import resolve_role
    assert resolve_role(old) == new


def test_data_validation_is_unavailable_until_a_run_writes_it(results):
    assert "Appears after the next pipeline run" in text(render("overview", "mlops"))
    (results / "monitoring" / "validation.json").write_text(json.dumps(
        {"checks": 38, "passed": 37, "errors": 0, "warnings": 1, "failed": []}))
    assert "37 of 38" in text(render("overview", "mlops"))


# ------------------------------------------------------------------------------- what-if

@pytest.fixture
def plan(results, monkeypatch):
    """Two purchased products and one made in-house."""
    from models import inventory as model
    path = results.parent / "inventory_dataset.csv"
    pd.DataFrame({
        "productid": [1, 2, 3], "name": ["Helmet", "Bottle", "Frame"], "category": ["Accessories"] * 2 + ["Components"],
        "makeflag": [0, 0, 1], "current_stock": [12.0, 500.0, 10.0], "avg_monthly_demand": [20.0, 5.0, 10.0],
        "std_monthly_demand": [6.0, 1.0, 3.0], "months_with_demand": [12] * 3, "lead_time_days": [15.0] * 3,
        "standardcost": [10.0] * 3, "finishedgoodsflag": [1] * 3, "is_active": [1] * 3, "reorderpoint": [10] * 3}).to_csv(path, index=False)
    monkeypatch.setattr(model, "INVENTORY_DATASET", path)
    monkeypatch.setattr(model, "FORECAST_PATH", results / "none.csv")
    return model


def test_what_if_defaults_are_the_current_plan(plan):
    assert (plan.what_if()["order_change"] == 0).all()


def test_vendor_delay_raises_reorder_points_of_purchased_products_only(plan):
    r = plan.what_if(vendor_delay_days=30).set_index("productid")
    assert r.loc[1, "new_reorder_point"] > r.loc[1, "reorder_point"]
    assert r.loc[3, "new_reorder_point"] == r.loc[3, "reorder_point"]


def test_a_higher_service_level_needs_more_safety_stock(plan):
    r = plan.what_if(service_level=0.99)
    assert (r["new_safety_stock"] >= r["safety_stock"]).all() and r["new_safety_stock"].sum() > r["safety_stock"].sum()


@pytest.mark.parametrize("bad", [{"service_level": 1.0}, {"service_level": 0.5}, {"vendor_delay_days": -1}, {"vendor_delay_days": 365}])
def test_what_if_rejects_impossible_values(plan, bad):
    with pytest.raises(ValueError):
        plan.what_if(**bad)


def test_what_if_page_reacts_to_the_sliders(plan):
    app = render("what_if", module="workflows")
    assert not app.exception and "This is the current plan" in app.info[0].value
    app.slider(key="whatif_delay").set_value(60).run()
    assert not app.exception and not app.error and not app.info


# ------------------------------------------------------------------------------- decisions

@pytest.fixture
def decision_log(monkeypatch):
    """The decision log in memory, with the same rule: the latest entry per item counts."""
    rows = []

    def record(kind, action, items, who, note="", results_at=None):
        if not who.strip():
            raise ValueError("a name is required")
        for i in items:
            rows.insert(0, dict(decisionid=len(rows), kind=kind, itemid=i["id"], itemname=i["name"], action=action,
                                quantity=i.get("quantity"), note=note, decidedby=who, decidedat=pd.Timestamp.now(tz="UTC"),
                                resultsat=results_at and results_at.replace(microsecond=0), basis=i.get("basis", {})))
        return len(items)

    def history(kind=None, limit=1000):
        return pd.DataFrame([r for r in rows if kind in (None, r["kind"])], columns=decisions.COLUMNS)

    def current(kind):
        latest = history(kind).drop_duplicates("itemid")
        return latest[latest["action"] != "withdrawn"]
    for name, function in {"record": record, "history": history, "current": current}.items():
        monkeypatch.setattr(decisions, name, function)
    return rows


@pytest.mark.parametrize("role", ROLES)
def test_decisions_page_explains_a_missing_database(results, role):
    app = render("decisions", role, "workflows")
    assert not app.exception and "PostgreSQL" in app.warning[0].value


def test_approve_and_undo_an_order(results, decision_log):
    app = render("decisions", "planner", "workflows")
    app.multiselect(key="reorder_items").set_value([1]).run()
    app.number_input(key="reorder_quantity_1").set_value(15)
    app.text_input(key="reorder_who").set_value("Reem")
    app.button(key="FormSubmitter:reorder_form-Save decision").click().run()
    assert not app.exception and "1 decision(s) saved" in app.toast[0].value
    entry = decision_log[0]
    assert (entry["itemid"], entry["action"], entry["quantity"], entry["decidedby"]) == (1, "approved", 15, "Reem")
    assert entry["basis"]["quantity"] == 20                                   # what was recommended is kept
    app.multiselect(key="reorder_undo").set_value([1])
    app.button(key="reorder_undo_button").click().run()
    assert [r["action"] for r in decision_log] == ["withdrawn", "approved"]


def test_a_decision_needs_a_name(results, decision_log):
    app = render("decisions", "growth", "workflows")
    app.multiselect(key="retention_items").set_value([200]).run()
    app.button(key="FormSubmitter:retention_form-Save decision").click().run()
    assert "name is required" in app.error[0].value and not decision_log


def test_deciding_many_items_at_once_needs_a_confirmation(results, decision_log, monkeypatch):
    from dashboard import workflows
    monkeypatch.setattr(workflows, "BULK", 1)
    app = render("decisions", "planner", "workflows")
    app.multiselect(key="reorder_items").set_value([1, 2]).run()
    app.text_input(key="reorder_who").set_value("Reem")
    app.button(key="FormSubmitter:reorder_form-Save decision").click().run()
    assert "confirm" in app.error[0].value and not decision_log
    app.checkbox(key="reorder_bulk_2").check()
    app.button(key="FormSubmitter:reorder_form-Save decision").click().run()
    assert len(decision_log) == 2


def finish(results, when: str) -> None:
    """Write the time of the last finished run, as run_pipeline.py does."""
    path = data.STATE_FILE
    path.write_text(json.dumps({"finished_at": when}))


def decide(action: str, item: int = 1) -> None:
    app = render("decisions", "planner", "workflows")
    app.multiselect(key="reorder_items").set_value([item]).run()
    app.radio(key="reorder_action").set_value(action)
    app.text_input(key="reorder_who").set_value("Reem")
    app.button(key="FormSubmitter:reorder_form-Save decision").click().run()
    assert not app.exception and app.toast


@pytest.mark.parametrize("role", ["planner", "finance"])
def test_decision_impact_follows_the_log(results, decision_log, role):
    finish(results, "2026-12-20T10:00:00")
    assert data.reorder_impact().value["open"] == 250
    decide("approved"), decide("deferred", 2)
    decide("approved")                                                      # deciding again does not count twice
    page = text(render("overview", role))
    assert "Approved spend" in page and "$200" in page and "Deferred spend" in page and "$50" in page
    result = data.reorder_impact()
    assert (result.approved_spend, result.count["approved"], result.high_open_value) == (200, 1, 50)
    decisions.record("reorder", "withdrawn", [{"id": 1, "name": "Helmet"}], "Reem")
    data.decisions.clear()                                                  # the page does this after an undo
    assert data.reorder_impact().approved_spend == 0


def test_a_new_run_makes_earlier_decisions_visibly_old(results, decision_log):
    finish(results, "2026-12-20T10:00:00")
    decide("approved")
    finish(results, "2026-12-21T10:00:00")
    home = render("overview", "finance")
    assert any("1 order" in w.value and "earlier results" in w.value for w in home.warning)
    assert data.reorder_impact().approved_spend == 0
    page = render("decisions", "planner", "workflows")
    page.radio(key="reorder_show").set_value("To confirm").run()
    assert list(page.dataframe[0].value["decision"]) == ["● Approved, earlier results"]
    decide("approved")                                                      # confirming moves it to the current run
    assert data.reorder_impact().approved_spend == 200


@pytest.mark.parametrize("role", ["planner", "finance"])
def test_decision_impact_without_a_database_shows_no_figures(results, role):
    app = render("overview", role)
    assert any("Not available" in i.value and "PostgreSQL" in i.value for i in app.info)
    assert "Approved spend" not in text(app)


# ------------------------------------------------------------------------------- data validation

def write_validation(results, **changes) -> None:
    report = {"run_at": "2026-12-20T09:59:00", "checks": 12, "passed": 12, "errors": 0, "warnings": 0, "failed": [], **changes}
    (results / "monitoring" / "validation.json").write_text(json.dumps(report))


def test_a_validation_warning_is_shown_in_its_own_words(results):
    write_validation(results, passed=11, warnings=1, failed=[
        {"level": "WARN", "table": "shelves", "check": "every shelf is counted", "status": "FAIL", "detail": "7 shelves skipped"}])
    app = render("overview", "mlops")
    row = app.dataframe[0].value.iloc[0]
    assert (row["level"], row["table"], row["check"], row["detail"]) == (
        "◆ Warning", "shelves", "every shelf is counted", "7 shelves skipped")
    assert any("validation.json" in c.value and "20 Dec 2026" in c.value for c in app.caption) and "11 of 12" in text(app)


def test_passed_and_failed_validation_look_different(results):
    write_validation(results)
    assert any("All 12 data checks passed" in s.value for s in render("overview", "mlops").success)
    write_validation(results, passed=11, errors=1, failed=[{"level": "ERROR", "table": "t", "check": "c", "detail": ""}])
    app = render("overview", "mlops")
    assert any("validation failed" in e.value for e in app.error) and app.dataframe[0].value["level"][0] == "▲ Error"


@pytest.mark.parametrize("content", ["", "{", "[]", '{"checks": 3}', '{"checks": 1, "passed": 1, "errors": 0, "warnings": 0, "failed": [3]}'])
def test_unreadable_validation_is_not_reported_as_missing_or_passed(results, content):
    (results / "monitoring" / "validation.json").write_text(content)
    app = render("overview", "mlops")
    assert not app.exception and any("could not be read" in e.value for e in app.error) and not app.success
    assert "Model checks" in text(app)                                      # the rest of the page still works


def test_missing_validation_says_how_to_create_it(results):
    app = render("overview", "mlops")
    assert any("No data validation yet" in i.value for i in app.info) and not app.error


# ------------------------------------------------------------------------------- assistant

def test_answers_come_from_the_results_and_name_their_source(results):
    ask = LocalAssistant().answer
    first = ask("What should I order first?", "planner")
    assert "2 products need an order" in first.text and "Bottle" in first.text and first.source == "inventory_recommendations.csv"
    assert "12 units of Helmet" in ask("forecast for product 1", "planner").text
    assert "at risk of leaving" in ask("Is customer 200 at risk?", "growth").text
    assert "no orders" in ask("Is customer 999 at risk?", "growth").text


SUMMARY = """# Metrics Summary

## Results

| Area | Measure | Result | Compared with |
|---|---|---:|---|
| Churn | Ranking quality (AUC) | 0.7 | rule: 0.6 |
| Segments | Stability | 1.00 |  |

## Models
"""


def test_answers_are_limited_to_what_was_named(results):
    ask = LocalAssistant().answer
    assert "1 product in Accessories" not in ask("excess stock in components", "finance").text
    assert "$800" in ask("excess stock in components", "finance").text
    assert "$0" in ask("excess stock in accessories", "finance").text
    assert "not only Accessories" in ask("how accurate is the forecast for accessories", "planner").text
    assert "other periods are not available" in ask("what was the forecast for march 2013", "planner").text


def test_model_quality_is_read_from_the_metrics_summary(results):
    ask = LocalAssistant().answer
    with pytest.raises(data.MissingResults):
        ask("how good is the churn model", "mlops")
    data.REPORTS_DIR.mkdir()
    (data.REPORTS_DIR / "metrics_summary.md").write_text(SUMMARY)
    answer = ask("how good is the churn model", "mlops")
    assert "0.7 (rule: 0.6)" in answer.text and "Stability" not in answer.text and answer.source == "reports/metrics_summary.md"


def test_decision_questions_admit_a_missing_database(results):
    answer = LocalAssistant().answer("What have we approved so far?", "finance")
    assert not answer.understood and "PostgreSQL" in answer.text and "$" not in answer.text


def test_unknown_questions_and_items_are_admitted_not_guessed(results):
    ask = LocalAssistant().answer
    for question in ("Why did the CEO resign?", "", "x" * 5000, "'; DROP TABLE ai.decision; --"):
        assert not ask(question, "planner").understood
    assert "no product 777" in ask("forecast for product 777", "planner").text


def test_answers_stay_within_the_role(results):
    for question in ("Which customers are at risk?", "which accounts might we lose"):
        refused = LocalAssistant().answer(question, "finance")
        assert not refused.understood and "Account & Growth Manager" in refused.text and "200" not in refused.text
    refused = LocalAssistant().answer("Which customers are at risk?", "finance")
    assert not refused.understood and "Account & Growth Manager" in refused.text and "200" not in refused.text


@pytest.mark.parametrize("role", ROLES)
def test_every_example_question_is_answered(results, decision_log, role):
    data.REPORTS_DIR.mkdir()
    (data.REPORTS_DIR / "metrics_summary.md").write_text(SUMMARY)
    (results / "monitoring" / "validation.json").write_text(json.dumps(
        {"checks": 38, "passed": 37, "errors": 0, "warnings": 1, "failed": []}))
    for question in LocalAssistant().examples(role):
        answer = LocalAssistant().answer(question, role)
        assert answer.understood and answer.source, question


def test_ask_page_answers_a_typed_question(results):
    app = render("ask", "planner", "workflows")
    app.text_input(key="ask_planner_text").set_value("How much money is tied up in excess stock?")
    app.button(key="FormSubmitter:ask_planner_form-Ask").click().run()
    assert not app.exception and "\\$800" in text(app)
    app.selectbox(key="ask_planner_example").set_value("What should I order first?").run()
    assert not app.exception and "need an order" in text(app)
