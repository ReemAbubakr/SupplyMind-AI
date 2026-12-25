# 🚀 SupplyMind-AI

An AI-powered supply chain analytics platform built on the AdventureWorks database.

SupplyMind-AI integrates data engineering, machine learning, and business intelligence to help
organizations make smarter decisions about inventory, demand forecasting, customer segmentation, and
product recommendations — end to end, from PostgreSQL to an interactive dashboard, with one command.

![Dashboard overview](docs/images/overview.png)

---

# 📊 Results

Measured on the classic AdventureWorks database (orders 2011-05 → 2014-06). Every model is compared on
held-out time periods with simple baselines and with the previous version; all choices are made on a
validation period and the test period is scored once.

| Module | Approach | Result (held-out data) |
|---|---|---|
| **Demand Forecasting** | Global LightGBM for reseller demand + last month (per day) for online demand; reseller batches assigned to the month they close; rolling-origin backtest | Test WAPE **17.5%** vs 25.6% naive → **31.6% lower error**; v1 model 20.2%. The 80% range covers 85% of actual demand and is 55% narrower than before |
| **Inventory Optimization** | Safety stock with demand *and* lead-time uncertainty; lead times observed from work orders and vendors | Backtested service level **95.7%** (target 95%) with 41% less buffer stock than the previous version |
| **Customer Segmentation** | K-Means on behavioural features, checked against Ward clustering and bootstrap refits | 5 named segments; ARI 0.85 vs Ward, **stability ARI 1.00** |
| **Churn Prediction** | Per customer type, chosen out of time: gradient boosting (stores), calibrated recency rule (individuals) | AUC **0.764** (stores 0.912); 81% of customers flagged at risk really churn |
| **Product Recommendation** | Item-item CF blended with recent, customer-type popularity; "buy again" for resellers | "Also bought" hit@5 **42.8%** vs 25.8% popularity; catalogue coverage 67% vs 5% |

Zero-shot time-series foundation models (Chronos-Bolt, Chronos-2, TimesFM 2.5) were benchmarked and did
not beat the naive forecast on this data, so they are not in production. The numbers of your latest run are in
[`reports/metrics_summary.md`](reports/metrics_summary.md), written by every pipeline run. Details:
[`docs/Experiment_Report.md`](docs/Experiment_Report.md) · [`docs/AI_Modules.md`](docs/AI_Modules.md) ·
[`docs/Database_Analysis.md`](docs/Database_Analysis.md) · [`docs/Model_Audit.md`](docs/Model_Audit.md)

---

# 🎯 Objectives

- Predict future product demand
- Optimize inventory levels
- Identify customer segments
- Recommend related products
- Build a reusable ETL pipeline
- Develop an AI-ready data warehouse

---

# ⚡ Quick Start

### 1. Install

```bash
git clone https://github.com/<your-github-username>/SupplyMind-AI.git
cd SupplyMind-AI
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

### 2. Database

Load AdventureWorks into PostgreSQL (for example with
[AdventureWorks-for-Postgres](https://github.com/lorint/AdventureWorks-for-Postgres)), then copy
`.env.example` to `.env` and fill in your connection details:

```bash
python -m scripts.test_connection
```

### 3. Run the whole pipeline

```bash
python run_pipeline.py                  # ETL → cleaning → validation → features → 4 models → health checks → metrics summary → ai schema
python run_pipeline.py --skip-etl       # reuse existing raw CSVs, still write results to the database
python run_pipeline.py --skip-etl --skip-db-load   # no database needed (raw CSVs must exist)
python run_pipeline.py --skip-db-load   # don't write results back to PostgreSQL
python run_pipeline.py --from forecasting
python run_pipeline.py --list
python run_pipeline.py --watch 15       # keep results current: check the database every 15 min,
                                        # retrain only when the data changed
