# SupplyMind-AI System Architecture

```
                        PostgreSQL
                    (AdventureWorks)
                           │
                           ▼
              SQL Extraction Layer (database/sql/extract_*.sql)
                  scripts/run_etl.py  ·  scripts/etl.py
                           │
                           ▼
                Raw Data  (database/data/raw/*.csv)
                           │
                           ▼
                   Data Processing Layer
        ┌──────────────────────────────────────────┐
        │ process_data.py   clean, types, booleans │
        │ validate_data.py  PK / FK / range checks │
        │ profile_data.py   column profiles        │
        └──────────────────────────────────────────┘
                           │
                           ▼
           Processed Data (database/data/processed/*.csv)
                           │
                           ▼
                 Feature Engineering Layer
          scripts/feature_engineering/build_all_features.py
                           │
      ┌──────────────┬─────┴────────┬──────────────┐
      ▼              ▼              ▼              ▼
 Demand Forecast  Inventory      Customer      Product
 models/          Optimization   Segmentation  Recommendation
 forecasting.py   models/        models/       models/
      │           inventory.py   segmentation  recommendation.py
      │  forecasts ──▲           .py
      └──────────────┘
                           │
            ┌──────────────┴───────────────┐
            ▼                              ▼
  Outputs (database/data/outputs/)   ai schema in PostgreSQL
  + reports/*.md                     (scripts/load_ai_results.py)
            │
            ▼
   Business Dashboard (dashboard/app.py, Streamlit)
```

## Layers

| Layer | Code | Output |
|---|---|---|
| Configuration | `config/config.py` (+ `.env`) | DB credentials, paths, every model parameter |
| Extraction | `scripts/run_etl.py`, `scripts/etl.py`, `database/sql/` | `database/data/raw/` |
| Processing | `scripts/process_data.py`, `validate_data.py`, `profile_data.py` | `database/data/processed/`, `reports/data_*.md` |
| Features | `scripts/feature_engineering/` | `database/data/features/` |
| Forecast dataset & baselines | `scripts/forecasting/` | `features/demand/forecasting_dataset.csv`, `outputs/forecasting/baseline_results.csv` |
| AI models | `models/` | `database/data/outputs/<module>/`, `reports/*_results.md`, `artifacts/*.pkl` |
| Monitoring | `models/monitoring.py` | `outputs/monitoring/` (metric history per run, health checks shown on the dashboard) |
| Persistence | `scripts/load_ai_results.py`, `database/sql/ai_schema.sql` | `ai.*` tables (design: `database/erd/ai_erd.dml`) |
| Presentation | `dashboard/app.py` | Streamlit web app |
| Orchestration | `run_pipeline.py` | runs every stage in order |

## Design decisions

- **Files between stages.** Every stage reads the previous stage's CSVs, so any
  stage can be re-run or debugged on its own, and the dashboard works without a
  database connection.
- **One config file.** Paths and model parameters live in `config/config.py`;
  nothing is hard-coded in the scripts (the old hard-coded `2014-01-01` test
  date was removed).
- **Date-agnostic.** The pipeline detects complete months from the data, so it
  works on both the classic 2011–2014 AdventureWorks and newer releases with
  shifted dates.
- **Honest evaluation.** Every model is compared with a simple baseline on a
  time-based holdout it never saw during model selection.
