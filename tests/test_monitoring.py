from models.monitoring import health_checks

HEALTHY = {
    "recent_wape_model": 0.15, "recent_wape_naive": 0.20, "forecast_wape": 0.17,
    "service_level_achieved": 0.956, "service_level_target": 0.951,
    "churn_auc_model": 0.79, "churn_auc_rule": 0.29,
    "basket_hit_hybrid": 0.43, "basket_hit_popularity": 0.26,
}


def statuses(row, previous=None):
    return {c["check"]: c["status"] for c in health_checks(row, previous)}


def test_healthy_run_has_no_warnings():
    result = statuses(HEALTHY, previous={"forecast_wape": 0.17})
    assert set(result.values()) == {"ok"}


def test_demand_shift_and_degradation_are_flagged():
    shifted = HEALTHY | {"recent_wape_model": 0.40, "recent_wape_naive": 0.30, "forecast_wape": 0.25}
    result = statuses(shifted, previous={"forecast_wape": 0.17})
    assert result["forecast_vs_baseline_recent"] == "warning"
    assert result["forecast_degradation"] == "warning"          # 0.25 > 0.17 * 1.2


def test_forecast_is_compared_with_the_best_baseline_not_only_naive():
    # beats naive but loses to the best simple baseline -> warning
    row = HEALTHY | {"recent_wape_model": 0.30, "recent_wape_naive": 0.40, "recent_wape_baseline": 0.25}
    assert statuses(row, previous={"forecast_wape": 0.17})["forecast_vs_baseline_recent"] == "warning"


def test_bad_decisions_and_weak_models_are_flagged():
    bad = HEALTHY | {"service_level_achieved": 0.90, "churn_auc_model": 0.55, "basket_hit_hybrid": 0.20}
    result = statuses(bad)
    assert result["safety_stock"] == result["churn_model"] == result["recommendations"] == "warning"


def test_missing_metrics_are_not_reported_as_failures():
    result = statuses({})
    assert set(result.values()) == {"n/a"}