```

About a minute end to end.

**When the database changes** (new orders, price or stock updates, new products or customers),
every model is retrained from scratch on the next run, so new IDs and categories need no code
change. With `--watch`, a run starts by itself when the extracted data changes; if it fails
(database down, validation errors) it retries on the next check, and the dashboard keeps showing the
last published results. If only the final write to PostgreSQL fails, the new results are still
published to the dashboard and API, and the write is retried. An open
dashboard reloads within 30 seconds of a finished run. A month that is still in progress is
never treated as complete. Renamed or removed columns make the extract fail loudly instead of
producing wrong numbers; adjust the matching `database/sql/extract_*.sql`.

### 4. Open the dashboard

```bash
streamlit run dashboard/app.py
```

It reads the pipeline's files, so no database is needed. Before the first pipeline run, each page says
which file is missing and how to create it.

### 5. Serve the models (API)

```bash
uvicorn api.main:app --reload          # interactive docs: http://127.0.0.1:8000/docs
```

| Endpoint | What |
|---|---|
| `GET /api/v1/forecast/{product_id}` | next-month forecast, 80% interval, reseller/online split |
| `POST /api/v1/forecast/batch` | forecasts for a list of products (unknown IDs reported) |
| `GET /api/v1/inventory/recommendations/{product_id}` | status, reorder point, order quantity, reason |
| `GET /api/v1/inventory/alerts?severity=Critical` | stock-out / reorder / excess alerts |
| `POST /api/v1/inventory/what-if` | order plan for another service level or a vendor delay (nothing is saved) |
| `POST /api/v1/recommendations` | live recommendations for a basket and/or a customer |
| `GET /api/v1/customers/{customer_id}/churn-risk` | churn probability, segment, at-risk flag |
| `GET /api/v1/roles`, `/api/v1/roles/{role}/summary` | key figures and top items for `planner`, `finance`, `growth` or `mlops` |
| `GET /api/v1/models`, `/api/v1/models/metrics` | model versions and evaluation metrics |

The API only serves results: training happens in the pipeline, and the API reloads after each run. It has no
authentication, so keep it on a trusted network. For the same reason it cannot start a training run or record
decisions. A role in the address selects content; it does not control access.

### 6. Run the tests

```bash
pytest
```

Four tests of the decision log need a scratch PostgreSQL database and are skipped without one. They create and
drop `ai.decision`, so use an empty database, never the one with your decisions: set `TEST_DB_NAME`, `TEST_DB_USER`,
`TEST_DB_PASSWORD` (and `TEST_DB_HOST`, `TEST_DB_PORT` if needed) before running `pytest`.

### Running it on a schedule

`python run_pipeline.py --watch 15` keeps results current while it runs. For unattended runs use the scheduler of your
system, for example a daily Windows Task Scheduler task or cron job that runs `python run_pipeline.py` in the project
folder. There is no HTTP endpoint to start a run, because the API has no sign-in.

### 7. Reproduce the research (optional)

```bash
pip install -r requirements-research.txt
python -m experiments.run_stage1      # ... run_stage3 to run_stage9_shared_signals (see experiments/README.md)
```

---

# ✨ Features

- PostgreSQL extraction (sales, products, customers, inventory, territories, **observed lead times**)
- Data cleaning, **38 automated validation checks**, profiling
- Feature engineering with automatic detection of incomplete months (per sales channel)
- Leakage-safe demand features shared by the pipeline and the research lab
- Demand forecasting with rolling-origin backtesting, bootstrap confidence intervals and conformal intervals
- Inventory optimization (safety stock with lead-time uncertainty, reorder point, EOQ, alerts)
- Customer segmentation with stability checks; churn model chosen per customer type out of time
- Product recommendation ("customers also bought", per customer, "buy again") with ranking and coverage metrics
- **Versioned model registry** (`artifacts/registry/`)
- **FastAPI inference service** with request validation and model versions in every response
- Experiment lab with a run registry (`experiments/`): baselines, LightGBM, Optuna, Chronos, TimesFM
- Results written back to PostgreSQL in an `ai` schema; Streamlit dashboard that refreshes after each run
- `--watch` mode, model monitoring with 5 health checks and metric history
- Role-aware dashboard and API, what-if planning, a decision log with undo and history, questions answered from the data
- Metrics summary generated from the latest run (`reports/metrics_summary.md`)
- Automated tests (data, leakage, models, registry, API, pipeline runner, decisions, every dashboard page and role) + GitHub Actions CI

---

# 🛠️ Tech Stack

| Category | Technologies |
|-----------|--------------|
| Language | Python 3.11+ |
| Database | PostgreSQL |
| Data Processing | Pandas, NumPy, SciPy |
| Machine Learning | scikit-learn, LightGBM |
| Research | Optuna, statsmodels, Chronos, TimesFM (`requirements-research.txt`) |
| API | FastAPI, Uvicorn, Pydantic |
| Dashboard & Visualization | Streamlit, Plotly |
| Testing & CI | Pytest, GitHub Actions |

---

# 📂 Project Structure

```text
SupplyMind-AI
├── run_pipeline.py              one command for the whole pipeline
├── config/config.py             DB settings (.env), paths, all model parameters
├── database/
│   ├── decisions.py             decision log (ai.decision)
│   ├── sql/                     extract_*.sql (incl. lead times), ai_schema.sql, ai_decisions.sql
│   ├── erd/                     business & AI ER diagrams
│   └── data/                    raw / processed / features / outputs (generated, git-ignored)
├── scripts/
│   ├── run_etl.py, etl.py       extraction
│   ├── process_data.py, validate_data.py, profile_data.py
│   ├── feature_engineering/     feature builders
│   ├── forecasting/             demand panel + features (v2), v1 dataset and baselines
│   └── load_ai_results.py       writes results to the ai schema
├── models/
│   ├── forecasting.py           demand forecasting v2 (pipeline stage)
│   ├── demand_models.py         production forecaster + simple baselines
│   ├── backtesting.py           rolling-origin protocol, metrics, bootstrap
│   ├── forecasting_legacy.py    v1 forecaster (kept as a baseline)
│   ├── inventory.py, segmentation.py, recommendation.py, monitoring.py
│   └── utils.py                 reports, outputs, versioned model registry
├── api/                         FastAPI inference service
├── experiments/                 research lab: stages 1-9, run registry, results
├── dashboard/                   Streamlit app: app.py (shell), views.py and workflows.py (pages),
│                                profiles.py (roles), assistant.py, data.py, components.py, theme.py
├── reports/                     generated markdown reports
├── tests/                       pytest suite
└── docs/                        database analysis, audit, experiments, modules, architecture
```

---

# 🗄️ Database

Dataset: AdventureWorks

Main Tables:

- Production.Product (+ ProductSubcategory, ProductCategory)
- Production.ProductInventory (+ Location)
- Sales.Customer
- Sales.SalesOrderHeader
- Sales.SalesOrderDetail
- Sales.SalesTerritory

Database documentation:

- [Business ER Diagram](database/erd/business_erd.png)
- [AI Results ER Diagram](SupplyMind%20AI%20Schema.png) — implemented in `database/sql/ai_schema.sql`
- [Data Dictionary](docs/Data_Dictionary.md)

---

# 🔄 Pipeline

```
AdventureWorks (PostgreSQL)
      │  SQL extraction
      ▼
 Raw CSV ──► cleaning ──► validation ──► profiling
      │
      ▼
 Feature Engineering
      │
      ├──► Demand Forecasting ──► Inventory Optimization
      ├──► Customer Segmentation
      └──► Product Recommendation
      │
      ▼
 outputs/ + reports/ + ai schema ──► Streamlit dashboard
