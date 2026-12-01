"""
Baseline forecasters for the backtest (horizon 1).

Simple:        Naive (month t), Seasonal-3 (t-2, the reseller cycle), MA-3, MA-6
Statistical:   SES (simple exponential smoothing, alpha fitted per series)
Intermittent:  Croston, SBA (Syntetos-Boylan approximation), TSB (Teunter-Syntetos-Babai)
Legacy:        the current production models (models/forecasting.py) re-run on the same folds:
               HGB-Poisson, HGB-Poisson-Scaled, Ensemble, with recency weighting (half-life 12)

Products without enough history for a method fall back to the mean of what exists, so
every forecaster predicts every row and all methods are scored on identical rows.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.base import clone
from threadpoolctl import threadpool_limits

from experiments.features import LEGACY, TARGET


def _fallback(rows: pd.DataFrame, primary: str) -> np.ndarray:
    return rows[primary].fillna(rows["mean3"]).fillna(0).to_numpy()


def naive(train, rows):
    return rows["lag0"].to_numpy()


def seasonal3(train, rows):
    return _fallback(rows, "lag2")


def ma3(train, rows):
    return rows["mean3"].to_numpy()


def ma6(train, rows):
    return rows["mean6"].to_numpy()


SIMPLE = {"Naive": naive, "Seasonal-3": seasonal3, "MA-3": ma3, "MA-6": ma6}


# ---------------------------------------------------------------------------------------------
# Series-based methods: need each product's history up to the origin
# ---------------------------------------------------------------------------------------------

def _croston(y: np.ndarray, alpha: float = 0.1, variant: str = "croston") -> float:
    nz = np.flatnonzero(y)
    if len(nz) == 0:
        return 0.0
    z, p, q = y[nz[0]], float(nz[0] + 1), 1
    for t in range(nz[0] + 1, len(y)):
        if y[t] > 0:
            z = z + alpha * (y[t] - z)
            p = p + alpha * (q - p)
            q = 1
        else:
            q += 1
    f = z / p
    return f * (1 - alpha / 2) if variant == "sba" else f


def _tsb(y: np.ndarray, alpha: float = 0.1, beta: float = 0.1) -> float:
    nz = np.flatnonzero(y)
    if len(nz) == 0:
        return 0.0
    z, prob = y[nz[0]], 1.0 / (nz[0] + 1)
    for t in range(nz[0] + 1, len(y)):
        occurred = y[t] > 0
        prob = prob + beta * (occurred - prob)
        if occurred:
            z = z + alpha * (y[t] - z)
    return prob * z


def _ses(y: np.ndarray) -> float:
    if len(y) < 4:
        return float(np.mean(y))
    from statsmodels.tsa.holtwinters import SimpleExpSmoothing
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = SimpleExpSmoothing(y.astype(float), initialization_method="estimated").fit()
    return float(fit.forecast(1)[0])


def series_forecaster(panel: pd.DataFrame, method) -> callable:
    """Wrap a series method: for each row, use the product's units up to the row's month."""
    series = {pid: g.set_index("month")["units"] for pid, g in panel.groupby("productid")}

    def forecast(train, rows):
        out = []
        for pid, month in zip(rows["productid"], rows["month"]):
            y = series[pid].loc[:month].to_numpy(float)
            out.append(max(method(y), 0.0))
        return np.array(out)

    return forecast


def series_methods(panel: pd.DataFrame) -> dict:
    return {
        "SES": series_forecaster(panel, _ses),
        "Croston": series_forecaster(panel, lambda y: _croston(y, variant="croston")),
        "SBA": series_forecaster(panel, lambda y: _croston(y, variant="sba")),
        "TSB": series_forecaster(panel, _tsb),
    }


# ---------------------------------------------------------------------------------------------
# Legacy production models, same definitions as models/forecasting.py
# ---------------------------------------------------------------------------------------------

def recency_weights(months: pd.Series, half_life: float | None = 12) -> np.ndarray | None:
    if not half_life:
        return None
    newest = months.max()
    age = (newest.year - months.dt.year) * 12 + (newest.month - months.dt.month)
    return (0.5 ** (age / half_life)).to_numpy()


def legacy_forecaster(model_name: str, half_life: float | None = 12, mature_only_fallback: str = "mean3"):
    """The production v1 candidate `model_name` on the backtest (see models.forecasting_legacy)."""
    from models.forecasting_legacy import backtest_forecaster
    return backtest_forecaster(model_name, half_life, mature_only_fallback)


# Production code names the category code "category_code"; here it is "category_code_legacy".
LEGACY_PROD_NAMES = LEGACY
PROD_FEATURES = [("category_code" if c == "category_code_legacy" else c) for c in LEGACY]
