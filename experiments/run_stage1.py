"""
Stage 1: demand representation x baselines x legacy production models.

    python -m experiments.run_stage1                 # validation origins only
    python -m experiments.run_stage1 --split test    # final before/after only (logged)

Writes experiments/results/stage1_<split>.csv and appends every run to registry.jsonl.
"""

from __future__ import annotations

import argparse
import logging

import pandas as pd

from experiments.backtest import RESULTS_DIR, Folds, Run, evaluate
from experiments.baselines import SIMPLE, legacy_forecaster, series_methods
from experiments.features import LEGACY, build_features
from experiments.panel import AS_DATED, REBUCKETED, build_panel

log = logging.getLogger("stage1")


def main(split: str = "validation") -> pd.DataFrame:
    rows = []
    # Same calendar origins for both representations: the rebucketed panel ends one month
    # earlier (May 2014 is incomplete once the May-01 batch moves to April).
    folds = Folds.for_panel(build_features(build_panel(REBUCKETED)))
    for config in (AS_DATED, REBUCKETED):
        panel = build_panel(config)
        df = build_features(panel)
        log.info("[%s] %s origins %s -> %s", config.name, split, folds.origins(split)[0].date(),
                 folds.origins(split)[-1].date())
        methods = {**SIMPLE, **series_methods(panel)}
        methods.update({f"Legacy {m}": legacy_forecaster(m) for m in ["HGB-Poisson", "HGB-Poisson-Scaled", "Ensemble"]})
        for name, forecaster in methods.items():
            feats = LEGACY if name.startswith("Legacy") else []
            result, pred = evaluate(df, forecaster, Run(name, config.name, split, features=feats), folds)
            mature = pred.merge(df[["month", "productid", "demand_lag_6"]], on=["month", "productid"])
            mature = mature[mature["demand_lag_6"].notna()]
            from experiments.backtest import metrics
            rows.append({"representation": config.name, "method": name, **result,
                         "WAPE_mature_rows": metrics(mature)["WAPE"], "mature_rows": len(mature)})
    table = pd.DataFrame(rows)
    path = RESULTS_DIR / f"stage1_{split}.csv"
    table.to_csv(path, index=False)
    print(table.sort_values(["representation", "WAPE"]).to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    return table


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="validation", choices=["validation", "test"])
    main(parser.parse_args().split)
