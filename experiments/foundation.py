"""
Zero-shot time-series foundation models as backtest forecasters.

For each origin T and product, the context is the product's monthly history up to and
including T (from its first sale, at most 35 points); the model predicts T + 1 without
any training on this data. Point forecast = predicted median (optimal for absolute error);
the 10% / 90% quantiles are kept for interval experiments.

    Chronos-Bolt small / base   amazon/chronos-bolt-{small,base}        Apache-2.0
    Chronos-2                   amazon/chronos-2                        Apache-2.0
    TimesFM 2.5 (200M)          google/timesfm-2.5-200m-pytorch         Apache-2.0
    Moirai (uni2ts)             not run: uni2ts 2.0 pins numpy 1.26 / torch < 2.5, which
                                have no builds for the project's Python 3.14

All inference runs locally on CPU. Predictions are cached per (model, series) so repeated
experiments do not recompute them.
"""

from __future__ import annotations

import logging
import time
from functools import lru_cache

import numpy as np
import pandas as pd

from experiments.backtest import RESULTS_DIR

log = logging.getLogger(__name__)
CACHE_DIR = RESULTS_DIR / "foundation_cache"
QUANTILES = [0.1, 0.5, 0.9]

MODELS = {
    "Chronos-Bolt-small": ("chronos", "amazon/chronos-bolt-small"),
    "Chronos-Bolt-base": ("chronos", "amazon/chronos-bolt-base"),
    "Chronos-2": ("chronos2", "amazon/chronos-2"),
    "TimesFM-2.5": ("timesfm", "google/timesfm-2.5-200m-pytorch"),
}


@lru_cache(maxsize=4)
def load(model_name: str):
    kind, repo = MODELS[model_name]
    import torch
    torch.set_num_threads(8)
    if kind in ("chronos", "chronos2"):
        from chronos import BaseChronosPipeline
        return kind, BaseChronosPipeline.from_pretrained(repo, device_map="cpu", dtype=torch.float32)
    import timesfm
    model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(repo)
    model.compile(timesfm.ForecastConfig(max_context=64, max_horizon=16, normalize_inputs=True,
                                         use_continuous_quantile_head=True, force_flip_invariance=True,
                                         infer_is_positive=True, fix_quantile_crossing=True))
    return kind, model


def predict_batch(model_name: str, contexts: list[np.ndarray]) -> np.ndarray:
    """
    (n, 3) array of the 10% / 50% / 90% quantiles of the next value for each context.
    All-zero contexts (e.g. the online series of reseller-only products) are answered with 0
    without calling the model: TimesFM 2.5 does not return on them, and 0 is the only sensible
    zero-shot answer.
    """
    out = np.zeros((len(contexts), 3))
    live = [i for i, c in enumerate(contexts) if np.any(c)]
    if live:
        out[live] = _predict(model_name, [contexts[i] for i in live])
    return out


def _predict(model_name: str, contexts: list[np.ndarray]) -> np.ndarray:
    kind, model = load(model_name)
    if kind == "timesfm":
        _, q = model.forecast(horizon=1, inputs=[c.astype(float) for c in contexts])
        # quantile head: index 0 = mean, then deciles 0.1 .. 0.9
        return np.stack([q[:, 0, 1], q[:, 0, 5], q[:, 0, 9]], axis=1)
    import torch
    inputs = [torch.tensor(c, dtype=torch.float32) for c in contexts]
    if kind == "chronos2":
        quant, _ = model.predict_quantiles([c.reshape(1, -1) for c in contexts], prediction_length=1,
                                           quantile_levels=QUANTILES)
        return np.stack([q[0, 0].numpy() for q in quant])
    quant, _ = model.predict_quantiles(inputs, prediction_length=1, quantile_levels=QUANTILES)
    return quant[:, 0, :].numpy()


def forecast_panel(panel: pd.DataFrame, model_name: str, origins: list[pd.Timestamp],
                   column: str = "units", representation: str = "rebucketed") -> pd.DataFrame:
    """Quantile forecasts for every (product, origin) with a row at the origin; cached on disk."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{model_name}_{representation}_{column}.csv"
    cached = pd.read_csv(path, parse_dates=["month"]) if path.exists() else pd.DataFrame()
    done = set(map(tuple, cached[["month", "productid"]].astype(str).to_numpy())) if len(cached) else set()

    series = {pid: g.set_index("month")[column] for pid, g in panel.groupby("productid")}
    new = []
    for origin in origins:
        rows = panel[(panel["month"] == origin)]
        todo = [p for p in rows["productid"] if (str(origin.date()), str(p)) not in done]
        if not todo:
            continue
        started = time.time()
        contexts = [series[p].loc[:origin].to_numpy(float) for p in todo]
        q = np.clip(predict_batch(model_name, contexts), 0, None)
        new.append(pd.DataFrame({"month": origin, "productid": todo, "q10": q[:, 0], "q50": q[:, 1], "q90": q[:, 2]}))
        log.info("%s %s %s: %d series in %.1fs", model_name, column, origin.date(), len(todo), time.time() - started)
    if new:
        cached = pd.concat([cached, *new], ignore_index=True)
        cached.to_csv(path, index=False)
    return cached


def foundation_forecaster(panel: pd.DataFrame, model_name: str, origins: list[pd.Timestamp],
                          channel_split: bool = False, representation: str = "rebucketed"):
    """Backtest forecaster that looks up (cached) zero-shot medians."""
    columns = ["units_reseller", "units_online"] if channel_split else ["units"]
    tables = [forecast_panel(panel, model_name, origins, c, representation).set_index(["month", "productid"])["q50"]
              for c in columns]
    median = sum(tables)

    def forecast(train, rows):
        keys = pd.MultiIndex.from_arrays([rows["month"], rows["productid"]])
        return median.reindex(keys).to_numpy()

    return forecast
