# 🚀 SupplyMind-AI

An AI-powered supply chain analytics platform built on the AdventureWorks database.

SupplyMind-AI integrates data engineering, machine learning, and business intelligence to help
organizations make smarter decisions about inventory, demand forecasting, customer segmentation, and
product recommendations — end to end, from PostgreSQL to an interactive dashboard, with one command.

![Dashboard overview](docs/images/overview.png)

---

# 📊 Results

| Module | Approach | Result (held-out data) |
|---|---|---|
| **Demand Forecasting** | Gradient-boosting ensemble (Poisson + scale-free target), walk-forward retraining, conformal 80% intervals | WAPE **17.7%** vs 20.6% naive → **13.9% lower error**; interval coverage 84% |
| **Inventory Optimization** | Safety stock (95% service level), reorder point, EOQ driven by the forecast | 50 stock-out risks flagged, **$11.9M** excess stock found, **92%** agreement with AdventureWorks' own reorder decisions |
| **Customer Segmentation** | K-Means on log-RFM features, checked against hierarchical clustering | 5 named, actionable segments; ARI **0.85** vs Ward clustering |
| **Product Recommendation** | Item-item collaborative filtering blended with popularity, weights tuned on a validation window | "Also bought" hit@5 **42.1%** vs 25.8% popularity (+63%) |

Every model is compared with a simple baseline on a time-based holdout it never saw during model
selection. Full details: [`docs/AI_Modules.md`](docs/AI_Modules.md) and [`reports/`](reports/).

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
python run_pipeline.py                  # ETL → cleaning → validation → features → 4 models → ai schema
python run_pipeline.py --skip-etl       # reuse existing raw CSVs (no database needed)
python run_pipeline.py --skip-db-load   # don't write results back to PostgreSQL
python run_pipeline.py --from forecasting
python run_pipeline.py --list
```

About 45 seconds end to end.

### 4. Open the dashboard

```bash
streamlit run dashboard/app.py
```

### 5. Run the tests

```bash
pytest
```

---

# ✨ Features

- PostgreSQL database integration and automated ETL pipeline
- Data cleaning with table-specific rules, **38 automated validation checks** (keys, foreign keys, ranges)
- Data profiling reports
- 10 feature-engineering scripts (sales, products, inventory, customers, territories, calendar, demand)
- Automatic detection of incomplete months (partial first month / truncated last months)
- Demand forecasting with leakage-safe, walk-forward evaluation and prediction intervals
- Inventory optimization (safety stock, reorder point, EOQ, alerts)
- Customer segmentation with churn risk
- Product recommendation ("customers also bought" and per-customer)
- Results written back to PostgreSQL in an `ai` schema (see the AI ERD)
- Streamlit dashboard
- 21 unit tests + GitHub Actions CI

---

# 🛠️ Tech Stack

| Category | Technologies |
|-----------|--------------|
| Language | Python 3.11+ |
| Database | PostgreSQL |
| Data Processing | Pandas, NumPy, SciPy |
| Machine Learning | Scikit-learn |
| Dashboard & Visualization | Streamlit, Plotly |
| Testing & CI | Pytest, GitHub Actions |
| Version Control | Git & GitHub |

---

# 📂 Project Structure

```text
SupplyMind-AI
├── run_pipeline.py              one command for the whole pipeline
├── config/config.py             DB settings (.env), paths, all model parameters
├── database/
│   ├── connection.py
│   ├── sql/                     extract_*.sql + ai_schema.sql
│   ├── erd/                     business & AI ER diagrams
│   └── data/                    raw / processed / features / outputs (generated, git-ignored)
├── scripts/
│   ├── run_etl.py, etl.py       extraction
│   ├── process_data.py          cleaning
│   ├── validate_data.py         validation checks
│   ├── profile_data.py          profiling
│   ├── feature_engineering/     10 feature builders + build_all_features.py
│   ├── forecasting/             forecasting dataset + baselines
│   └── load_ai_results.py       writes results to the ai schema
├── models/
│   ├── forecasting.py           Phase 6
│   ├── inventory.py             Phase 7
│   ├── segmentation.py          Phase 8
│   ├── recommendation.py        Phase 9
│   └── utils.py
├── dashboard/                   Phase 10 — Streamlit app
├── reports/                     generated markdown reports (validation, profile, model results)
├── tests/                       pytest suite
└── docs/                        architecture, data flow, features, AI modules, roadmap, changelog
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

Pages: Overview · Demand Forecast · Inventory · Customers · Recommendations.

---

# 📈 Future Improvements

- FastAPI backend
- Docker deployment
- Scheduled retraining and model monitoring
- Component planning from the bill of materials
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
