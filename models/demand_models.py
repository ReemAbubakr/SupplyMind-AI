"""
Demand models used by the pipeline (models/forecasting.py) and the research lab (experiments/).

    ChannelSplitGBM   production model: next-month units = reseller part + online part.
                      Reseller part: global LightGBM (batch- and cycle-driven demand).
                      Online part: last month's online units per day x days in the target month (default),
                      last month unchanged ("naive"), or a second LightGBM ("gbm").
                      Selected in experiments/ (stages 3-5) on validation origins: the naive
                      online part beat the LightGBM online part (WAPE 0.283 vs 0.295, 95% CI of
                      the difference [-0.018, -0.005]).
    simple baselines  Naive, Seasonal-3, MA-3, MA-6 on the same feature rows

Training rows are recency-weighted: 0.5 ** (age in months / half_life).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from config.config import FORECAST_LGB_PARAMS, FORECAST_ONLINE, FORECAST_RECENCY_HALF_LIFE, RANDOM_STATE
from scripts.forecasting.demand_features import TARGET, feature_list

# own + lifecycle + product + channel + reseller cycle, plus siblings' due reseller units
FEATURES = feature_list(["own", "lifecycle", "product", "channel", "cycle"]) + ["sub_r_due", "mdl_r_due"]
CHANNEL_TARGETS = {"reseller": "target_reseller", "online": "target_online"}


def add_channel_targets(df: pd.DataFrame, horizon: int = 1) -> pd.DataFrame:
    """Next-month units per channel (the parts of `target`)."""
    df = df.copy()
    g = df.groupby("productid")
    df["target_reseller"] = g["units_reseller"].shift(-horizon)
    df["target_online"] = g["units_online"].shift(-horizon)
    return df


def recency_weights(months: pd.Series, half_life: float | None = FORECAST_RECENCY_HALF_LIFE) -> np.ndarray | None:
    if not half_life:
        return None
    newest = months.max()
    age = (newest.year - months.dt.year) * 12 + (newest.month - months.dt.month)
    return (0.5 ** (age / half_life)).to_numpy()


class ChannelSplitGBM:
    """Reseller units from a global LightGBM + online units (last month or LightGBM)."""

    def __init__(self, features: list[str] | None = None, params: dict | None = None,
                 objective: str = "poisson", half_life: float | None = FORECAST_RECENCY_HALF_LIFE,
                 online: str = FORECAST_ONLINE):
        if online not in ("days", "naive", "gbm"):
            raise ValueError("online must be 'days', 'naive' or 'gbm'")
        self.online = online
        self.features = list(features or FEATURES)
        self.params = {**FORECAST_LGB_PARAMS, **(params or {})}
        self.objective = objective
        self.half_life = half_life

    def _new_model(self):
        import lightgbm as lgb
        return lgb.LGBMRegressor(objective=self.objective, subsample=0.8, subsample_freq=1, verbose=-1,
                                 n_jobs=4, random_state=RANDOM_STATE, **self.params)

    def fit(self, rows: pd.DataFrame) -> "ChannelSplitGBM":
        rows = rows[rows[TARGET].notna()]
        weights = recency_weights(rows["month"], self.half_life)
        self.models_ = {}
        channels = CHANNEL_TARGETS if self.online == "gbm" else {"reseller": CHANNEL_TARGETS["reseller"]}
        for channel, target in channels.items():
            self.models_[channel] = self._new_model().fit(rows[self.features], rows[target], sample_weight=weights)
        self.trained_until_ = rows["target_month"].max()
        return self

    def predict_channels(self, rows: pd.DataFrame) -> pd.DataFrame:
        out = pd.DataFrame({c: np.clip(m.predict(rows[self.features]), 0, None) for c, m in self.models_.items()},
                           index=rows.index)
        if self.online != "gbm":
            out["online"] = rows["o_lag0"].fillna(0).to_numpy(float)
        if self.online == "days":
            out["online"] *= (rows["target_month"].dt.days_in_month / rows["month"].dt.days_in_month).to_numpy(float)
        out["total"] = out["reseller"] + out["online"]
        return out

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        return self.predict_channels(rows)["total"].to_numpy()

    def feature_importance(self) -> pd.DataFrame:
        """Gain importance per channel model, as a share of that model's total gain."""
        frames = []
        for channel, model in self.models_.items():
            gain = model.booster_.feature_importance("gain")
            frames.append(pd.DataFrame({"feature": self.features, "channel": channel, "gain_share": gain / gain.sum()}))
        table = pd.concat(frames).pivot(index="feature", columns="channel", values="gain_share").fillna(0)
        return table.assign(mean=table.mean(axis=1)).sort_values("mean", ascending=False).reset_index()


def channel_split_forecaster(**kwargs):
    """Backtest adapter: retrain on `train`, predict `rows`."""
    def forecast(train: pd.DataFrame, rows: pd.DataFrame) -> np.ndarray:
        return ChannelSplitGBM(**kwargs).fit(train).predict(rows)
    return forecast


# --- simple baselines ------------------------------------------------------------------------

def naive(train, rows):
    return rows["lag0"].to_numpy(float)


def seasonal3(train, rows):
    return rows["lag2"].fillna(rows["mean3"]).fillna(0).to_numpy(float)


def ma3(train, rows):
    return rows["mean3"].to_numpy(float)


def ma6(train, rows):
    return rows["mean6"].to_numpy(float)


BASELINES = {"Naive": naive, "Seasonal-3": seasonal3, "Moving Average 3": ma3, "Moving Average 6": ma6}
