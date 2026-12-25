# SupplyMind-AI

**Which products to reorder, how much, and how far to trust the answer.** SupplyMind-AI turns sales history into a demand
forecast, turns the forecast's *measured* error into safety stock, and lets people approve, defer or reject each order with
a full record.

| Forecast error | Service level | "Also bought" in the top 5 |
|:-:|:-:|:-:|
| **17.5%** | **95.7%** | **42.8%** |
| repeating last month: 25.6% | in a backtest, target 95.1% | showing bestsellers: 25.8% |

*A portfolio project on Microsoft's fictitious AdventureWorks data. No real business uses it, it has no sign-in, and its stock
levels are one illustrative snapshot. [Limitations](#limitations)*

![Dashboard overview](docs/images/overview.png)

*An earlier version of the overview ([how to update the pictures](docs/images/README.md)).*

**Start here:** [3-minute walkthrough](docs/demo/README.md) · [design decisions explained](docs/System_Design_Notes.md) ·
[run it with Docker](#setup) · [use other data](docs/Data_Contract.md) · [what did not work](docs/Experiment_Report.md)

## Measured results

From the pipeline run of 25 December 2026, on data the models had not seen. Each run writes its own figures to
[`reports/metrics_summary.md`](reports/metrics_summary.md).

| Area | Measure | Result | Compared with |
|---|---|---:|---|
| Demand forecast | Error on six held-out months (WAPE) | **17.5%** | 25.6% repeating last month |
| Forecast range | Actual demand inside the 80% range | **85.4%** | target 80% |
| Inventory | Service level in the backtest | **95.7%** | target 95.1% |
| Churn | Ranking quality (AUC), later period | **0.764** | 0.709 recency rule |
| Recommendations | Bought item in the top 5, product page | **42.8%** | 25.8% bestsellers |
| Recommendations | Products new to the customer, top 5 | 50.3% | **51.1%** bestsellers |
| Data validation | Checks passed | 37 of 38 | 0 errors, 1 warning |

The last run recommends orders of $575,073 with 61 high-priority actions. The previous model version recommended
$702,323 on the same data. The difference comes mainly from a smaller safety buffer that still met the service target in the
backtest. **It compares two model runs on historical data. It is not a saving that anyone has achieved.**

What did not work is documented too: three pretrained forecasting models (Chronos-Bolt, Chronos-2, TimesFM 2.5) did not
beat the simplest baseline here, and for new products the recommender is no better than showing bestsellers. See the
[experiment report](docs/Experiment_Report.md).

## Who uses it, and for what

"View as" in the sidebar changes the home page, the menu and the product facts.

| Role | Question | Workflow |
|---|---|---|
| Inventory Planner | What do I reorder first? | Ranked orders → try a vendor delay in *What-if* → approve, defer or reject → see the exposure that is left |
| Procurement & Finance | What will it cost, and what is tied up? | Order spend, lead times, excess stock → decide → approved and deferred spend |
| Account & Growth Manager | Which customers need attention? | Customers at risk by past revenue → segment and offers → flag for follow-up |
| MLOps / Data Lead | Can I trust today's numbers? | Data checks with the exact warning → model checks → error per run → model versions |

**Decisions** are records in PostgreSQL. Nothing is ordered and nobody is contacted. The log only grows: an undo adds an
entry. Every recommended order is counted once, by its latest decision, and a decision made on an earlier run is shown
apart as "to confirm" instead of counted as current. Without the database the figures are marked as not available.

**Ask the data** matches a question to one of 15 topics and answers from the result files, with the source and the
question it was understood as. It is not a language model and works offline. If no topic fits, or two fit equally well, it
asks to rephrase. The 248 test questions reach the right topic or the right refusal in 95% of cases and a wrong one in 1%.
The matching was tuned on these questions; on 52 questions it had never seen, a first version got 69% right, asked to
rephrase 27% and got 4% wrong.

| Demand forecast | Inventory |
|---|---|
| ![Forecast](docs/images/demand_forecast.png) | ![Inventory](docs/images/inventory.png) |

## Architecture

```mermaid
flowchart LR
    subgraph SRC[Data source]
        AW[(PostgreSQL<br/>AdventureWorks)]
        CSV[CSV exports]
    end
    subgraph BATCH[Offline batch: run_pipeline.py]
        E[Connector] --> K{Contract and<br/>38 checks}
        K --> F[Features] --> T[Train models]
        T --> V[Evaluate against<br/>simple rules]
        T --> I[Safety stock<br/>and orders]
    end
    subgraph FILES[Generated files]
        O[Results<br/>and metrics]
        M[Model versions]
    end
    subgraph SERVE[Serving, no training]
        API[FastAPI<br/>read-only]
        UI[Streamlit<br/>four role views]
    end
    subgraph AI[PostgreSQL, schema ai]
        R[(Copy of<br/>the results)]
        L[(Decision log)]
    end
    AW --> E
    CSV --> E
    V & I --> O
    T --> M
    O & M --> API
    O --> UI
    O --> R
    UI <-->|record, undo, read| L
```

Choices worth a question in a review:

- **Only the pipeline trains.** The dashboard and API read its files, so they keep working while a run is in progress or
  the database is down. The API has no sign-in and therefore no way to start a run or write.
- **Every model has to beat a simple rule** on later data, by criteria fixed before the test. Several ideas failed and were
  not adopted.
- **Safety stock comes from past errors**, not from a textbook normal distribution, which missed the target in the backtest.

- **The data source is replaceable.** Everything specific to AdventureWorks is in one connector. The pipeline reads six
  [documented tables](docs/Data_Contract.md), and CSV exports of another system can deliver them.

More: [design notes](docs/System_Design_Notes.md) · [architecture](docs/System_Architecture.md) · [data flow](docs/Data_Flow.md) · [models](docs/AI_Modules.md) ·
[audit of the first version](docs/Model_Audit.md) · [data dictionary](docs/Data_Dictionary.md) ·
[database diagram](database/erd/business_erd.png) · [results schema](database/erd/ai_erd.png)

## Setup

### With Docker

Needs Docker and internet access. Details, license and what was tested: [docs/Docker.md](docs/Docker.md).

```bash
cp .env.example .env                       # then set DB_PASSWORD
docker compose run --rm load-data          # once: downloads AdventureWorks from its publishers and loads it
docker compose run --rm pipeline           # trains the models, about a minute
docker compose up -d --wait                # dashboard http://localhost:8501, API http://localhost:8000/docs
```

### Without Docker

Needs Python 3.11 or newer and PostgreSQL with AdventureWorks, for example from
[AdventureWorks-for-Postgres](https://github.com/lorint/AdventureWorks-for-Postgres).

```bash
git clone https://github.com/ReemAbubakr/SupplyMind-AI.git
cd SupplyMind-AI
python -m venv .venv
.venv\Scripts\activate                     # Windows; macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                     # then fill in the connection; macOS/Linux: cp
python -m scripts.test_connection
python run_pipeline.py                     # about a minute
streamlit run dashboard/app.py
uvicorn api.main:app                       # optional: http://127.0.0.1:8000/docs
```

### Shortcuts

The `Makefile` has short names for the commands above. `make` alone lists them.

| Local Python | Docker |
|---|---|
| `make pipeline` | `make build` |
| `make dashboard` | `make load-data` (once, downloads the data) |
| `make api` | `make docker-pipeline` |
| `make test` | `make up`, `make down` (keeps all data) |
| `make smoke-test` | `make docker-smoke-test` |

`make up` starts the containers only: it loads no data and runs no pipeline. Windows needs GNU Make first
(`winget install ezwinports.make`, then open a new terminal), or use the commands directly.

| Check | What it does |
|---|---|
| `python -m scripts.smoke_test` | Asks a running dashboard and API whether they answer correctly. Reads only |
| `python -m scripts.smoke_test --disposable` | Builds a separate Docker stack with its own database, loads the data, runs the pipeline, records and undoes a decision, and deletes it all |

### Pipeline options

```bash
python run_pipeline.py --skip-etl --skip-db-load   # no database needed (raw CSVs must exist)
python run_pipeline.py --from forecasting          # start at a stage; --list shows them
python run_pipeline.py --watch 15                  # check every 15 minutes, retrain only when the data changed
```

A failed run leaves the last published results in place. For unattended runs, let Windows Task Scheduler or cron call
`python run_pipeline.py`; there is no HTTP endpoint for it on purpose.

### Tests

```bash
pytest
```

Four tests of the decision log need a scratch PostgreSQL database and are skipped without one. They create and drop
`ai.decision`, so never point them at the database with your decisions: set `TEST_DB_NAME`, `TEST_DB_USER`,
`TEST_DB_PASSWORD` (and `TEST_DB_HOST`, `TEST_DB_PORT` if needed).

## API

| Endpoint | What |
|---|---|
| `GET /api/v1/forecast/{product_id}`, `POST /api/v1/forecast/batch` | next-month forecast with its range |
| `GET /api/v1/inventory/recommendations/{product_id}` | status, reorder point, order quantity, reason |
| `GET /api/v1/inventory/alerts?severity=Critical` | stock-out, reorder and excess alerts |
| `POST /api/v1/inventory/what-if` | order plan for another service level or a vendor delay (nothing is saved) |
| `POST /api/v1/recommendations` | recommendations for a basket and/or a customer |
| `GET /api/v1/customers/{customer_id}/churn-risk` | risk score, segment, at-risk flag |
| `GET /api/v1/roles`, `/api/v1/roles/{role}/summary` | key figures for `planner`, `finance`, `growth` or `mlops` |
| `GET /api/v1/health`, `/api/v1/models`, `/api/v1/models/metrics` | status, model versions, evaluation |

## Limitations

- **Sample data.** AdventureWorks is fictitious and ends in June 2014 (or 2025 in Microsoft's newer release, which moves
  the same orders forward by 11 years). Results on a real business will differ.
- **Stock is one fixed snapshot.** Sales do not reduce it, so order values, excess stock and decision figures are
  illustrative. The service level is tested against past demand, not against a real stock history.
- **Churn scores rank, they are not probabilities.** 5,564 customers were scored around 74%, and 44% of them left. Use the
  score to decide whom to call first, not to estimate revenue at risk.
- **One month ahead only**, per product, for products that are currently sold. Manufacturing components are not planned.
- **No sign-in.** Roles change the display, not the access, and names in the decision log are typed, not verified. It answers on
  your own computer only; keep it that way. [What sign-in would need](docs/Access_Control.md).
- **Other data is possible, not proven.** The CSV route was tested with exported AdventureWorks data, not with a real company's.
  There is no ready connector for an ERP system.
- **Speed was not measured**, neither response times nor many users at once.
- **Validation has one known warning:** some products never sold. It is shown with its details in the MLOps view.

## Project structure

```text
run_pipeline.py        runs every stage in order
config/                settings, model parameters, roles
ingestion/             data contract, AdventureWorks connector, CSV connector
database/              result schema, decision log
scripts/               cleaning, validation, features, metrics summary, smoke test
models/                forecasting, inventory, segmentation and churn, recommendation, monitoring
api/                   FastAPI service
dashboard/             pages, roles, decision impact, question matching
experiments/           research behind each model choice, with a run registry
docker/, compose.yaml  containers and the AdventureWorks loader
Makefile               shortcuts
reports/, docs/        generated reports, documentation
tests/                 data, leakage, models, API, decisions, every page and role
```

[Changelog](docs/Changelog.md) · [Roadmap](docs/Roadmap.md)

## Author and license

Reem AbuBakr, Computer and Information Science, Misr International University

Code: [MIT License](LICENSE). AdventureWorks is Microsoft sample data and is not part of this repository;
see [docs/Docker.md](docs/Docker.md#adventureworks-and-its-license).
