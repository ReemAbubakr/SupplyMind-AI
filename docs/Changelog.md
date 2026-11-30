# Changelog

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
