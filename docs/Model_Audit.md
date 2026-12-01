# Technical Overview, Model Audit and Research Plan

Status: assessment before changes (2026-11-30). Every number was produced on the current database
(classic AdventureWorks, orders 2011-05-31 → 2014-06-30) from the code at commit `9423898`, or by the
read-only queries behind [Database_Analysis.md](Database_Analysis.md).

---

## Part 1 — Current architecture (verified against the code)

```
PostgreSQL ──extract_*.sql──► raw CSV ──process_data──► processed CSV ──validate (38 checks)/profile
                                                                │
                         feature_engineering/ (10 builders) ◄───┘
                                │
        build_forecasting_dataset ─► evaluate_baselines ─► models/forecasting ─► models/inventory
                                │                                  │
                                ├─► models/segmentation (+ churn)  │
                                └─► models/recommendation          │
                                                                   ▼
                     models/monitoring ─► load_ai_results (ai schema) ─► Streamlit dashboard
```

| Component | Implementation | Notes |
|---|---|---|
| Orchestration | `run_pipeline.py`: 13 stages in sequence, `--from`, `--watch` (re-extract, rerun on data change) | Good. Every run retrains everything; no artifact versioning (overwrites `artifacts/*.pkl`) |
| Config | `config/config.py`: paths, DB from `.env`, hyperparameters | Credentials not hard-coded. Good |
| Extraction | 5 SQL files: sales, products, customers, inventory, territories | Ignores purchasing, work orders, transactions, BOM, promotions, price history |
| Feature store | CSV files under `database/data/features/` | No schema or versioning; `ai.featurestore` holds 30 rows of metadata only |
| Models | scikit-learn only (HGB, RF, KMeans, LogisticRegression) + NumPy co-occurrence recommender | Artifacts are pickles plus a JSON sidecar |
| Serving | Streamlit reads CSV and JSON outputs; results copied to the `ai` schema | No API |
| Monitoring | 5 health checks + metrics history CSV | Compares forecasting against naive only |
| Tests | 35 pytest tests, all pass; CI on 3.11–3.13 | No end-to-end or leakage tests on the real dataset |
| Environment | project `.venv`: Python 3.14, Streamlit 1.67, no ML extras. Global `C:\venv`: LightGBM 4.7, XGBoost 3.3, CatBoost 1.2, PyTorch 2.13 (CPU build), statsmodels, Optuna, SHAP | 12 CPU cores, 16 GB RAM. GPU MX550 (2 GB) unused by the CPU-only torch build |

**Technical debt and weaknesses**

- **Documentation does not match results.** README and AI_Modules quote forecasting and inventory
  numbers that this database does not produce (Part 2). They also quote a churn Brier score and
  calibration bands that no code in the repository computes.
- The baselines script and the forecasting model each compute metrics with their own WAPE code
  (duplicated logic).
- Splits are fractions of months (70/15/15), so validation has 4 months (394 rows) and test 5 months.
  One test window, no repeated backtest, and no confidence intervals on any metric.
- The time-series index trick in `build_forecasting_dataset.add_forecasting_features`
  (`shift(1).rolling().reset_index(level=0)`) is correct only because the frame is sorted and
  re-indexed beforehand. It is fragile.

---

## Part 2 — Model audit

### 2.1 Demand forecasting — needs the most work

**Problem formulation.** Product × calendar month, one month ahead, global model across products.
The global formulation is right for this data (median 13 months of history per product). Three things
are wrong:

1. **Wrong demand representation.** The reseller batches dated the 1st (Database_Analysis §4) make
   calendar months swing by ±100% independent of demand. The target is partly measuring *which day
   the batch was keyed*.
2. **Incomplete month used as a target.** May 2014 is missing its end-of-May reseller batch, but the
   incomplete-month detector misses it (the misplaced May-01 batch hides the gap).
3. **Survivorship.** For products with a SellEndDate, rows stop at the last observed sale, so the
   model never sees "demand goes to zero" and the evaluation never asks it to predict a product's end.
   The `is_active` flag is today's status, not the status known at month *t* (look-ahead).
   Also, **products with < 7 months of history get no forecast at all** (rows need lag-6). In a
   launch-wave business that excludes every new product for half a year.

