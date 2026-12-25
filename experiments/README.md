# Forecasting research lab

Experiments that decide what goes into `models/forecasting.py`. Nothing here is used by the
production pipeline directly; a change is promoted only after it wins on the validation folds
and is then confirmed once on the test folds.

## Protocol

| | |
|---|---|
| Grain | product × month, one month ahead |
| Representation | `rebucketed` (reseller orders dated the 1st belong to the previous month) or `as-dated`; see `panel.py` and docs/Database_Analysis.md §4 |
| Backtest | rolling origin, expanding window, model retrained at every origin |
| Inner folds | 6 origins before validation: hyperparameter tuning only (`run_stage3c.py`) |
| Validation | 6 origins (2013-04 → 2013-09): feature, model and ensemble selection, interval calibration |
| Test | last 6 origins (2013-10 → 2014-03): final before/after only, run with `--split test` |
| Metrics | WAPE (primary), MAE, RMSE, bias; per month, history length, channel, demand class, volume |
| Significance | product-cluster bootstrap of the WAPE difference (95% CI) |
| Tracking | every run appends to `results/registry.jsonl` (name, representation, split, origins, params, features, metrics, seconds, predictions file) |

## Modules

| File | What |
|---|---|
| `panel.py` | demand panel, representation options, lifecycle rows |
| `features.py` | leakage-safe features in groups (own, channel, cycle, lifecycle, product, hierarchy, calendar) + the legacy production features |
| `backtest.py` | folds, backtest loop, metrics, segments, bootstrap, registry |
| `baselines.py` | Naive, Seasonal-3, MA-3/6, SES, Croston, SBA, TSB, legacy production models |
| `gbm.py` | global LightGBM forecaster (objective, recency weights, scaled target, channel split) |
| `foundation.py` | zero-shot Chronos-Bolt, Chronos-2, TimesFM 2.5 |
| `run_stage*.py` | one script per stage; each writes `results/stage*_*.csv` |

## Running

The lab needs packages that the dashboard does not: `lightgbm`, `statsmodels`, `optuna`,
and for stage 4 `chronos-forecasting` and `timesfm[torch]` (see `requirements-research.txt`).

```bash
python -m experiments.run_stage1     # representation x baselines x legacy models
python -m experiments.run_stage3     # GBM feature-group ablation
python -m experiments.run_stage3b    # training choices on the best feature set
python -m experiments.run_stage3c    # nested Optuna tuning
python -m experiments.run_stage4     # foundation models (downloads ~1 GB of weights once)
python -m experiments.run_stage5     # ensembles (needs the stage 4 packages)
python -m experiments.run_stage6_intervals        # tighter forecast intervals (adopted)
python -m experiments.run_stage7_churn            # purchase-timing churn models (not adopted)
python -m experiments.run_stage8_cold_start       # new-product recommendations (not adopted)
python -m experiments.run_stage9_shared_signals   # seasonal and hierarchical signals (one adopted)
```

Stages 6 to 9 need only `requirements.txt` and compare with the production model of their time; stage 6 uses the current
one. Results: docs/Experiment_Report.md, sections 10 to 13.
