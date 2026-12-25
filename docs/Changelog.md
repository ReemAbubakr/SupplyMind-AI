# Changelog

## December 2026: Data contract, design notes, smoke test

### Added
- **Data contract** (`docs/Data_Contract.md`): the six input tables with types, keys, units and checks. A delivery that breaks it
  does not replace the previous one.
- **Connectors** (`ingestion/`): AdventureWorks, and CSV exports with an optional column mapping (`DATA_SOURCE=csv`).
- **Smoke test** for a running stack, and one that builds and deletes its own. **Makefile** with shortcuts for both and for
  the usual commands; a test checks that every shortcut named in the docs exists.
- **Demo walkthrough** with a script that records it, [design notes](System_Design_Notes.md), and a
  [design for sign-in](Access_Control.md).

### Changed
- The AdventureWorks SQL moved from `database/sql/extract_*.sql` to `ingestion/adventureworks/sql/`. Results are unchanged.
- The dashboard now answers on this computer only. To allow others, set `--server.address`, and read the access notes first.
- The rule for reseller orders dated the 1st applies to AdventureWorks only, unless set for another source.

## December 2026: Decision impact, clearer questions, Docker

### Added
- **Decision impact** for the planner and finance roles: approved and deferred spend, rejected orders, orders without a
  decision, and high-priority value still open. Each order counts once. Decisions from an earlier run are shown as "to
  confirm" and are not counted as current; the Decisions page can list them.
- **Data validation details** in the MLOps view: level, table, check and detail of everything that did not pass, with the
  source and time. Missing, unreadable, passed and failed results are told apart.
- **Docker Compose** for PostgreSQL, pipeline, dashboard and API, with a loader that downloads AdventureWorks from its
  publishers (`docs/Docker.md`).

### Changed
- **Ask the data** matches the wording of a question instead of single keywords. It understands paraphrases and small typos,
  can narrow an answer to a category, shows what it understood, asks to rephrase when unclear, and refuses requests to act.
  New topics: stock value, decisions, and quality of the churn and recommendation models.
- README rewritten as a case study. Results are described as comparisons on historical data.

## December 2026: Roles, decisions, what-if and tighter forecasts

### Added
- **Roles:** Inventory Planner, Procurement & Finance, Account & Growth Manager, MLOps / Data Lead. They replace the five
  earlier role views; old links (`?view=buyer`) still work. The role stays in the address after a refresh.
- **Decisions:** approve, defer or reject recommended orders and flag customers at risk, with undo and full history in
  PostgreSQL (`ai.decision`). More than ten items at once need a confirmation.
- **What-if:** order plan for another service level or a vendor delay, in the dashboard and the API.
- **Ask the data:** rule-based, read-only answers with their source, limited to the topics of the role.
- **API:** `/roles`, `/roles/{role}/summary`, `/inventory/what-if`. Existing endpoints are unchanged.
- **Metrics summary** (`reports/metrics_summary.md`) and `outputs/monitoring/validation.json` on every pipeline run.

### Changed (Experiment_Report.md, sections 10 to 13)
- **Forecast ranges** are recalibrated on the latest months and scaled by volume: 85% coverage instead of 94% (target 80%),
  55% narrower.
- **Safety stock** uses the buffer that covered 95% of past errors: backtested service level 95.7% (was 98.4%, target 95.1%)
  with 41% less buffer. Recommended orders fall from $0.70M to $0.58M.
- **Online demand** is adjusted for the days in the month: test WAPE 17.8% → 17.5%.

### Tested and not adopted
- Purchase-timing churn models, metadata recommendations for new products, and five of the six shared demand signals.

## December 2026: Dashboard redesign and reliability

### Dashboard
- New layout and visual system; pages start with the decision and show the evidence below. Each page has
  its own address, filters and tables use plain labels, and long tables can be downloaded as CSV.
- **Role views** (Operations lead, Buyer, Warehouse, Finance, Sales): own home page, next actions and menu
  order. A display preference, not access control.