**Evaluation reliability.**

| Test (feature months 2013-12 → 2014-04) | WAPE |
|---|---:|
| Lag-2 baseline | **0.487** |
| RF-Scaled | 0.554 |
| Moving Average 3 | 0.590 |
| **HGB-Poisson-Scaled (selected)** | **0.616** |
| Naive | 0.936 |

- **The selected model is worse than three simple alternatives on test.** The reported "34% better
  than naive" is measured against the weakest baseline, which the reseller calendar breaks.
- Validation WAPE 0.160 vs test 0.616: model selection on 4 calm months did not transfer.
- Per target month, the model's WAPE is 0.17, **1.87**, 0.50, **1.54**, 0.45. The two failures are
  exactly the two months emptied by the day-1 batches.
- **The 80% interval covers 45.5% of test actuals.** It was calibrated on the calm validation months.
- Not measured: bias, error by horizon (only one horizon), by category, by demand class, by channel,
  and cold-start products.
- No leakage found in the lag and rolling features (all use data up to month *t*). The only leak is the
  snapshot `is_active` flag.

**Biggest opportunities.** In order: the demand representation and evaluation design (likely the
largest single gain); reseller-cycle and channel features; seasonal-naive and intermittent-demand
baselines; cold-start coverage; recalibrated intervals; *then* algorithms.

### 2.2 Inventory optimisation — logic sound, inputs weak

- Correct textbook structure (safety stock, reorder point, EOQ, statuses). The 87% agreement with
  AdventureWorks' own reorder points is a sanity check, not a measure of value.
- **Backtested service level is 82.7% against a 95.1% target** (docs claim 95.6%); monitoring
  correctly warns. The cause is upstream: σ comes from the mis-calibrated forecast interval.
- Lead time is `DaysToManufacture + 14 days` for every product, though real vendor lead times
  (median 17 days, up to 120) and work-order durations (31% late) exist.
- Normal-distribution safety stock is a poor fit for reseller-driven lumpy demand (three quarterly
  cohorts per product).
- Stock levels are a static snapshot (Database_Analysis §7), so stockout and excess figures are
  illustrative. They must be presented as estimates.

### 2.3 Customer segmentation — adequate; low priority

- k-means on log RFM + `is_store` + `online_ratio`. `is_store` and `online_ratio` separate resellers
  by construction, so one cluster is defined by a flag rather than discovered.
- Silhouette is best at k = 3 (0.421); k = 5 (0.347) is fixed for business readability. That is a
  defensible choice and is documented in the report.
- ARI 0.85 against Ward on a sample. Not measured: bootstrap stability, Davies–Bouldin.
- Business value is mainly descriptive; segment names come from transparent rules.

### 2.4 Churn — works, but the claimed gain is overstated and the label needs care

- Out-of-time design is correct: features at the cut-off, label from the next 180 days.
- **The "worse than random" recency rule is a sign error, not a weak rule.** AUC 0.29 means the
  inverted rule scores **0.71** (0.745 for individuals). The real comparison is model 0.789 vs a simple
  rule 0.71.
- **Label definition for individuals:** median time to a second order is **369 days**, so a 180-day
  "churn" horizon labels most normal repeat customers as churned (test churn rate 67%). For resellers
  (quarterly cycle) 180 days is meaningful, and AUC 0.947 reflects that.
- The test label window ends on 2014-06-30, inside the truncated last month (online June 2014 is
  accessories only), so some "churn" is missing data.
