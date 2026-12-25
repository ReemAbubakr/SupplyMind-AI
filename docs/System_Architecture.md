# SupplyMind-AI System Architecture

```
                        PostgreSQL
                    (AdventureWorks)
                           │
                           ▼
              Ingestion Layer: connector + data contract
                  ingestion/  ·  scripts/run_etl.py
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
     ┌──────┴───────────────────────┐
     ▼                              ▼
 Business Dashboard           Inference API (api/, FastAPI)
 (dashboard/app.py)           forecasts · inventory · alerts ·
                              live recommendations · churn risk
                                    ▲
                    artifacts/ (current model) + artifacts/registry/<model>/v<N>/

 Research lab (experiments/): same panel, features and backtest code as the pipeline;
 every run logged to experiments/results/registry.jsonl
```

## Layers

| Layer | Code | Output |
|---|---|---|
| Configuration | `config/config.py` (+ `.env`) | DB credentials, paths, every model parameter |
| Ingestion | `ingestion/` (contract, connectors), `scripts/run_etl.py` | `database/data/raw/`: six canonical tables ([Data_Contract.md](Data_Contract.md)) |
| Processing | `scripts/process_data.py`, `validate_data.py`, `profile_data.py` | `database/data/processed/`, `reports/data_*.md` |
| Features | `scripts/feature_engineering/` | `database/data/features/` |
| Demand panel & features | `scripts/forecasting/demand_panel.py`, `demand_features.py` | shared by the pipeline and `experiments/` |
| Backtest protocol | `models/backtesting.py` | rolling origins, metrics, bootstrap CIs |
| v1 forecast dataset & baselines | `scripts/forecasting/build_forecasting_dataset.py`, `evaluate_baselines.py` | kept for the v1 comparison |
| AI models | `models/` | `database/data/outputs/<module>/`, `reports/*_results.md`, `artifacts/*.pkl` |
| Model registry | `models/utils.save_model` | `artifacts/registry/<model>/v<N>/`, `versions.json` |
| API | `api/main.py` (FastAPI) | `/api/v1/...`, inference only |
| Research | `experiments/` | `experiments/results/` (stage tables, run registry, predictions) |
| Monitoring | `models/monitoring.py` | `outputs/monitoring/` (metric history per run, health checks shown on the dashboard) |
| Persistence | `scripts/load_ai_results.py`, `database/sql/ai_schema.sql` | `ai.*` tables (design: `database/erd/ai_erd.dml`) |
| Presentation | `dashboard/` | Streamlit web app: `app.py` navigation, `views.py` and `workflows.py` pages, `profiles.py` roles, `assistant.py` and `matching.py` questions, `impact.py` decision figures, `data.py` file access and derived figures, `components.py` shared UI, `theme.py` + `style.css` look |
| Decisions | `database/decisions.py`, `database/sql/ai_decisions.sql` | `ai.decision`, append-only audit log |
| Containers | `Dockerfile`, `compose.yaml`, `docker/adventureworks/` | code-only images, AdventureWorks loader ([Docker.md](Docker.md)) |
| Roles | `config/roles.py` | shared by the dashboard and `GET /roles/{role}/summary` |
| Orchestration | `run_pipeline.py` | runs every stage in order |

## Design decisions

Explained with their costs in [System_Design_Notes.md](System_Design_Notes.md).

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
- **Training separate from inference.** Only the pipeline trains. The API loads saved outputs and
  models, reloads after each pipeline run and never retrains during a request. Monthly forecasts are
  computed in batch; recommendations are scored live from the saved model.
- **One code path for research and production.** The panel, features, backtest and production model
  are imported by both `experiments/` and `models/`, so a result in the lab is the result in production
  (checked: validation WAPE 0.2947 in the lab, 0.2946 from the production class).
- **Test set used once.** All choices (features, model, ensemble, intervals, churn estimator) are made on
  validation windows; `experiments/results/registry.jsonl` records every test-split run.
- **Roles select, they do not protect.** Neither the dashboard nor the API has a sign-in. Until one exists, the API has
  no write or training endpoint, and the decision log stores names as typed.
- **No scheduler in the project.** `--watch` and the explicit command cover local use; unattended runs belong to the
  operating system's scheduler. An HTTP trigger would need authentication first.
- **Old decisions are not current decisions.** A decision counts only on the pipeline run it was made on, found by its
  results time. After a new run it is shown as "to confirm", because the recommendation may have changed. The rules are in
  `dashboard/impact.py`.
- **No language model.** "Ask the data" compares the words of a question with known phrasings (TF-IDF, `dashboard/matching.py`)
  and answers from the files. Two limits decide when it asks to rephrase: `MIN_SCORE` and `MARGIN` in `dashboard/assistant.py`.
  A new phrasing is one more text in `TOPICS`; `tests/ask_paraphrases.csv` guards the routing. No embedding model: on 52
  questions not used for tuning, wrong answers fell from 9 with the earlier keywords to 2, and 14 got a request to rephrase.
  A provider can be added there once one is configured, with its key in `.env` and its answers checked against the data.
