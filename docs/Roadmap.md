# SupplyMind-AI Development Roadmap

## Phase 1 — Project setup ✅
- Project initialization, GitHub repository, PostgreSQL setup

## Phase 2 — Database design ✅
- Business ER diagram (`database/erd/business_erd.*`), AI results ER diagram (`database/erd/ai_erd.*`)
- Data Dictionary

## Phase 3 — ETL pipeline ✅
- SQL extraction (`database/sql/extract_*.sql`), CSV generation (`scripts/run_etl.py`)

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
- K-Means (+ hierarchical comparison), named segments, learned churn model (AUC 0.79)

## Phase 9 — Product recommendation ✅
- Association rules, item-item CF, validated hybrid with recent / customer-type popularity and "buy again"

## Phase 10 — Dashboard ✅
- Streamlit dashboard (`dashboard/app.py`), results written back to the `ai` schema

## Engineering ✅
- One-command pipeline (`run_pipeline.py`, `--watch` for live data), model monitoring, 35 pytest tests, GitHub Actions CI

---

## Next ideas ⬜
- FastAPI backend serving forecasts and recommendations
- Docker Compose (PostgreSQL + pipeline + dashboard)
- Send health-check warnings by email / Teams instead of only showing them on the dashboard
- Use bill-of-materials (`production.billofmaterials`) to plan component demand
- Use real supplier lead times (`purchasing.productvendor.averageleadtime`) instead of a fixed 14 days
- Cloud deployment (Streamlit Community Cloud / Azure / AWS)