- New **Product lookup** page: stock, storage place, lead time, margin and demand of one product.
- New **Model health** page (checks, forecast error per run, model versions).
- Missing or unreadable results show what to do instead of a traceback.

### Fixed
- Charts were cut off at the right and bottom edge, hiding the latest month and some axis labels.
- The overview counted 57 critical alerts: it left out critical *Reorder* alerts. It now shows all 61.
- The action list sorted priority alphabetically (High, Low, Medium).
- May 2014 revenue was drawn as a complete month although the forecast treats it as incomplete.
- Improvements in forecast error were shown on a red background.
- The number called "confidence" measures how steady past sales are; it is now labelled demand stability.
- Pipeline: when only the final database write failed, finished results were never announced to the
  dashboard and API. They are now, and `--watch` still retries the write.
- Pipeline: missing inputs and an unavailable database give a short explanation; connections time out
  after 10 seconds (`DB_CONNECT_TIMEOUT`).
- Model registry: a version folder left by an interrupted run made every later save fail.
- API: an unreadable result or model file returns 503 instead of 500.
- `scripts.test_connection` returns exit code 1 on failure.
- `ai.aimodel` stores the registry version of each model (`v5`) and the recommender's real training date.

## December 2026: Audit, demand forecasting v2, API

Approach: audit the database and every model before changing anything; fix the data representation
first; compare every candidate on identical rolling-origin folds; choose on validation, score test once.
Details: [Database_Analysis.md](Database_Analysis.md), [Model_Audit.md](Model_Audit.md),
[Experiment_Report.md](Experiment_Report.md).

- **Correction.** The results in the entries below were measured on a date-shifted AdventureWorks release
  and **do not reproduce on the classic database**. On it, forecasting v1 scored test WAPE 61.6% (not
  17.1%) with 45.5% interval coverage, losing to three simple baselines; the safety-stock backtest was
  82.7% (not 95.6%); the churn AUC of 0.79 counted customers in two truncated months as churned.
- **Demand representation.** Reseller batches dated the 1st of the next month are assigned to the month they
  close; completeness is checked per channel (May 2014 is incomplete); products keep their rows until
  their SellEndDate; new products are forecast from their first month.
- **Forecasting v2.** LightGBM for reseller units (with reseller-cycle features) + last month for online
  units. Test WAPE **17.8%** vs 25.6% naive and 20.2% for v1, with bootstrap confidence intervals.
  Chronos-Bolt, Chronos-2 and TimesFM 2.5 benchmarked zero-shot and not adopted (no better than naive).
- **Inventory.** Observed lead times (work orders, vendors) and lead-time uncertainty in safety stock;
  backtested service level 82.7% → 98.4%.
- **Churn.** Truncated months excluded; estimator chosen per customer type on an earlier window; PR-AUC,
  Brier, precision/recall at the at-risk threshold, calibration table. AUC 0.764 (stores 0.912).
- **Segmentation.** Bootstrap stability (ARI 1.00) and Davies–Bouldin added.
- **Recommendation.** NDCG, precision/recall, catalogue coverage and diversity added; model saved for the API.
- **Engineering.** Versioned model registry, FastAPI inference service, experiment lab with a run registry,
  monitoring against the best baseline, 58 tests.

## November 2026: Error analysis, calibration and monitoring

Approach: find where the models fail, check whether their probabilities and ranges can be trusted,
test the decisions built on them, and watch them over time. Every change was decided on earlier
windows and checked once on held-out data.

### Improved
- **Prediction intervals** are calibrated per recent-volume group (Mondrian conformal). The inventory
  backtest keeps 95.6% service level with 15% fewer buffer units and a more even split between small
  and large products; today's safety stock value is 7.7% lower.
- **Inventory** now backtests its own safety-stock rule on held-out months (95.6% vs 95.1% target).
- **Monitoring** stage (`models/monitoring.py`): metric history per run and five health checks,
  including an early warning when the forecast starts losing to naive. Shown on the dashboard.

### Investigated, not changed
- Forecast blend with naive, bias correction and a faster-moving level: each helped one evaluation
  window and hurt the other. The monitoring check covers the underlying risk (demand shocks).
