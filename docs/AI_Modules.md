# AI Modules

Results from the classic AdventureWorks database (orders 2011-05-31 → 2014-06-30), produced by
`python run_pipeline.py`. The current values are always in `reports/*.md` and
`database/data/outputs/*/metrics.json`. How each choice was made:
[Experiment_Report.md](Experiment_Report.md).

---

## 1. Demand Forecasting — `models/forecasting.py`

**Question:** how many units of each product will sell next month?

| | |
|---|---|
| Grain | product × month, next month's units; one global model across products |
| Demand month | reseller batches dated the 1st count in the month they close (`DEMAND_REBUCKET_RESELLER_DAY1`); a month is complete only if both channels are complete |
| Rows | every product from its first sale (new products included) until its SellEndDate, zero months included |
| Model | **reseller units:** LightGBM (Poisson, recency-weighted, Optuna-tuned) on own, lifecycle, product, channel and reseller-cycle features · **online units:** last month's online units per day × days in the target month |
| Protocol | rolling origins, retrained each month; 6 validation origins choose everything, 6 test origins only report |
| Compared with | Naive, Seasonal-3, MA-3, MA-6 and the two v1 production models, on the same rows |
| Intervals | 80% split-conformal, scaled by √volume, recalibrated on the latest six backtest months (`models/intervals.py`) |
| Code | `scripts/forecasting/demand_panel.py`, `demand_features.py`, `models/demand_models.py`, `models/backtesting.py` |

**Results (test origins 2013-10 → 2014-03, 1,175 product-months):**

| Model | Test WAPE | Test MAE |
|---|---:|---:|
| **LightGBM reseller + last-month online** | **0.175** | **11.1** |
| v1 HGB-Poisson-Scaled (previous production model) | 0.202 | 12.8 |
| Naive (best baseline) | 0.256 | 16.3 |
| Moving Average 3 | 0.257 | 16.3 |

31.6% lower error than Naive and better than v1 (95% CI of the WAPE difference [−0.041, −0.014]). Bias −1.7%.
The interval covers 85.4% of test actuals (target 80%) with a mean width of 37 units; the previous version covered
93.7% with 81 units.

The most important features are the product's reseller units this month, the number of resellers buying
it, and the reseller-cycle mean (units bought by the cohorts due next month).

**Tested and not adopted:** zero-shot Chronos-Bolt, Chronos-2 and TimesFM 2.5 (no better than Naive),
Croston/SBA/TSB, hierarchy and company-level features, averaging ensembles. Moirai could not be installed
on Python 3.14. The previous model stays in `models/forecasting_legacy.py` and in every comparison.

**Output:** `outputs/forecasting/demand_forecast.csv` (forecast with reseller and online parts, interval,
confidence score), `test_predictions.csv`, `segment_errors.csv`, `model_comparison.csv`, `demand_history.csv`.

---

## 2. Inventory Optimization — `models/inventory.py`

**Question:** what should we order, what is at risk, and where is cash tied up?

| Quantity | Formula |
|---|---|
| Demand D | ML forecast (fallback: 12-month average) |
| Demand uncertainty σ | calibrated so that z · σ is the buffer that covered 95% of past forecast errors (fallback: 12-month std) |
| Lead time L | **observed:** median work-order duration (manufactured) or median vendor lead time (purchased), from `ingestion/adventureworks/sql/lead_times.sql`; fallback DaysToManufacture + 14 days |
| Lead-time uncertainty σ_L | work-order p90 − p50 spread / 1.28 (purchased: 0, not recorded) |
| Safety stock | z · √(L · σ² + D² · σ_L²), z = 1.65 (~95% service level) |
| Reorder point | D · L + safety stock |
| EOQ | √(2 · annual demand · ordering cost / holding cost) |

Statuses: Component · Discontinued · Stockout Risk · Reorder · Dead Stock · Overstock (> 6 months of
cover) · Healthy · Inactive.

**Results:** backtested service level **95.7%** (target 95.1%; before: 98.4% with 70% more buffer), 61 high-priority
actions, $0.58M of recommended orders, 90% agreement with AdventureWorks' own reorder points. Lead times for all
488 products come from data (median 17 days purchased, 12 days manufactured; 42% of work orders finish
late).

**What-if** (`models.inventory.what_if`, dashboard and `POST /inventory/what-if`): the same calculation with another
service level (80–99.5%) or purchased products arriving up to 90 days later. The buffer is calibrated at the 95%
level; other levels are scaled from it with the normal distribution. Nothing is saved.

> `ProductInventory` is a static snapshot that cannot be reconciled with the transaction history, so stock
> levels, order and excess values are illustrative. The service-level backtest measures the forecast and
> buffer against real demand, not real stockouts.

