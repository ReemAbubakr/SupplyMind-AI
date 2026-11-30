# AI Modules

Results below are from the AdventureWorks OLTP sample (newer release, orders May 2022 – June 2025).
Your numbers will differ slightly on the classic 2011–2014 release; re-run `python run_pipeline.py`
and read `reports/*.md` for the current values.

---

## 1. Demand Forecasting — `models/forecasting.py`

**Question:** how many units of each product will sell next month?

| | |
|---|---|
| Grain | product × month, target = next month's units |
| Evaluation | walk-forward: before each validation/test month the model is retrained on all earlier months |
| Selection | lowest **validation** WAPE; test is used once for the final score |
| Baselines | Naive (this month), Lag-2, Moving Average 3 / 6 (`scripts/forecasting/evaluate_baselines.py`) |
| Candidates | HGB-Poisson, HGB-Poisson on a scale-free target, Random Forest (scale-free), Ensemble |
| Intervals | 80% split-conformal: ratio of actual/forecast on validation scales each forecast |

**Results (test, Dec 2024 – Apr 2025 targets):**

| Model | WAPE | MAE |
|---|---|---|
| **Ensemble (selected)** | **17.7%** | **11.8** |
| Naive | 20.6% | 13.7 |
| Moving Average 3 | 22.5% | 15.0 |
| Lag-2 (the old "naive") | 29.4% | 19.7 |

The ensemble cuts the error by **13.9% vs Naive**; the 80% interval covers 84% of test actuals.
WAPE = Σ|actual − forecast| / Σ actual (safe with the many zero-demand months).

**Why the scale-free target:** in mid-2024 AdventureWorks launched many products and online volume
jumped. A model trained on absolute units from the older period under-reacts; predicting demand
*relative to each product's recent level* generalises across the shift.

**Output:** `outputs/forecasting/demand_forecast.csv`: forecast, lower/upper bound and a confidence
score (1 / (1 + 6-month coefficient of variation)) per product.

---

## 2. Inventory Optimization — `models/inventory.py`

**Question:** what should we order, what is at risk, and where is cash tied up?

| Quantity | Formula |
|---|---|
| Demand D | ML forecast (fallback: 12-month average) |
| Uncertainty σ | from the forecast interval (fallback: 12-month std) |
| Lead time L | DaysToManufacture + 14 procurement days |
| Safety stock | z · σ · √L, z = 1.65 (~95% service level) |
| Reorder point | D · L + safety stock |
| EOQ | √(2 · annual demand · ordering cost / holding cost) |

Statuses: **Component** (not a finished good, demand comes from the bill of materials) ·
**Discontinued** (never reorder, clear stock) · **Stockout Risk** · **Reorder** · **Dead Stock** ·
**Overstock** (> 6 months of cover) · **Healthy** · **Inactive**.

**Results:** 186 active finished goods evaluated; 50 high-priority stock-out risks; $0.83M of recommended
orders; $11.9M of excess stock (mostly $8.4M in discontinued products). The order / don't-order decision
agrees with AdventureWorks' own `ReorderPoint` **92%** of the time.

> AdventureWorks' `ProductInventory` is a static snapshot not driven by the sales history, so absolute
> stock levels are illustrative; the policy logic transfers to real data.

---

## 3. Customer Segmentation — `models/segmentation.py`

**Question:** which groups of customers behave alike, and how should we treat each?

Pipeline: log RFM features → StandardScaler → K-Means. Silhouette is reported for k = 3…8; k = 5 is
fixed in config for interpretability (k = 3/4 merge one-time and repeat bike buyers). Ward hierarchical
clustering on a 5,000-customer sample agrees with K-Means at **ARI 0.85**.

| Segment | Customers | Revenue share | Action |
|---|---|---|---|
| Reseller Accounts | 635 | 73.3% | account management, volume pricing |
| Loyal High-Value | 5,132 | 20.4% | VIP programme, early access |
| One-Time Big Spenders | 4,110 | 5.8% | cross-sell accessories for their bike |
| Occasional Low-Value | 6,951 | 0.3% | low-cost automated promotions |
| New Low-Value | 2,291 | 0.2% | onboarding, nudge to a second purchase |

Segment names are derived from each cluster's profile (spend, frequency, recency, store share), so they
stay correct if k or the data changes. **Churn risk** = recency / (2 × usual gap between orders), 0–1.

---

## 4. Product Recommendation — `models/recommendation.py`

**Question:** what else will this basket / this customer buy?

| Method | Idea |
|---|---|
| Popularity | most-ordered products (baseline) |
| Association Rules | confidence(i → j) for pairs in ≥ 10 orders with lift > 1 |
| Item-Item CF | cosine similarity of customer-purchase vectors |
| **Hybrid** | w · normalised CF + (1 − w) · popularity; w tuned on a validation window |

Evaluation on the last 90 days (weights tuned on the 90 days before):

| Method | Product page hit@5 | Customer next purchase hit@5 |
|---|---|---|
| Popularity | 25.8% | 51.6% |
| Association Rules | 37.8% | 26.7% |
| Item-Item CF | 38.7% | 17.6% |
| **Hybrid** | **42.1%** | **51.7%** |

For product pages ("customers also bought") the hybrid is 63% better than popularity. For a customer's
next purchase it only **ties** popularity: repeat customers mostly come back for the same best-selling
accessories (bottles, tubes, helmets). Only products sold in the last 90 days are recommended.

---

## Where results are stored

| Module | CSV / JSON | Database (`ai` schema) |
|---|---|---|
| Forecasting | `outputs/forecasting/` | `demandforecast`, `modelfeature`, `featurestore` |
| Inventory | `outputs/inventory/` | `inventoryrecommendation`, `aialert` |
| Segmentation | `outputs/segmentation/` | `customersegment` |
| Recommendation | `outputs/recommendation/` | `productrecommendation` |
| All | `outputs/*/metrics.json` | `aimodel`, `prediction`, `modelmetric` |
