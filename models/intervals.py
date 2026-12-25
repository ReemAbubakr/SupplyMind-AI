"""
Prediction intervals for the demand forecast: rolling split-conformal, scaled by volume.

The error of a forecast p grows roughly with sqrt(p), as for counts. Past errors divided by sqrt(p + 1) are
therefore comparable across products, and their empirical quantiles give the interval. The quantiles come from
the latest backtest months only, so the width follows the current error level instead of one old period.

Chosen in experiments/run_stage6_intervals.py over the previous per-volume-group ratios.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from scipy.stats import norm

from config.config import FORECAST_INTERVAL, FORECAST_INTERVAL_ORIGINS, SERVICE_LEVEL_Z


def fit_scaled_interval(actual, predicted, interval: tuple[float, float] = FORECAST_INTERVAL) -> dict:
    """Lower and upper factor of sqrt(prediction + 1), with the finite-sample conformal correction."""
    actual, predicted = np.asarray(actual, float), np.asarray(predicted, float)
    if len(actual) == 0:
        raise ValueError("an interval needs at least one backtest month to calibrate on")
    score = np.sort((actual - predicted) / np.sqrt(predicted + 1))
    n = len(score)
    return {"low": float(score[max(int(np.floor(interval[0] * (n + 1))) - 1, 0)]),
            "high": float(score[min(int(np.ceil(interval[1] * (n + 1))) - 1, n - 1)]), "rows": n}


def apply_scaled_interval(predicted, calibration: dict) -> tuple[np.ndarray, np.ndarray]:
    predicted = np.asarray(predicted, float)
    size = np.sqrt(predicted + 1)
    # the forecast always lies inside its own range, also when recent errors were one-sided
    return (np.clip(predicted + min(calibration["low"], 0) * size, 0, None),
            predicted + max(calibration["high"], 0) * size)


def fit_safety_sigma(actual, predicted, z: float = SERVICE_LEVEL_Z) -> float:
    """
    Demand uncertainty for safety stock, as a factor of sqrt(prediction + 1). It is set so that z * sigma is the
    buffer that covered the service level norm.cdf(z) in past errors. Errors have a longer upper tail than a
    normal distribution, so a sigma taken from the 80% interval would miss the target.
    """
    level = float(norm.cdf(z))
    return max(fit_scaled_interval(actual, predicted, (1 - level, level))["high"], 0.0) / z


def rolling_intervals(predictions: pd.DataFrame, origins: list, window: int = FORECAST_INTERVAL_ORIGINS) -> pd.DataFrame:
    """
    Bounds and safety-stock sigma for the backtest predictions of `origins`. Each origin is calibrated on the latest `window` earlier
    origins: their target month is at most the origin itself, so their actuals were already known.
    """
    known, out = sorted(predictions["month"].unique()), []
    for origin in origins:
        earlier = [m for m in known if m < origin][-window:]
        past = predictions[predictions["month"].isin(earlier)]
        rows = predictions[predictions["month"] == origin].copy()
        rows["lower_bound"], rows["upper_bound"] = apply_scaled_interval(
            rows["prediction"], fit_scaled_interval(past["actual"], past["prediction"]))
        rows["safety_sigma"] = fit_safety_sigma(past["actual"], past["prediction"]) * np.sqrt(rows["prediction"] + 1)
        out.append(rows)
    return pd.concat(out, ignore_index=True)
