"""
Stage 3c: candidate configuration + nested Optuna tuning.

Tuning uses the 6 origins BEFORE the validation window ("inner" folds); the validation window
only confirms. The test window is not touched.

    python -m experiments.run_stage3c [--trials 40]
"""

from __future__ import annotations

import argparse
import json
import logging

import numpy as np
import pandas as pd

from experiments.backtest import RESULTS_DIR, Folds, Run, bootstrap_wape_diff, evaluate, run_backtest, wape
from experiments.baselines import naive
from experiments.features import build_features, feature_list
from experiments.gbm import DEFAULT_LGB, add_channel_targets, gbm_forecaster
from experiments.panel import REBUCKETED, build_panel

FEATURES = feature_list(["own", "lifecycle", "product", "channel", "cycle"]) + ["sub_r_due", "mdl_r_due"]


def inner_folds(folds: Folds, n: int = 6) -> Folds:
    first_val = folds.validation[0]
    inner = [first_val - pd.DateOffset(months=k) for k in range(n, 0, -1)]
    return Folds(validation=inner, test=[])


def main(trials: int):
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    df = add_channel_targets(build_features(build_panel(REBUCKETED)))
    folds = Folds.for_panel(df)
    inner = inner_folds(folds)
    rep = REBUCKETED.name

    def objective(trial):
        params = dict(
            n_estimators=trial.suggest_int("n_estimators", 150, 900, step=50),
            learning_rate=trial.suggest_float("learning_rate", 0.01, 0.1, log=True),
            num_leaves=trial.suggest_int("num_leaves", 4, 48),
            min_child_samples=trial.suggest_int("min_child_samples", 5, 60),
            colsample_bytree=trial.suggest_float("colsample_bytree", 0.4, 1.0),
            reg_lambda=trial.suggest_float("reg_lambda", 1e-3, 10, log=True),
        )
        pred = run_backtest(df, gbm_forecaster(FEATURES, channel_split=True, params=params), inner, "validation")
        return wape(pred["actual"], pred["prediction"])

    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=42))
    study.enqueue_trial({k: DEFAULT_LGB[k] for k in ["n_estimators", "learning_rate", "num_leaves",
                                                     "min_child_samples", "colsample_bytree", "reg_lambda"]})
    study.optimize(objective, n_trials=trials)
    default_inner = study.trials[0].value
    print(f"inner-fold WAPE: default {default_inner:.4f} -> tuned {study.best_value:.4f}")
    print("best params:", json.dumps(study.best_params))

    _, ref = evaluate(df, naive, Run("Naive", rep, "validation"), folds)
    rows = []
    for label, params in [("default", None), ("optuna", study.best_params)]:
        name = f"LGB channel-split [{label}]"
        result, pred = evaluate(df, gbm_forecaster(FEATURES, channel_split=True, params=params),
                                Run(name, rep, "validation", {"channel_split": True, "params": params or "default",
                                                              "tuned_on": "inner origins"}, FEATURES), folds)
        b = bootstrap_wape_diff(pred, ref)
        rows.append({"name": name, **result, "vs_naive": f"{b['diff']:+.3f} [{b['ci_low']:+.3f}, {b['ci_high']:+.3f}]"})
    table = pd.DataFrame(rows)
    print(table[["name", "WAPE", "MAE", "bias", "vs_naive"]].to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    (RESULTS_DIR / "stage3c_optuna.json").write_text(json.dumps(
        {"inner_origins": [str(o.date()) for o in inner.validation], "trials": trials,
         "inner_wape_default": default_inner, "inner_wape_best": study.best_value,
         "best_params": study.best_params, "validation": rows}, indent=2, default=str))


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    p = argparse.ArgumentParser(); p.add_argument("--trials", type=int, default=40)
    main(p.parse_args().trials)
