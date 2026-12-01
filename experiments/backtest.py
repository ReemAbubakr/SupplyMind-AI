"""
Experiment registry on top of the shared backtest protocol (models/backtesting.py).

Every `evaluate` call appends one line to results/registry.jsonl: name, representation, split,
origins, parameters, features, metrics, run time and the predictions file, so it is visible how
often each split (in particular the test split) was used.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from config.config import PROJECT_ROOT
from models.backtesting import (  # noqa: F401  (re-exported for the stage scripts)
    Folds, Forecaster, bootstrap_wape_diff, by_month, metrics, run_backtest, segment_table, segments,
    train_rows, wape,
)

log = logging.getLogger(__name__)

RESULTS_DIR = PROJECT_ROOT / "experiments" / "results"
REGISTRY = RESULTS_DIR / "registry.jsonl"

# Registry
# ---------------------------------------------------------------------------------------------

@dataclass
class Run:
    name: str
    representation: str
    split: str
    params: dict = field(default_factory=dict)
    features: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])


def evaluate(df: pd.DataFrame, forecaster: Forecaster, run: Run, folds: Folds | None = None,
             save_predictions: bool = True) -> tuple[dict, pd.DataFrame]:
    """Backtest `forecaster`, log the run to the registry and return (metrics, predictions)."""
    folds = folds or Folds.for_panel(df)
    started = time.time()
    pred = run_backtest(df, forecaster, folds, run.split)
    seconds = time.time() - started
    result = metrics(pred)

    origins = folds.origins(run.split)
    entry = {
        "id": run.id, "at": datetime.now().isoformat(timespec="seconds"), "name": run.name,
        "representation": run.representation, "split": run.split,
        "origins": [str(origins[0].date()), str(origins[-1].date())],
        "train_from": str(df["month"].min().date()),
        "params": run.params, "features": run.features, "seconds": round(seconds, 1), **result,
        "by_month_wape": {str(r["month"].date()): round(r["WAPE"], 4) for _, r in by_month(pred).iterrows()},
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    if save_predictions:
        path = RESULTS_DIR / "predictions" / f"{run.id}.csv.gz"
        path.parent.mkdir(exist_ok=True)
        pred.to_csv(path, index=False)
        entry["predictions"] = str(path.relative_to(PROJECT_ROOT))
    with REGISTRY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, default=str) + "\n")
    log.info("%-34s %-11s %-10s WAPE %.4f bias %+.3f (%.1fs)", run.name, run.representation, run.split,
             result["WAPE"], result["bias"], seconds)
    return result, pred


def load_registry() -> pd.DataFrame:
    if not REGISTRY.exists():
        return pd.DataFrame()
    return pd.read_json(REGISTRY, lines=True)
