# Experiment Report: Demand Forecasting v2 and Module Improvements

Every number here comes from an actual run on the classic AdventureWorks database (orders 2011-05-31 →
2014-06-30), recorded in `experiments/results/registry.jsonl` and the `stage*_*.csv` files. Background:
[Database_Analysis.md](Database_Analysis.md) (what the data is) and [Model_Audit.md](Model_Audit.md) (what was
wrong).

---

## 1. Protocol

| | |
|---|---|
| Task | next-month units per product (global model across products) |
| Backtest | rolling origin, expanding window, retrained at every origin |
| Inner folds | 6 origins, 2012-10 → 2013-03: hyperparameter tuning only |
| Validation | 6 origins, 2013-04 → 2013-09: every choice (features, model, ensemble, intervals) |
| Test | 6 origins, 2013-10 → 2014-03: scored **once**, after all choices were fixed |
| Primary metric | WAPE = Σ\|actual − forecast\| / Σ actual (safe with zero-demand months) |
| Also | MAE, RMSE, bias, per-segment WAPE |
| Significance | product-level bootstrap (1,000 resamples) of the WAPE difference, 95% CI |

The validation window contains the July 2013 online launch (a hard regime change); the test window
contains the reseller batches dated the 1st (the representation problem). Both are realistic stress tests.

---

## 2. Stage 1: demand representation and baselines

**Hypothesis.** Reseller batches dated the 1st of the next month (Database_Analysis §4) are label noise.
Assigning them to the month they close removes the noise without changing the business meaning.

Validation WAPE, identical calendar origins for both representations:

