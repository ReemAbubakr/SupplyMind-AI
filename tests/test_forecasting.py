import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression

from models.forecasting_legacy import (
    FEATURES, TARGET, AverageEnsemble, ScaledTargetRegressor, apply_interval, apply_interval_groups, fit_interval,
    fit_interval_groups, recency_weights, walk_forward,
)
from scripts.forecasting.build_forecasting_dataset import (
    add_forecasting_features, add_target, build_continuous_demand, create_time_split,
)
from scripts.forecasting.evaluate_baselines import create_predictions


def demand_frame():
    months = pd.to_datetime(["2024-01-01", "2024-02-01", "2024-04-01", "2024-05-01"])
    return pd.DataFrame({"month": months, "productid": 1, "quantity_sold": [10, 20, 40, 50],
                         "sales": 1.0, "orders": 1})


def test_continuous_demand_fills_gaps_with_zero():
    out = build_continuous_demand(demand_frame())
    assert len(out) == 5
    assert out.loc[out["month"] == "2024-03-01", "quantity_sold"].item() == 0


def test_active_products_extend_to_last_month():
    df = pd.concat([demand_frame(), pd.DataFrame({"month": [pd.Timestamp("2024-07-01")], "productid": [2],
                                                  "quantity_sold": [5], "sales": [1.0], "orders": [1]})])
    out = build_continuous_demand(df, active_products={1})
    assert out[out["productid"] == 1]["month"].max() == pd.Timestamp("2024-07-01")


def test_features_use_only_past_and_target_is_next_month():
    df = build_continuous_demand(demand_frame())
    df = add_target(add_forecasting_features(df))
    row = df[df["month"] == "2024-04-01"].iloc[0]
    assert row["demand_lag_1"] == 0          # March
    assert row["demand_lag_2"] == 20         # February
    assert row["demand_mean_3_incl"] == pytest.approx((20 + 0 + 40) / 3)
    assert row[TARGET] == 50                  # May


def test_naive_baseline_uses_current_month():
    df = add_forecasting_features(build_continuous_demand(demand_frame()))
    preds = create_predictions(df)
    assert (preds["prediction_naive"] == preds["quantity_sold"]).all()


def test_time_split_is_chronological():
    months = pd.date_range("2023-01-01", periods=20, freq="MS")
    df = pd.DataFrame({"month": np.repeat(months, 2), "productid": [1, 2] * 20})
    train, val, test = create_time_split(df)
    assert train["month"].max() < val["month"].min() <= val["month"].max() < test["month"].min()


def synthetic_model_frame(n_months=8):
    rng = np.random.default_rng(0)
    months = pd.date_range("2024-01-01", periods=n_months, freq="MS")
    df = pd.DataFrame({"month": np.repeat(months, 5), "productid": np.tile(range(5), n_months)})
    for col in FEATURES:
        df[col] = rng.uniform(1, 10, len(df))
    df[TARGET] = 1.0
    df["split"] = "train"
    df.loc[df["month"] == months[-1], "split"] = "test"
    return df, months


def test_walk_forward_never_trains_on_the_month_it_predicts():
    df, months = synthetic_model_frame()
    df.loc[df["month"] == months[-1], TARGET] = 1000.0   # leakage would pull predictions up
    preds = walk_forward(DummyRegressor(strategy="mean"), df, "test")
    assert np.allclose(preds, 1.0)


def test_interval_groups_calibrate_small_and_large_products_separately():
    rng = np.random.default_rng(1)
    levels = np.r_[np.full(150, 10.0), np.full(150, 900.0)]            # small and large products
    predicted = np.r_[np.full(150, 10.0), np.full(150, 900.0)]
    noise = np.r_[rng.uniform(0.2, 2.5, 150), rng.uniform(0.9, 1.1, 150)]  # small ones far more volatile
    actual = (predicted + 1) * noise - 1
    calibration = fit_interval_groups(np.arange(1000.0), levels, actual, predicted)
    assert len(calibration["factors"]) == 2                            # 3-4 groups would leave <100 rows
    small, large = calibration["factors"]
    assert small[1] > large[1] and small[0] < large[0]                 # wider interval for small products
    lower, upper = apply_interval_groups([10.0, 900.0], [10.0, 900.0], calibration)
    assert upper[0] / 11 > upper[1] / 901


def test_interval_groups_fall_back_to_one_group_with_little_data():
    calibration = fit_interval_groups(np.arange(100.0), np.arange(50.0), np.ones(50), np.ones(50))
    assert calibration["edges"] == [] and len(calibration["factors"]) == 1


def test_recency_weights_halve_every_half_life():
    months = pd.Series(pd.to_datetime(["2023-01-01", "2023-07-01", "2024-01-01"]))
    assert recency_weights(months, half_life=12) == pytest.approx([0.5, 0.5 ** 0.5, 1.0])
    assert recency_weights(months, half_life=None) is None


def test_scaled_and_ensemble_regressors_fit_and_predict():
    df, _ = synthetic_model_frame()
    X, y = df[FEATURES], df[FEATURES[0]] * 2
    for model in [ScaledTargetRegressor(LinearRegression()), AverageEnsemble([LinearRegression(), LinearRegression()])]:
        pred = model.fit(X, y).predict(X)
        assert pred.shape == (len(df),)


def test_conformal_interval_contains_forecast():
    actual = pd.Series([0, 5, 10, 20, 50.0])
    predicted = pd.Series([2, 5, 12, 18, 40.0])
    factors = fit_interval(actual, predicted)
    lower, upper = apply_interval(np.array([0.0, 10.0, 100.0]), factors)
    assert (lower <= np.array([0, 10, 100])).all() and (upper >= np.array([0, 10, 100])).all()
    assert (lower >= 0).all()
