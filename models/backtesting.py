"""
Rolling-origin backtest protocol, metrics and segment breakdowns (shared by the pipeline and experiments/).

Protocol
    origins      every month T in the evaluation window; for each T the model is trained on
                 rows whose target month is <= T (all information known at T) and predicts
                 the rows of origin T (targets at T + h). Expanding window, retrained per T.
    validation   the N_VALIDATION origins before the test origins: model and feature selection,
                 hyperparameter tuning, ensemble weights, interval calibration.
    test         the last N_TEST origins: final scores only, never used for any choice.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from scripts.forecasting.demand_features import TARGET

log = logging.getLogger(__name__)

from config.config import FORECAST_TEST_ORIGINS as N_TEST
from config.config import FORECAST_VALIDATION_ORIGINS as N_VALIDATION

# A forecaster takes (train rows, rows to predict) and returns predictions for the latter.
Forecaster = Callable[[pd.DataFrame, pd.DataFrame], np.ndarray]


@dataclass
class Folds:
    validation: list[pd.Timestamp]
    test: list[pd.Timestamp]

    @classmethod
    def for_panel(cls, df: pd.DataFrame, horizon: int = 1) -> "Folds":
        origins = sorted(df.loc[df[TARGET].notna(), "month"].unique())
        origins = [pd.Timestamp(o) for o in origins]
        return cls(validation=origins[-(N_TEST + N_VALIDATION):-N_TEST], test=origins[-N_TEST:])

    def origins(self, split: str) -> list[pd.Timestamp]:
        return {"validation": self.validation, "test": self.test, "all": self.validation + self.test}[split]


def train_rows(df: pd.DataFrame, origin: pd.Timestamp) -> pd.DataFrame:
    """Labelled rows whose target month is known at `origin`."""
    return df[df[TARGET].notna() & (df["target_month"] <= origin)]


def run_backtest(df: pd.DataFrame, forecaster: Forecaster, folds: Folds, split: str = "validation") -> pd.DataFrame:
    """Predictions for every labelled row of the chosen origins: month, productid, actual, prediction."""
    out = []
    for origin in folds.origins(split):
        rows = df[(df["month"] == origin) & df[TARGET].notna()]
        if rows.empty:
            continue
        pred = np.asarray(forecaster(train_rows(df, origin), rows), dtype=float)
        out.append(pd.DataFrame({"month": origin, "productid": rows["productid"].to_numpy(),
                                 "actual": rows[TARGET].to_numpy(), "prediction": np.clip(pred, 0, None)}))
    return pd.concat(out, ignore_index=True)


# ---------------------------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------------------------

def wape(a, p) -> float:
    a, p = np.asarray(a, float), np.asarray(p, float)
    return float(np.abs(a - p).sum() / a.sum()) if a.sum() else float("nan")


def metrics(pred: pd.DataFrame) -> dict:
    a, p = pred["actual"].to_numpy(float), pred["prediction"].to_numpy(float)
    return {
        "WAPE": wape(a, p),
        "MAE": float(np.abs(a - p).mean()),
        "RMSE": float(np.sqrt(((a - p) ** 2).mean())),
        "bias": float((p.sum() - a.sum()) / a.sum()) if a.sum() else float("nan"),   # + = over-forecast
        "rows": int(len(a)),
        "units": float(a.sum()),
    }


def by_month(pred: pd.DataFrame) -> pd.DataFrame:
    return pred.groupby("month").apply(lambda g: pd.Series(metrics(g)), include_groups=False).reset_index()


def segment_table(pred: pd.DataFrame, segments: pd.DataFrame, column: str) -> pd.DataFrame:
    """WAPE / bias per value of a segment column (segments indexed by month, productid)."""
    merged = pred.merge(segments[["month", "productid", column]], on=["month", "productid"], how="left")
    return merged.groupby(column).apply(lambda g: pd.Series(metrics(g)), include_groups=False).reset_index()


def bootstrap_wape_diff(a: pd.DataFrame, b: pd.DataFrame, n: int = 1000, seed: int = 42) -> dict:
    """
    Product-cluster bootstrap of WAPE(a) - WAPE(b) on the same rows. Negative = a is better.
    Products are resampled (not rows) because errors within a product are correlated.
    """
    m = a.merge(b, on=["month", "productid", "actual"], suffixes=("_a", "_b"))
    per = m.assign(ea=(m["actual"] - m["prediction_a"]).abs(), eb=(m["actual"] - m["prediction_b"]).abs()) \
           .groupby("productid")[["ea", "eb", "actual"]].sum()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(per), size=(n, len(per)))
    ea, eb, act = (per[c].to_numpy()[idx].sum(axis=1) for c in ["ea", "eb", "actual"])
    diff = (ea - eb) / act
    point = (per["ea"].sum() - per["eb"].sum()) / per["actual"].sum()
    return {"diff": float(point), "ci_low": float(np.percentile(diff, 2.5)),
            "ci_high": float(np.percentile(diff, 97.5)), "p_a_better": float((diff < 0).mean())}


# ---------------------------------------------------------------------------------------------
# Segments for error analysis (computed from information up to each origin)
# ---------------------------------------------------------------------------------------------

def segments(df: pd.DataFrame) -> pd.DataFrame:
    s = df[["month", "productid", "category", "age", "mean6", "zero_share", "size_cv"]].copy()
    r = df.groupby("productid")["units_reseller"].cumsum()
    u = df.groupby("productid")["units"].cumsum()
    share = (r / u.replace(0, np.nan)).fillna(0)
    s["channel"] = np.select([share >= 0.8, share <= 0.2], ["reseller", "online"], "mixed")
    s["history"] = pd.cut(df["age"], [-1, 2, 6, 12, 1000], labels=["0-2 m", "3-6 m", "7-12 m", "13+ m"]).astype(str)
    adi = 1 / (1 - df["zero_share"]).clip(lower=1e-9)
    cv2 = df["size_cv"].fillna(0) ** 2
    s["demand_class"] = np.select([(adi < 1.32) & (cv2 < 0.49), adi < 1.32, cv2 < 0.49],
                                  ["smooth", "erratic", "intermittent"], "lumpy")
    s["volume"] = pd.cut(df["mean6"], [-0.1, 5, 20, 60, 1e9], labels=["<=5", "5-20", "20-60", ">60"]).astype(str)
    return s