- Only AUC is reported. No PR-AUC, precision or recall at the action threshold, calibration curve or
  Brier score (the docs' Brier and calibration numbers cannot be reproduced from code).

### 2.5 Product recommendation — solid; measure it more completely

- Time-based validation and holdout, weights tuned on validation only: good protocol.
- Hybrid hit@5: product page 42.8% vs popularity 25.8% (reproduces).
- Next-purchase hit@5 (55.2% vs 51.6%) is inflated by "buy again" for resellers. The honest number
  is the new-products-only column, where the hybrid is **below** popularity (50.3% vs 51.1%).
- Not measured: precision/recall@K, NDCG@K, catalog coverage, diversity, per-channel results.
- 19,119 customers but 266 products and 1.5 orders per individual: little room for matrix
  factorisation. Worth one controlled test (implicit ALS/BPR), not a redesign.

### 2.6 Monitoring — useful skeleton

- The forecast health check compares against **naive**, which is the weakest baseline here, so it
  reports "ok" while the model loses to Lag-2 and MA-3. It should compare against the best simple
  baseline.
- No input-drift checks (feature distributions, new products, channel mix).

---

## Part 3 — Prioritised problems

| # | Problem | Module | Severity | Evidence |
|---|---|---|---|---|
| 1 | Reseller batches dated the 1st distort the monthly target; May 2014 incomplete but used | Forecasting (+ everything downstream) | **Critical** | Feb/Apr 2014 WAPE 1.87/1.54; units 4,287 vs 11,415 re-bucketed |
| 2 | Selected model loses to Lag-2, MA-3 and RF on test; selection uses 4 months | Forecasting | **Critical** | Test WAPE 0.616 vs 0.487 |
| 3 | 80% interval covers 45% → safety stock 82.7% vs 95% | Forecasting → Inventory | **High** | forecasting and inventory reports |
| 4 | Docs quote results this database does not produce | Docs | **High** | README vs `reports/` |
| 5 | New products (< 7 months) get no forecast; discontinued products leave evaluation early; `is_active` look-ahead | Forecasting | High | 15 products; launch waves of 72 and 134 |
| 6 | No channel / reseller-cycle features, no seasonal or intermittent baselines | Forecasting | High | 78% of units are quarterly reseller orders |
| 7 | Fixed 14-day lead time; real lead times unused | Inventory | Medium | productvendor, workorder |
| 8 | Churn: 180-day label for individuals; overstated comparison; metrics incomplete | Churn | Medium | median 369 days to 2nd order |
| 9 | Recommendation metrics incomplete (NDCG, coverage, diversity, per channel) | Recommendation | Low | |
| 10 | No model versioning or registry, no API, no experiment tracking | Architecture | Medium | artifacts overwritten |

---

## Part 4 — Research plan

### 4.1 Demand representation (stage 1, before any algorithm work)

- **H1:** Assigning reseller orders dated the 1st to the previous month (an order cut-off convention:
  the batch belongs to the cycle it closes) removes most of the month-to-month noise. Report both
  representations; the business meaning is unchanged at monthly planning grain.
- **H2:** Detect incomplete months per channel (May 2014 reseller batch missing).
- **H3:** Keep products from launch to SellEndDate, including the zeros after the last sale; use the
  SellEndDate only from the month it is reached. Add cold-start rows (forecast from month 1 using
  hierarchy features).
- **Evaluation design:** rolling-origin backtest over the last ~12 months (not one 5-month window),
  validation folds strictly before test folds, test untouched until selection is final. Report WAPE,
  MAE, RMSE, bias, MASE against seasonal naive, by month, category, channel, demand class, history
  length and volume tier. Bootstrap confidence intervals on the WAPE difference between models.

### 4.2 Baselines (stage 2): stronger references

Naive, seasonal naive (lag 3, the reseller cycle), MA-3/6, SES/ETS (statsmodels), Croston, SBA and TSB
for intermittent products. A model counts as an improvement only if it beats the **best** baseline.

### 4.3 Global ML models (stage 3)

LightGBM / XGBoost / CatBoost / HistGradientBoosting trained across all products with: channel-split
lags, reseller-cycle features (units 3 and 6 months ago; resellers due next month), product age and
lifecycle stage, model/subcategory/category demand, promotion-next-month flag, price level,
intermittency statistics (ADI, CV²). Tweedie or Poisson objectives. Optuna tuning inside the
validation folds only. SHAP for explanations. Compared against the existing HGB models, which stay as
baselines.

### 4.4 Deep learning and foundation models (stage 4): test, don't assume

| Family | Why it might help | Why it might not | Plan |
|---|---|---|---|
| Chronos / Chronos-Bolt (Amazon) | zero-shot on short series; strong on public benchmarks | trained on different data; no covariates (reseller cycle) in the base models | zero-shot on the same backtest; CPU inference |
| TimesFM (Google) | zero-shot, long-context | 35-month series; heavier | same backtest if installable |
| Moirai (Salesforce, uni2ts) | supports covariates | dependency weight | same backtest if installable |
| N-BEATS / N-HiTS / TFT / DeepAR | global deep models | ~5k product-months is very little training data | one global model if time allows; expected to lose to GBMs |
| LSTM / GRU / TCN | | same data limit | not planned unless the above show promise |

Before adoption, each package's licence, Python 3.14 support and CPU feasibility will be checked
(the environment has a CPU-only PyTorch build). A model enters production only if it wins on the
validation folds **and** is reproducible in the project environment.

### 4.5 Ensembles and intervals (stage 5)

Validation-weighted or stacked ensembles of the best baseline, GBM and foundation model; per-segment
model selection (for example intermittent vs smooth, reseller vs online). Conformal intervals
calibrated on rolling validation folds (Mondrian by channel or volume), targeting 80% coverage on the
backtest. Then rerun the inventory service-level backtest.

### 4.6 Other modules (stage 6)

- **Inventory:** real lead times and their variability; service level evaluated on the backtest; for
  lumpy reseller items, a quantile (empirical) buffer instead of a normal one.
- **Churn:** horizon per customer type (individuals 365 days, resellers 180), gradient boosting vs
  logistic regression, PR-AUC, Brier, calibration curve, precision at the action threshold, truncated
  last month excluded.
- **Segmentation:** add bootstrap stability and Davies–Bouldin; try GMM; segment within channel
  instead of with an `is_store` flag.
- **Recommendation:** add precision/recall/NDCG@K, coverage, diversity, per channel; one implicit-ALS
  experiment.

### 4.7 Engineering (stage 7)

Experiment tracking (a JSON/CSV registry by default; MLflow if it installs cleanly), versioned model
registry, a FastAPI service for inference only (forecast, inventory alerts, recommendations, churn,
model metrics) with request validation, and tests for leakage and for the API. Docs and README
updated with the measured numbers only.

---

## Part 5 — How the work will proceed

Each stage ends with a run of the full pipeline and the test suite, and a short report of measured
before/after numbers. The original models remain available as baselines. Nothing is written to the
AdventureWorks schemas. The `ai` schema is written only by the existing loader.

---

## Part 6 — Outcome (December 2026)

Measured results: [Experiment_Report.md](Experiment_Report.md).

| # | Problem | Status |
|---|---|---|
| 1 | Reseller batches dated the 1st; incomplete May 2014 | **Fixed**: rebucketed representation, per-channel completeness |
| 2 | Model lost to simple baselines; 4-month selection | **Fixed**: 6 validation + 6 test rolling origins; v2 test WAPE 0.178 vs 0.256 naive, 0.202 v1 (bootstrap CIs) |
| 3 | Interval coverage 45% → safety stock 82.7% | **Fixed, now conservative**: coverage 93.7%, service level 98.4%; rolling calibration is the next step |
| 4 | Docs quoted results this database does not produce | **Fixed**: README, AI_Modules, Changelog rewritten with measured numbers |
| 5 | New products unforecast; discontinued rows dropped; look-ahead flag | **Fixed**: rows from first sale to SellEndDate; no snapshot flag used as a feature |
| 6 | No channel / cycle features or strong baselines | **Fixed**: channel split, reseller-cycle features; seasonal, SES, Croston/SBA/TSB tested |
| 7 | Fixed 14-day lead time | **Fixed**: observed work-order and vendor lead times + lead-time uncertainty |
| 8 | Churn label, comparison and metrics | **Fixed** (truncation, inverted rule, PR-AUC/Brier/precision, per-type choice). Open: individuals' calibration and horizon |
| 9 | Recommendation metrics | **Fixed**: NDCG, precision/recall, coverage, diversity |
| 10 | No registry, API or experiment tracking | **Fixed**: versioned registry, FastAPI service, `experiments/results/registry.jsonl` |
