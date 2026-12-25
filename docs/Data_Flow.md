# SupplyMind-AI Data Flow

Run everything with `python run_pipeline.py` (`--list` shows the stages).

| # | Stage | Command | Reads | Writes |
|---|---|---|---|---|
| 1 | `etl` | `python -m scripts.run_etl` | the source set in `DATA_SOURCE` | `raw/{products,inventory,customers,sales,territories,lead_times}.csv` |
| 2 | `process` | `python -m scripts.process_data` | `raw/` | `processed/` |
| 3 | `validate` | `python -m scripts.validate_data` | `processed/` | `reports/data_validation.md`, `outputs/monitoring/validation.json` (stops on errors) |
| 4 | `profile` | `python -m scripts.profile_data` | `processed/` | `reports/data_profile.md` |
| 5 | `features` | `python -m scripts.feature_engineering.build_all_features` | `processed/` | `features/` (see below) |
| 6 | `forecast_dataset` | `python -m scripts.forecasting.build_forecasting_dataset` | `features/demand/monthly_product_demand.csv` | `features/demand/forecasting_dataset.csv`, `forecast_inference.csv` |
| 7 | `baselines` | `python -m scripts.forecasting.evaluate_baselines` | forecasting dataset | `outputs/forecasting/baseline_results.csv` |
| 8 | `forecasting` | `python -m models.forecasting` | `processed/` sales and products (demand panel) | `outputs/forecasting/`, `reports/forecasting_results.md` |
| 9 | `inventory` | `python -m models.inventory` | `features/inventory/inventory_dataset.csv` + demand forecast | `outputs/inventory/`, `reports/inventory_results.md` |
| 10 | `segmentation` | `python -m models.segmentation` | `features/customers/` | `outputs/segmentation/`, `reports/segmentation_results.md` |
| 11 | `recommendation` | `python -m models.recommendation` | `features/products/order_baskets.csv` | `outputs/recommendation/`, `reports/recommendation_results.md` |
| 12 | `monitor` | `python -m models.monitoring` | `outputs/*/metrics.json`, test predictions | `outputs/monitoring/metrics_history.csv`, `health.json` (warnings, never stops the run) |
| 13 | `summary` | `python -m scripts.build_metrics_summary` | `outputs/`, `artifacts/*.json` | `reports/metrics_summary.md` |
| 14 | `load_db` | `python -m scripts.load_ai_results` | `outputs/` | `ai.*` tables in PostgreSQL |

All paths above are relative to `database/data/` unless they start with `reports/`.

## Feature files

```
features/
├── shared/
│   ├── sales_features.csv          one row per order line (the "fact table")
│   ├── calendar_features.csv       one row per order date
│   └── territory_features.csv      one row per sales territory
├── products/
│   ├── product_features.csv        product master + lifetime sales + ABC class
│   └── order_baskets.csv           (order, product) pairs for recommendation
├── inventory/
│   ├── inventory_features.csv      stock aggregated over locations
│   └── inventory_dataset.csv       stock + cost + lead time + 12-month demand stats
├── customers/
│   ├── customer_features.csv       RFM + behaviour per customer
│   └── segmentation_dataset.csv    log-scaled clustering matrix
└── demand/
    ├── monthly_total_demand.csv    company totals per month, incomplete months flagged
    ├── monthly_product_demand.csv  product × month (complete months only)
    ├── forecasting_dataset.csv     model-ready rows with train/validation/test split
    └── forecast_inference.csv      latest month → next-month forecast input
```

## Dependencies between models

Inventory optimisation consumes the demand forecast
(`outputs/forecasting/demand_forecast.csv`). If it is missing, inventory falls
back to 12-month average demand. The other models are independent.

## User decisions

The dashboard's Decisions page writes to `ai.decision` (`database/decisions.py`, `database/sql/ai_decisions.sql`). The
pipeline neither reads nor changes this table. The home pages of the planner and finance roles compare the latest decision
per product with the current `inventory_recommendations.csv` (`dashboard/impact.py`). It has no foreign key to the result tables, because those are truncated
with `CASCADE` on every `load_db`.
