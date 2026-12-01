"""
Global gradient-boosting forecasters: one model across all products.

Options recorded in the registry:
    features        list of feature columns (see experiments.features.GROUPS)
    objective       'poisson' | 'tweedie' | 'l2' | 'l1'
    half_life       recency weighting of training rows (months), None = unweighted
    scaled          predict units / (mean6 + 1) and rescale (scale-free across products)
    channel_split   fit separate models for reseller and online units and add them
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from experiments.baselines import recency_weights
from experiments.features import TARGET

DEFAULT_LGB = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=20,
                   subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
                   verbose=-1, n_jobs=4, random_state=42)


def _lgb(objective: str, params: dict | None):
    import lightgbm as lgb
    p = {**DEFAULT_LGB, **(params or {})}
    if objective == "tweedie":
        p.update(objective="tweedie", tweedie_variance_power=p.pop("tweedie_variance_power", 1.3))
    else:
        p.update(objective={"l2": "regression", "l1": "regression_l1"}.get(objective, objective))
    return lgb.LGBMRegressor(**p)


def gbm_forecaster(features: list[str], objective: str = "poisson", half_life: float | None = 12,
                   scaled: bool = False, channel_split: bool = False, params: dict | None = None,
                   min_train_age: int = 0):
    """Return a forecaster(train, rows) for the backtest."""

    def fit_predict(train: pd.DataFrame, rows: pd.DataFrame, target: pd.Series, row_level: np.ndarray) -> np.ndarray:
        train = train[train["age"] >= min_train_age]
        target = target.loc[train.index]
        y = target.to_numpy(float)
        if scaled:
            y = y / (train["mean6"].to_numpy() + 1)
        model = _lgb("l2" if scaled and objective in ("poisson", "tweedie") else objective, params)
        model.fit(train[features], y, sample_weight=recency_weights(train["month"], half_life))
        pred = model.predict(rows[features])
        return pred * (row_level + 1) if scaled else pred

    def forecast(train: pd.DataFrame, rows: pd.DataFrame) -> np.ndarray:
        level = rows["mean6"].to_numpy()
        if not channel_split:
            return fit_predict(train, rows, train[TARGET], level)
        # next-month units per channel = channel units at t+1, i.e. the next row's channel units
        total = np.zeros(len(rows))
        for col in ["target_reseller", "target_online"]:
            total += np.clip(fit_predict(train, rows, train[col], level), 0, None)
        return total

    return forecast


def add_channel_targets(df: pd.DataFrame, horizon: int = 1) -> pd.DataFrame:
    df = df.copy()
    g = df.groupby("productid")
    df["target_reseller"] = g["units_reseller"].shift(-horizon)
    df["target_online"] = g["units_online"].shift(-horizon)
    return df