| Method | As dated | Rebucketed |
|---|---:|---:|
| Naive (this month) | 0.364 | 0.364 |
| v1 HGB-Poisson (production v1 family) | 0.370 | **0.362** |
| v1 Ensemble | 0.382 | 0.373 |
| SES | 0.387 | 0.372 |
| Moving average 3 | 0.392 | 0.392 |
| v1 HGB-Poisson-Scaled (v1's selected model) | 0.406 | 0.396 |
| Moving average 6 | 0.451 | 0.451 |
| Seasonal naive, lag 3 (reseller cycle) | 0.481 | 0.481 |
| TSB | 0.540 | 0.541 |
| Croston | 0.555 | 0.556 |
| SBA | 0.564 | 0.565 |

Findings:

- Validation targets are identical in both representations (no batch was dated the 1st in that window);
  the cleaner *training* history already helps the ML models. The real effect is in the test window.
- **The v1 production models are no better than Naive** on validation.
- **Seasonal naive (lag 3) is weak** at product level: each product is bought by all three quarterly
  reseller cohorts, so the cycle averages out. The hypothesis "the quarterly cycle is a strong baseline"
  was wrong at this grain.
- **Croston, SBA and TSB are the worst methods** (bias −15% to −20%): most volume is not intermittent.

**Adopted:** rebucketed representation (approved), per-channel completeness check (May 2014 excluded),
lifecycle rows until SellEndDate, every product from its first month.

---

## 3. Stage 3: global gradient boosting (LightGBM)

Feature-group ablation (Poisson objective, recency half-life 12 months), validation WAPE and difference
to Naive:

| Features | WAPE | vs Naive [95% CI] |
|---|---:|---|
| own lags and rolling means | 0.344 | −0.020 [−0.043, +0.003] |
| + lifecycle (age, intermittency) | 0.351 | −0.013 [−0.035, +0.011] |
| + product attributes | 0.337 | −0.027 [−0.049, −0.005] |
| + channel split of history | 0.341 | −0.023 [−0.044, −0.002] |
| **+ reseller cycle** | **0.317** | **−0.046 [−0.068, −0.026]** |
| + hierarchy (subcategory, model, company) | 0.349 | −0.014 [−0.035, +0.005] |

Training choices on the best feature set:

| Variant | WAPE | vs Naive |
|---|---:|---|
| base (Poisson, half-life 12) | 0.317 | −0.046 |
| Tweedie | 0.311 | −0.053 |
| L2 | 0.332 | −0.031 |
| no recency weight / half-life 6 / 24 | 0.320 / 0.323 / 0.316 | ≈ |
| **separate reseller and online models** | **0.302** | **−0.062 [−0.083, −0.041]** |
| + subcategory / model due reseller units | 0.309 | −0.055 |
| + company-level totals | 0.350 | −0.014 (bias −10%) |

- The **reseller-cycle features** (units and resellers that bought 2 months ago, i.e. are due again) help
  in a global model even though the seasonal baseline alone does not.
- **Company-level features hurt**: they extrapolate badly through the online launch.
- Splitting by channel helps most: resellers and individuals are different businesses.

**Nested tuning (Optuna, 40 trials on the inner folds):** inner WAPE 0.266 → 0.263; validation
0.300 → 0.295. Tuning adds ~1–2%; the defaults were close to optimal.

---

## 4. Stage 4: time-series foundation models (zero-shot)

Checked before use: licence, Python 3.14 support, CPU feasibility. Inference ran locally on CPU.

| Model | Licence | Installed | Notes |
|---|---|---|---|
| Chronos-Bolt small / base (Amazon) | Apache-2.0 | yes (`chronos-forecasting` 2.3.2) | ~0.1 s per batch of 185 series |
| Chronos-2 (Amazon) | Apache-2.0 | yes | |
| TimesFM 2.5, 200M (Google) | Apache-2.0 | yes (`timesfm[torch]` 3.0.2) | hangs on all-zero series; answered with 0 |
| Moirai (Salesforce, `uni2ts` 2.0) | Apache-2.0 | **no** | pins numpy 1.26, scipy 1.11, torch < 2.5: no builds for Python 3.14; needs a separate Python 3.10/3.11 environment |

Validation WAPE (median forecast), difference to Naive and to the stage 3 LightGBM:

| Model | WAPE | vs Naive [95% CI] | vs LightGBM [95% CI] |
|---|---:|---|---|
| LightGBM channel-split (tuned) | **0.295** | −0.069 [−0.092, −0.048] | — |
| Naive | 0.364 | — | +0.069 |
| Chronos-Bolt-base | 0.371 | +0.007 [−0.003, +0.019] | +0.076 [+0.059, +0.095] |
| Chronos-Bolt-base, per channel | 0.374 | +0.011 | +0.079 |
| TimesFM 2.5, per channel | 0.373 | +0.010 | +0.079 |
| TimesFM 2.5 | 0.378 | +0.014 | +0.083 |
| Chronos-Bolt-small | 0.381 | +0.017 [+0.007, +0.029] | +0.086 |
| Chronos-2 | 0.381 | +0.017 [+0.006, +0.030] | +0.086 |
| Chronos-2, per channel | 0.392 | +0.028 | +0.097 |

**Result: zero-shot foundation models do not beat Naive here and lose clearly to the global LightGBM.**
Likely reasons: series are 1–35 months long, and the strongest signal (which resellers are due to
re-order, and launch waves across products) is not in a single product's history. The base models take
no covariates. By segment they were competitive only on online-dominated products, where Naive is equally
good. **Not adopted**; the code remains in `experiments/foundation.py` for re-testing when more history
exists or with covariates (Chronos-2 supports them).

Deep learning trained from scratch (N-BEATS, TFT, DeepAR, LSTM) was not run: ~4,400 product-months is
far below what these models need, and pretrained models (which address exactly that) already lost.

---

## 5. Stage 5: ensembles (pre-declared, 7 candidates)

| Candidate | WAPE | vs LightGBM [95% CI] |
|---|---:|---|
| LightGBM (both channels) | 0.295 | — |
| mean(LightGBM, Naive) | 0.296 | +0.001 [−0.008, +0.012] |
| mean(LightGBM, Chronos-Bolt-base) | 0.304 | +0.009 |
| mean(LightGBM, TimesFM 2.5) | 0.302 | +0.008 |
| **LightGBM reseller + Naive online** | **0.283** | **−0.011 [−0.018, −0.005]** |
| LightGBM reseller + Chronos-Bolt-base online | 0.288 | −0.007 [−0.013, −0.000] |
| LightGBM reseller + TimesFM 2.5 online | 0.286 | −0.009 [−0.014, −0.003] |

**Adopted: LightGBM for reseller units + last month's units for online.** It is the best and the simplest
option: online demand is a steady flow of single units where last month is hard to beat; reseller demand
is batch- and cycle-driven, where the model adds value.

---

## 6. Final test (scored once)

Test origins 2013-10 → 2014-03 (1,175 product-months).

| Model | Validation WAPE | Test WAPE | Test MAE | Test bias |
|---|---:|---:|---:|---:|
| **v2: LightGBM reseller + naive online** | **0.283** | **0.178** | **11.3** | −1.5% |
| v1 HGB-Poisson-Scaled (old production model) | 0.396 | 0.202 | 12.8 | +1.5% |
| v1 HGB-Poisson | 0.362 | 0.232 | 14.8 | −1.1% |
| Naive (best baseline on validation) | 0.364 | 0.256 | 16.3 | −0.8% |
| Moving average 3 | 0.392 | 0.257 | 16.3 | −1.5% |

- vs Naive: −0.078 WAPE, 95% CI [−0.101, −0.061] → **30.6% lower error**
- vs the v1 production model: −0.024, 95% CI [−0.038, −0.013]
- The model chosen on validation is also best on test.

**Before / after, as the pipeline reported it.** v1 on the as-dated data reported test WAPE **0.616** with
45.5% interval coverage, and lost to three baselines. On the same test window with the new representation
and protocol, v2 scores **0.178**. That gap mixes three effects: the representation fix (which also helps
v1: 0.202), the new model (0.202 → 0.178), and a different test window (6 origins ending 2014-03 instead of
5 ending 2014-04, because May 2014 is now correctly treated as incomplete).

**Where v2 wins and loses (test WAPE, v2 / v1 / Naive):**

| Segment | v2 | v1 | Naive |
|---|---:|---:|---:|
| products with 3–6 months of history | **0.184** | 0.335 | 0.385 |
| Bikes | **0.168** | 0.207 | 0.298 |
| Components | **0.305** | 0.363 | 0.532 |
| reseller-dominated products | **0.210** | 0.240 | 0.327 |
| products with 13+ months of history | 0.188 | **0.165** | 0.228 |
| intermittent (175 rows, 1.6% of units) | 0.444 | **0.339** | 0.525 |
| ≤ 5 units/month (177 rows, 0.2% of units) | 2.198 | 1.000 | 1.000 |

Known weakness: for products that have nearly stopped selling, v2 forecasts small positive demand. It
matters little for WAPE but could cause small over-orders. These segments were seen on the test set, so
fixing them is left for the next experiment cycle (decided on validation).

**Intervals.** 80% split-conformal intervals, calibrated on validation per volume group, cover **93.7%** of
test actuals: too wide, because the validation window (the online launch) was more volatile than the test
window. This is conservative for inventory (see below), not under-protective as in v1 (45.5%).

---

## 7. Other modules

### Inventory (uses the forecast)

| | Before | After |
|---|---|---|
| Lead time | DaysToManufacture + 14 days for every product | observed: work-order duration (manufactured, median 12 days, with its p90 spread) or vendor lead time (purchased, median 17 days) |
| Safety stock | z·σ·√L | z·√(L·σ² + D²·σ_L²) |
| Backtested service level (target 95.1%) | 82.7% | **98.4%** |
| Recommended orders | $1.05M | $0.70M |
| High-priority actions | 49 | 61 |

Stock levels are a static snapshot, so order and excess values are estimates, not measured savings.

### Churn

| | Documented before | Measured now |
|---|---|---|
| Data end | last order (2014-06-30, inside truncated months) | 2014-04-30, last month complete in both channels |
| Model | logistic regression per type | per type, chosen on an earlier window: **gradient boosting for stores, calibrated recency rule for individuals** |
| AUC all / individuals / stores | 0.789 / 0.766 / 0.947 | **0.764 / 0.746 / 0.912** |
| Simple bar | recency rule 0.29 ("worse than random") | the same rule turned the right way: 0.709 |
| PR-AUC, Brier, precision@0.8 | not computed | 0.791, 0.240 (constant 0.241), **81%** of flagged customers churn |

With the truncated months removed, a learned model on RFM features is *worse* than the recency rule for
individuals (0.681 vs 0.746). The earlier 0.79 was largely an artifact of customers whose orders fell in the
truncated months looking churned. For individuals the earlier validation window could not separate the
estimators (no learnable model there); the tie goes to the simplest estimator, a rule set after the test
window had been seen, so the individuals' test AUC is not a clean holdout estimate. Probabilities for
individuals are poorly calibrated (0.6–0.8 band: 74% predicted, 44% observed): use the ranking, not the
probability.

### Segmentation

Stability (new): refits on 10 random 80% samples reproduce the segments with **ARI 1.00** (min 0.99);
Davies–Bouldin 1.12. Unchanged otherwise.

### Recommendation

Unchanged model; new metrics. Hybrid vs popularity: basket NDCG@5 0.322 vs 0.165, next-purchase NDCG@5
0.212 vs 0.184, **catalogue coverage 67% vs 5%**. The original hit-rates reproduce exactly.

---

## 8. Rejected or not run, and why

| Option | Decision | Reason |
|---|---|---|
| Foundation models (Chronos, TimesFM) in production | rejected | lose to Naive zero-shot; no gain in ensembles beyond what Naive gives |
| Moirai | not run | no Python 3.14 builds of its pinned dependencies |
| N-BEATS / TFT / DeepAR / LSTM | not run | too little data; pretrained models already lost |
| Croston / SBA / TSB | rejected | worst methods here; volume is mostly not intermittent |
| Hierarchy / company features | rejected | hurt through the regime change |
| Matrix factorisation for recommendations | not run | 266 products and 1.5 orders per individual; the hybrid already covers 67% of the catalogue |
| 365-day churn horizon for individuals | not adopted | changes the business definition; with 35 months the only training window predates the online launch |

## 9. Recommended next steps

1. Re-calibrate intervals on a rolling window (validation was unusually volatile) and target 80% coverage.
2. Handle near-dead products (≤ 5 units/month): shrink towards the recent level, decided on validation.
3. Re-test Chronos-2 with covariates (reseller due units) once more history exists.
4. Churn: calibrate individuals' probabilities (isotonic, needs another window) and revisit the horizon.
5. Component demand from finished-good forecasts through the bill of materials.

---

# Second cycle (December 2026)

Same protocol: a rule written down before the run, choices on validation, then one look at the test window. The test
window was already used once in the first cycle (sections 6 and 7), and its interval coverage was known to be too high
before stage 6. Read these test numbers as a confirmation, not as a fresh holdout.

## 10. Stage 6: tighter intervals (adopted)

Every origin is calibrated only on earlier origins whose actuals were known. Winkler score = width plus a penalty for
misses, lower is better.

| Method | Validation coverage | Validation width | Validation Winkler | Test coverage | Test width | Test Winkler |
|---|---:|---:|---:|---:|---:|---:|
| Ratios per volume group, fixed (previous) | 76.4% | 73.9 | 117.4 | 93.8% | 80.7 | 85.1 |
| the same, rolling 6 months | 82.2% | 108.4 | 137.8 | | | |
| the same, rolling 3 months | 81.9% | 99.5 | 142.0 | | | |
| **scaled by √volume, rolling 6 months** | **81.1%** | **62.2** | **112.2** | **85.4%** | **36.6** | **56.5** |
| scaled by √volume, rolling 3 months | 82.8% | 67.7 | 121.7 | | | |

Winkler difference to the previous method: validation −5.2 [−8.4, −1.7], test −28.6 [−35.1, −22.9]. Weak spot: products
above 79 units a month are covered 73% of the time, small ones 92%.

**Effect on inventory.** Safety stock was derived from the interval through a normal distribution. With the tighter
interval that rule gave a service level of 92.3% on validation and 93.5% on test, below the 95.1% target. Errors have a
longer upper tail than a normal distribution, so σ is now set from the 95% quantile of past errors itself: **96.4% on
validation, 95.7% on test**, with a buffer of 49% of the forecast instead of 83%.

## 11. Stage 7: purchase-timing churn for individuals (not adopted)

| Cutoff | Production (recency rule) | Kaplan-Meier repeat curve | BG/NBD |
|---|---:|---:|---:|
| validation 2013-05-05 (AUC) | 0.438 | 0.500 | 0.437 |
| validation 2013-03-21 | 0.448 | 0.500 | 0.429 |
| validation 2013-02-04 | 0.458 | 0.500 | 0.415 |
| **test 2013-11-01** | **0.746** | 0.727 | not scored |

Kaplan-Meier "wins" validation only because it gives everyone the same score there: before the July 2013 online launch
almost nobody had bought twice. On test it is worse (95% CI of the difference [−0.027, −0.009]) with a worse Brier
score (0.275 vs 0.248). The data holds no pre-test period in which individual repeat purchases can be learned.

## 12. Stage 8: recommendations for new products (not adopted)

Hit rate in the top 5 for another product of the basket, on the page of a product without sales history:

| | Launch wave May 2012 (choice, 155 orders) | Launch wave May 2013 (test, 1,126 orders) |
|---|---:|---:|
| Recent bestsellers | 58.1% | **33.3%** |
| Metadata neighbours + popularity | **71.6%** | 30.9% |

A clear gain on the first wave turned into a loss on the second (95% CI [−3.4, −1.6] points). The 2013 wave introduced
new kinds of products and the online launch, so older neighbours were poor stand-ins.

## 13. Stage 9: shared seasonal and hierarchical signals (one adopted)

Validation WAPE, difference to the previous production model (0.283):

| Signal | WAPE | Difference [95% CI] |
|---|---:|---|
| **Online: days in the month** | 0.282 | **−0.0014 [−0.0023, −0.0007]** |
| Reseller: month of year | 0.277 | −0.0065 [−0.0136, +0.0014] |
| Online: mean of last month and top-down | 0.283 | 0.0000 [−0.0011, +0.0011] |
| Online: top-down from the subcategory | 0.284 | +0.0009 [−0.0012, +0.0030] |
| Online: subcategory momentum | 0.299 | +0.0154 [+0.0090, +0.0222] |
| Reseller: reconciled with the subcategory | 0.314 | +0.0303 [+0.0183, +0.0459] |

The day adjustment is small but consistent, and holds on test: 0.1776 → 0.1752, −0.0025 [−0.0047, −0.0003]. The month of
year looks promising but is not significant with fewer than three years of history.