- Safety buffer from the empirical 95th percentile of errors: no better than the current rule.
- Churn probabilities: calibrated on average (68% predicted vs 67% observed); the middle band is
  imprecise but the data is too short for a separate recalibration window.

## November 2026 — Model improvements and live data

All changes measured on the real AdventureWorks data with the same time-based protocol: decided on
earlier windows, then checked once on the held-out period.

### Improved
- **Forecasting:** recency-weighted training (half-life 12 months). Test WAPE 17.7% → **17.1%**
  (16.7% better than naive, was 13.9%). Fits run single-threaded: weighted boosting was 3x slower
  with 4 threads on these small training sets.
- **Churn risk:** the recency rule scored AUC 0.29 (worse than random) for predicting who stops
  buying; replaced by a logistic regression per customer type trained on real outcomes:
  out-of-time AUC **0.79** (stores 0.95). The rule remains as a fallback.
- **Recommendations:** recent and customer-type popularity in the hybrid, and "buy again" for
  resellers. Product page hit@5 42.1% → **42.8%**; customer next purchase 51.7% → **55.2%**. A
  new-products-only hit rate is now reported too (50.3%, was 51.3%), so re-orders can't hide a drop.

### Tried and not adopted
- Product-model, subcategory, company-wide and reseller/online demand features for forecasting:
  better on one evaluation window, worse on the other.

### Live data
- `python run_pipeline.py --watch 15`: re-extracts every 15 minutes and retrains only when the data
  changed; on failure the previous results stay in place and it retries.
- The dashboard re-reads files when they change and reloads itself within 30 s of a finished run.
- A month still in progress (last order before month end) is never treated as complete.
- `database/sql/extract_sales.sql` computes `linetotal`, which some PostgreSQL ports don't have.

## November 2026 — Project completed

### Where the project stood (last commit, August 2026)
- ✅ PostgreSQL connection, 5 SQL extracts, ETL class, `run_etl.py`
- ✅ Business ERD, AI ERD (PNG only), Data Dictionary
- 🟡 Cleaning / validation / profiling printed statistics but did not enforce anything
- 🟡 Feature engineering: `feature_utils.py` and calendar features only; 9 scripts were empty
- 🟡 Forecasting Day 1 (dataset) and Day 2 (baselines) written, but depended on
  `build_demand_dataset.py`, which was empty in the repository
- ❌ `models/*.py`, four of the six docs, the AI ERD `.dml` and `LICENSE` were empty

### Bugs fixed
- `_init_.py` → `__init__.py` (packages were not real packages)
- `requirements.txt` was UTF-16 encoded; `pip install -r` fails on Linux/CI
- Naive baseline used month *t−1* instead of month *t* (it was really a lag-2 forecast), and MA-3/MA-6
  ignored the current month, making every baseline look worse than it is
- Hard-coded `TEST_START = 2014-01-01` replaced by the stored `split` column
- Partial first month and incomplete last months were treated as real demand collapses
- `pd.read_sql` warning with psycopg2 connections

### Added
- Extended SQL extracts (safety stock, reorder point, lead time, categories, discounts, channel)
- Table-specific cleaning, enforced validation (exit code 1 on errors), markdown reports
- All 9 missing feature-engineering scripts + `build_all_features.py`
- `models/forecasting.py`, `inventory.py`, `segmentation.py`, `recommendation.py`, `utils.py`
- `database/sql/ai_schema.sql` + `scripts/load_ai_results.py` (implements the AI ERD)
- `run_pipeline.py`, Streamlit dashboard, 21 tests, GitHub Actions CI
- Docs: architecture, data flow, feature engineering, AI modules, this changelog

### Removed
- `project_tree.txt` (1.5 MB listing of the virtual environment)
- `scripts/extract_*.py` (duplicated `run_etl.py`; use `python -m scripts.run_etl --only sales`)
- `scripts/feature_engineering/test_feature_utils.py` (replaced by `tests/`)

### Behaviour changes to know about
- Run scripts as modules from the project root: `python -m scripts.process_data`
- `.env` can live in the project root or in `config/`