---

## 3. Customer Segmentation and Churn — `models/segmentation.py`

**Segments:** K-Means on log-RFM, average order value, category breadth, online ratio and a store flag;
k = 5 fixed for interpretability (best silhouette k = 3). Ward agreement ARI 0.85; **bootstrap stability
ARI 1.00** (10 refits on 80% samples); Davies–Bouldin 1.12.

| Segment | Customers | Revenue share | Action |
|---|---:|---:|---|
| Reseller Accounts | 635 | 73.3% | account management, volume pricing |
| Loyal High-Value | 5,132 | 20.4% | VIP programme, early access |
| One-Time Big Spenders | 4,110 | 5.8% | cross-sell accessories for their bike |
| Occasional Low-Value | 6,951 | 0.3% | low-cost automated promotions |
| New Low-Value | 2,291 | 0.2% | onboarding, nudge to a second purchase |

**Churn risk** = probability of no order in the next 180 days. Data cut at the last month complete in
both channels (2014-04-30). One estimator per customer type, chosen on an earlier out-of-time window:
gradient boosting for stores, a calibrated recency rule for individuals (recent one-time buyers churn
more).

| Customers | Churn rate | AUC | PR-AUC | Precision at risk ≥ 0.8 |
|---|---:|---:|---:|---:|
| All | 59% | **0.764** | 0.791 | 81% |
| Individuals | 61% | 0.746 | 0.788 | 81% |
| Stores | 27% | 0.912 | 0.830 | 92% |

Limitations: for individuals the validation window could not separate estimators, and their probabilities
are poorly calibrated (use the ranking). Their median gap to a second order is ~1 year, so "churn" means
"no purchase in 6 months". The previously documented AUC 0.79 included customers whose orders fell in the
truncated last months.

---

## 4. Product Recommendation — `models/recommendation.py`

| Method | Idea |
|---|---|
| Popularity | most-ordered products (baseline) |
| Association Rules | confidence(i → j) for pairs in ≥ 10 orders with lift > 1 |
| Item-Item CF | cosine similarity of customer-purchase vectors |
| **Hybrid** | w · normalised CF + (1 − w) · recent popularity (by customer type); "buy again" first for resellers; w tuned on the 90 days before the holdout |

Holdout: last 90 days.

| Method | Basket hit@5 | Basket NDCG@5 | Next-purchase hit@5 | …new products only | Catalogue coverage |
|---|---:|---:|---:|---:|---:|
| Popularity | 25.8% | 0.165 | 51.6% | 51.1% | 5% |
| Association Rules | 37.8% | 0.293 | 26.7% | 23.4% | 60% |
| Item-Item CF | 38.7% | 0.309 | 17.6% | 14.8% | 67% |
| **Hybrid** | **42.8%** | **0.322** | **55.2%** | 50.3% | **67%** |

The next-purchase gain comes from resellers' re-orders; on new products only, the hybrid is level with
popularity. The trained hybrid is saved (`artifacts/product_recommender.pkl`) so the API can score any
basket.

---

## 5. Monitoring — `models/monitoring.py`

Runs after the models on every pipeline run; appends to `outputs/monitoring/metrics_history.csv`.

| Check | Warns when |
|---|---|
| forecast vs best baseline (recent) | the model's WAPE on the last 3 evaluated months is worse than the best simple baseline |
| forecast degradation | test WAPE more than 20% worse than the previous run |
| safety stock | backtested service level more than 2 points below target |
| churn model | AUC below 0.60 or not better than the recency rule in its better direction |
| recommendations | the hybrid no longer beats popularity on product pages |

---

## 6. Model registry and API

Every training run saves a new version: `artifacts/registry/<model>/v<N>/` (model + metadata) and an
index `versions.json`; `artifacts/<model>.pkl` is the current version. The FastAPI service (`api/`)
serves forecasts, inventory decisions, alerts, live recommendations and churn risk, with the model
version in every response. See the README.

## Where results are stored

| Module | CSV / JSON | Database (`ai` schema) |
|---|---|---|
| Forecasting | `outputs/forecasting/` | `demandforecast`, `modelfeature`, `featurestore` |
| Inventory | `outputs/inventory/` | `inventoryrecommendation`, `aialert` |
| Segmentation | `outputs/segmentation/` | `customersegment` |
| Recommendation | `outputs/recommendation/` | `productrecommendation` |
| All | `outputs/*/metrics.json` | `aimodel`, `prediction`, `modelmetric` |
| Monitoring | `outputs/monitoring/` | n/a |
| User decisions | n/a | `decision` (written by the dashboard only) |
