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
| Intervals | 80% split-conformal: ratio of actual/forecast on validation scales each forecast, calibrated separately per recent-volume group |
| Recency weighting | training rows weighted 0.5^(age / 12 months), so the model adapts faster after a shift |

**Results (test, Dec 2024 – Apr 2025 targets):**

| Model | WAPE | MAE |
|---|---|---|
| **Ensemble (selected), recency-weighted** | **17.1%** | **11.4** |
| Ensemble, unweighted (previous version) | 17.7% | 11.8 |
| Naive | 20.6% | 13.7 |
| Moving Average 3 | 22.5% | 15.0 |
| Lag-2 (the old "naive") | 29.4% | 19.7 |

The ensemble cuts the error by **16.7% vs Naive**; the 80% interval covers 87% of test actuals.
WAPE = Σ|actual − forecast| / Σ actual (safe with the many zero-demand months).

**How the recency weighting was chosen:** half-lives of 3, 6 and 12 months were compared on two
windows before the test period (the last 4 training months and the validation months). 12 months
was the only setting that improved every candidate model on both windows; the test set was then
checked once. Extra features (product-model, subcategory, company-wide and reseller/online demand)
were also tried and **not** adopted: they helped one window and hurt the other.

**Error analysis (test months):** the model beats naive on every volume tier and product age except
**high-volume Accessories** (13.6% vs naive 12.0% WAPE), steady online sellers where "next month = this
month" is very strong. Blending with naive, correcting bias and a faster-moving level were tested on the
dev and validation windows: each helped one window and hurt the other (naive wins during demand shocks,
the model wins in calm periods), so none was adopted. The `monitoring` stage instead warns when the model
starts losing to naive.

**Interval calibration:** one global ratio left the intervals lopsided (actual demand fell below the lower
bound 0-4% of the time, above the upper bound 13.5%) and protected small products less than large ones.
Factors are now calibrated per recent-volume group, using as many groups (up to 4) as keep at least 100
validation rows each (2 on AdventureWorks; finer automatically as data grows). Small products get
×0.20-×1.46, large ones ×0.47-×1.26.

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

**Results:** 186 active finished goods evaluated; 50 stock-out risks (52 high-priority actions); $0.87M of recommended
orders; $12.0M of excess stock (mostly $8.4M in discontinued products). The order / don't-order decision
agrees with AdventureWorks' own `ReorderPoint` **92%** of the time.

**Does the policy deliver its 95% service level?** Backtested on the 971 held-out product-months:
forecast + safety buffer covered actual demand **95.6%** of the time (target 95.1%). With per-group
intervals the result is the same overall but more even (smaller products 92.6% → 93.8%, larger
98.6% → 97.3%) with **15% fewer buffer units**; today's recommended safety stock value fell 7.7%.
An alternative that takes the buffer straight from the empirical 95th percentile of errors was tested
and not adopted (95.9% with more stock). The backtest runs on every pipeline run.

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

**Calibration:** out of time, the mean predicted churn was 68% vs 67% observed (Brier 0.174 vs 0.236 for a
constant guess), and 88% of customers scored ≥ 0.8 (the dashboard's at-risk list) really did churn. The
0.4-0.6 band is imprecise (53% predicted, 29% observed); recalibrating it would need a third time window,
which the data is too short for.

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

## 5. Monitoring — `models/monitoring.py`

Runs after the models on every pipeline run (so `--watch` builds a history). It appends the run's key
metrics to `outputs/monitoring/metrics_history.csv` and runs five health checks, shown on the dashboard's
Overview page. Warnings never stop the pipeline.

| Check | Warns when |
|---|---|
| forecast vs naive (recent) | the model's WAPE on the last 3 evaluated months is worse than naive: demand has probably shifted |
| forecast degradation | test WAPE is more than 20% worse than the previous run |
| safety stock | the backtested service level is more than 2 points below target |
| churn model | out-of-time AUC below 0.60 or not better than the recency rule |
| recommendations | the hybrid no longer beats popularity on product pages |

---

## Where results are stored

| Module | CSV / JSON | Database (`ai` schema) |
|---|---|---|
| Forecasting | `outputs/forecasting/` | `demandforecast`, `modelfeature`, `featurestore` |
| Inventory | `outputs/inventory/` | `inventoryrecommendation`, `aialert` |
| Segmentation | `outputs/segmentation/` | `customersegment` |
| Recommendation | `outputs/recommendation/` | `productrecommendation` |
| All | `outputs/*/metrics.json` | `aimodel`, `prediction`, `modelmetric` |
| Monitoring | `outputs/monitoring/` | n/a |
