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
| Recency weighting | training rows weighted 0.5^(age / 12 months), so the model adapts faster after a shift |

**Results (test, Dec 2024 – Apr 2025 targets):**

| Model | WAPE | MAE |
|---|---|---|
| **Ensemble (selected), recency-weighted** | **17.1%** | **11.4** |
| Ensemble, unweighted (previous version) | 17.7% | 11.8 |
| Naive | 20.6% | 13.7 |
| Moving Average 3 | 22.5% | 15.0 |
| Lag-2 (the old "naive") | 29.4% | 19.7 |

The ensemble cuts the error by **16.7% vs Naive**; the 80% interval covers 86% of test actuals.
WAPE = Σ|actual − forecast| / Σ actual (safe with the many zero-demand months).

**How the recency weighting was chosen:** half-lives of 3, 6 and 12 months were compared on two
windows before the test period (the last 4 training months and the validation months). 12 months
was the only setting that improved every candidate model on both windows; the test set was then
checked once. Extra features (product-model, subcategory, company-wide and reseller/online demand)
were also tried and **not** adopted: they helped one window and hurt the other.

**Limitation:** during an abrupt shift (June 2024, when online orders quadrupled) the simple Naive
forecast beat every model for a few months, because models learn from history. Retraining
monthly with recency weighting shortens that lag but cannot remove it.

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

**Results:** 186 active finished goods evaluated; 52 high-priority stock-out risks; $0.84M of recommended
orders; $12.0M of excess stock (mostly $8.4M in discontinued products). The order / don't-order decision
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
stay correct if k or the data changes.

**Churn risk** = probability of no order in the next 180 days, from one logistic regression per customer
type (Store / Individual) on log RFM-style features. It is trained on what actually happened in the most
recent completed 180 days, and checked out of time: trained 360 days before the last order, scored
180 days before it, compared with who really ordered afterwards.

| Customers | AUC learned model | AUC old recency rule |
|---|---|---|
| All | **0.789** | 0.290 |
| Individual | **0.766** | 0.255 |
| Store | **0.947** | 0.923 |

AUC 0.5 = random. The old rule (days since last order vs. the usual gap) was **worse than random** for
individuals: many 2022–23 bike buyers came back for accessories, while recent one-time buyers did not.
It ranked "New Low-Value" customers safest (0.13); the learned model ranks them most at risk (0.85).
The rule remains as a fallback when a customer type has too little history to learn from.

---

## 4. Product Recommendation — `models/recommendation.py`

**Question:** what else will this basket / this customer buy?

| Method | Idea |
|---|---|
| Popularity | most-ordered products (baseline) |
| Association Rules | confidence(i → j) for pairs in ≥ 10 orders with lift > 1 |
| Item-Item CF | cosine similarity of customer-purchase vectors |
| **Hybrid** | w · normalised CF + (1 − w) · recent popularity; w tuned on a validation window |

Hybrid refinements, each kept only because it improved the validation window and then held on the holdout:

- **Recent popularity:** orders count 0.5^(age / 30 days), so the blend follows the current product range.
- **Popularity by customer type** for customer recommendations (resellers and individuals buy very differently).
- **Buy again for resellers:** 82% of resellers re-order products they bought before, while only 12% of
  individuals do. Store customers get their past (still-selling) products first, labelled "Buy again".

Evaluation on the last 90 days (weights tuned on the 90 days before):

| Method | Product page hit@5 | Customer next purchase hit@5 | …new products only |
|---|---|---|---|
| Popularity (baseline) | 25.8% | 51.6% | 51.1% |
| Association Rules | 37.8% | 26.7% | 23.5% |
| Item-Item CF | 38.7% | 17.6% | 14.8% |
| Hybrid, previous version | 42.1% | 51.7% | 51.3% |
| **Hybrid** | **42.8%** | **55.2%** | 50.3% |

For product pages ("customers also bought") the hybrid is 66% better than popularity. For a customer's
next purchase the gain comes from resellers' re-orders; on **new** products only, the hybrid is about
level with popularity (individuals mostly come back for the same best-selling accessories), which is
why that column is reported separately. Only products sold in the last 90 days are recommended.

---

## Where results are stored

| Module | CSV / JSON | Database (`ai` schema) |
|---|---|---|
| Forecasting | `outputs/forecasting/` | `demandforecast`, `modelfeature`, `featurestore` |
| Inventory | `outputs/inventory/` | `inventoryrecommendation`, `aialert` |
| Segmentation | `outputs/segmentation/` | `customersegment` |
| Recommendation | `outputs/recommendation/` | `productrecommendation` |
| All | `outputs/*/metrics.json` | `aimodel`, `prediction`, `modelmetric` |
