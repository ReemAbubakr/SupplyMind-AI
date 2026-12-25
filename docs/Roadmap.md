# SupplyMind-AI Development Roadmap

## Phase 1 — Project setup ✅
- Project initialization, GitHub repository, PostgreSQL setup

## Phase 2 — Database design ✅
- Business ER diagram (`database/erd/business_erd.*`), AI results ER diagram (`database/erd/ai_erd.*`)
- Data Dictionary

## Phase 3 — ETL pipeline ✅
- SQL extraction (now `ingestion/adventureworks/sql/`), CSV generation (`scripts/run_etl.py`)

## Phase 4 — Data cleaning, validation, profiling ✅
- Table-specific cleaning rules, 38 automated checks (PK, FK, ranges), profile report

## Phase 5 — Feature engineering ✅
- 10 feature scripts, incomplete-month detection, forecasting dataset with leakage-safe split

## Phase 6 — Demand forecasting ✅
- Day 1: forecasting dataset · Day 2: baselines (bug fixed) · Day 3: ML models, walk-forward evaluation,
  conformal intervals, recency-weighted training → 16.7% lower WAPE than naive

## Phase 7 — Inventory optimization ✅
- Safety stock, reorder point, EOQ, status & priority, alerts

## Phase 8 — Customer segmentation ✅
- K-Means (+ hierarchical comparison), named segments, churn model (AUC 0.764 after the v2 audit)

## Phase 9 — Product recommendation ✅
- Association rules, item-item CF, validated hybrid with recent / customer-type popularity and "buy again"

## Phase 10 — Dashboard ✅
- Streamlit dashboard (`dashboard/app.py`), results written back to the `ai` schema

## Engineering ✅
- One-command pipeline (`run_pipeline.py`, `--watch` for live data), model monitoring, pytest suite, GitHub Actions CI

---

## Phase 11 — Audit and v2 ✅
- Database analysis, model audit, forecasting research lab (baselines, LightGBM, Optuna, Chronos, TimesFM)
- Forecasting v2, observed lead times, churn and segmentation checks, model registry, FastAPI service

## Phase 12 — Roles, decisions and reproducible setup ✅
- Role views, what-if planning, decision log with undo, decision impact per role
- Questions matched to topics by their wording, with a request to rephrase when unclear
- Docker Compose with a loader that downloads AdventureWorks from its publishers

## Phase 13 — Data contract and design notes ✅
- Canonical input tables with checks, AdventureWorks and CSV connectors
- Smoke test on a disposable stack, Makefile, demo walkthrough with a recorder
- Design notes, and a design for sign-in ([Access_Control.md](Access_Control.md))

## Next ideas ⬜
- Sign-in with real per-role permissions, once an identity provider is chosen ([design](Access_Control.md))
- A demand model that also works for businesses with online orders only
- Run the containers on the official images in CI
- Send health-check warnings by email / Teams instead of only showing them on the dashboard
- Use bill-of-materials (`production.billofmaterials`) to plan component demand
- Cloud deployment (Streamlit Community Cloud / Azure / AWS)
- A model-backed provider for "Ask the data", once one is configured
- Shrink forecasts for near-dead products; re-test Chronos-2 with covariates
