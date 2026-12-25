"""Rolling forecast intervals, safety-stock sigma, the online adjustment and the metrics summary."""

import json

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

from models.demand_models import ChannelSplitGBM
from models.intervals import apply_scaled_interval, fit_safety_sigma, fit_scaled_interval, rolling_intervals


@pytest.fixture
def backtest():
    rng = np.random.default_rng(0)
    frames = []
    for i, month in enumerate(pd.date_range("2024-01-01", periods=14, freq="MS")):
        p = rng.uniform(5, 400, 300)
        noise = 1.0 if i < 7 else 0.5                      # errors halve in the second half
        frames.append(pd.DataFrame({"month": month, "productid": range(300), "prediction": p,
                                    "actual": np.clip(p + noise * np.sqrt(p + 1) * rng.normal(0, 2, 300), 0, None)}))
    return pd.concat(frames, ignore_index=True)


def test_intervals_reach_their_target_and_follow_the_error_level(backtest):
    months = sorted(backtest["month"].unique())
    result = rolling_intervals(backtest, months[6:])
    inside = (result["actual"] >= result["lower_bound"]) & (result["actual"] <= result["upper_bound"])
    assert inside[result["month"] == months[6]].mean() == pytest.approx(0.8, abs=0.07)
    width = (result["upper_bound"] - result["lower_bound"]).groupby(result["month"]).mean()
    assert width.iloc[-1] < 0.65 * width.iloc[0]


def test_calibration_uses_only_actuals_known_at_the_origin(backtest):
    months = sorted(backtest["month"].unique())
    changed = backtest.copy()
    changed.loc[changed["month"] >= months[8], "actual"] = 1e6          # the origin's own target and everything later
    a, b = rolling_intervals(backtest, [months[8]]), rolling_intervals(changed, [months[8]])
    for column in ("lower_bound", "upper_bound", "safety_sigma"):
        assert np.allclose(a[column], b[column])


def test_the_forecast_always_lies_inside_its_range():
    low, high = apply_scaled_interval([0.0, 10.0], {"low": 0.4, "high": 2.0})        # recent errors all positive
    assert (low <= [0.0, 10.0]).all() and (high >= [0.0, 10.0]).all() and (low >= 0).all()
    with pytest.raises(ValueError):
        fit_scaled_interval([], [])


def test_safety_sigma_covers_the_service_level_for_skewed_errors():
    rng = np.random.default_rng(1)
    p = rng.uniform(5, 200, 5000)
    actual = p + np.sqrt(p + 1) * (rng.exponential(2, 5000) - 2)        # long upper tail
    buffer = 1.65 * fit_safety_sigma(actual, p) * np.sqrt(p + 1)
    assert (actual <= p + buffer).mean() == pytest.approx(norm.cdf(1.65), abs=0.01)


def test_online_units_are_adjusted_for_the_days_in_the_month():
    model = ChannelSplitGBM(online="days")
    model.models_ = {}
    rows = pd.DataFrame({"o_lag0": [28.0, 31.0], "month": pd.to_datetime(["2014-02-01", "2014-03-01"]),
                         "target_month": pd.to_datetime(["2014-03-01", "2014-04-01"])})
    model.models_["reseller"] = type("Zero", (), {"predict": lambda self, x: np.zeros(len(x))})()
    model.features = ["o_lag0"]
    assert model.predict_channels(rows)["online"].round(6).tolist() == [31.0, 30.0]


def test_metrics_summary_marks_missing_values(tmp_path, monkeypatch):
    from scripts import build_metrics_summary as summary
    for name in ("OUTPUT_DIR", "ARTIFACT_DIR", "PROCESSED_DIR"):
        monkeypatch.setattr(summary, name, tmp_path)
    assert "not available" in "\n".join(summary.build())                      # no results at all: still a report
    (tmp_path / "forecasting").mkdir()
    (tmp_path / "forecasting" / "metrics.json").write_text(json.dumps(
        {"test": {"WAPE": 0.175}, "naive_test": {"WAPE": 0.256}, "interval_coverage_test": 0.55}))
    report = "\n".join(summary.build())
    assert "17.5%" in report and "too narrow" in report