```

More detail: [System Architecture](docs/System_Architecture.md) · [Data Flow](docs/Data_Flow.md) ·
[Feature Engineering](docs/Feature_Engineering.md)

---

# 🖥️ Dashboard

| Demand forecast | Inventory |
|---|---|
| ![Forecast](docs/images/demand_forecast.png) | ![Inventory](docs/images/inventory.png) |

| Page | Answers |
|---|---|
| Overview | The home page of your role: key figures and next actions |
| Decisions | Approve, defer or reject recommended orders; flag customers at risk; undo; full history |
| What-if | Order plan for another service level or a vendor delay |
| Ask the data | Short answers to a fixed set of questions, with the source file |
| Demand forecast | Next month per product with its range, biggest changes, accuracy against simple methods |
| Inventory | What to order or hold back and why; filter by status, priority and category; CSV download |
| Customers | Segments, suggested actions, at-risk customers and how far to trust the risk score |
| Product lookup | One product from every angle: stock, storage place, lead time, margin, demand |
| Recommendations | "Also bought" per product, suggestions per customer, measured hit rates |
| Model health | Data validation, model checks, forecast error per run, model versions in use |

**Roles.** "View as" in the sidebar tailors the home page, the menu and the product facts:

| Role | Sees first |
|---|---|
| Inventory Planner (`planner`) | reorders, safety stock, stock status, lead-time risk |
| Procurement & Finance (`finance`) | order spend, vendor lead times, slow-moving and excess stock |
| Account & Growth Manager (`growth`) | stores at risk, segments, what to offer |
| MLOps / Data Lead (`mlops`) | data validation, forecast evaluation, model checks and versions |

The role is kept in the address (`?view=finance`), so it survives a refresh and can be bookmarked. It is a display
preference, not access control: the dashboard has no sign-in, and every page stays reachable under "More pages".

**Decisions** are stored in PostgreSQL (`ai.decision`, created on the first decision), so this page needs the
database; all other pages do not. A decision is a record only: nothing is ordered and nobody is contacted. The log
is append-only with time, name, note and the recommendation as shown. An undo adds an entry, and pipeline runs never
delete decisions. Names are typed by the user, not verified.

**Ask the data** uses fixed rules over the pipeline's files. It is not a language model, works offline and is
read-only. `dashboard/assistant.py` defines the interface another provider could implement.

Stock quantities are a fixed snapshot in AdventureWorks (sales do not reduce them), so inventory values
are illustrative.

---

# 📈 Future Improvements

- Docker deployment
- Alerts (email / Teams) when a health check fails
- Component planning from the bill of materials
- Rolling interval calibration; better handling of near-dead products (see the experiment report)
- Cloud deployment (AWS/Azure)

See the [Roadmap](docs/Roadmap.md) and [Changelog](docs/Changelog.md).

---

# 👩‍💻 Author

Reem AbuBakr

Computer and Information Science

Misr International University

---

# 📄 License

MIT License
