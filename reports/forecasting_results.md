# Demand Forecasting Results (v2)

Target: next-month units per product. Representation: **rebucketed** (reseller batches dated the 1st count in the month they close; see docs/Database_Analysis.md).
Rolling origins, model retrained at every origin. Validation origins 2013-04-01 → 2013-09-01 (all choices); test origins 2013-10-01 → 2014-03-01 (1,175 product-months, reporting only).

**Selected model: LightGBM reseller + last-month online** (lowest validation WAPE). Best simple baseline on validation: **Naive**.

- Test WAPE **0.175** vs best baseline (Naive) 0.256 → **31.6%** lower error (difference -0.081, 95% CI [-0.103, -0.063], product bootstrap)
- vs v1 production model (v1 HGB-Poisson-Scaled) 0.202: difference -0.027, 95% CI [-0.041, -0.014]
- vs Naive 0.256: 31.6% lower error
- Bias -1.7% (positive = over-forecast)
- 80% interval (rolling split-conformal, scaled by volume, recalibrated on the latest 6 months) covers **85.4%** of test actuals, mean width 37 units

## All models

| model                                 | type     |   WAPE validation |   WAPE test |   MAE test |   bias test |
|:--------------------------------------|:---------|------------------:|------------:|-----------:|------------:|
| LightGBM reseller + last-month online | ml       |             0.282 |       0.175 |     11.124 |      -0.017 |
| v1 HGB-Poisson                        | legacy   |             0.362 |       0.232 |     14.761 |      -0.011 |
| Naive                                 | baseline |             0.364 |       0.256 |     16.257 |      -0.008 |
| Moving Average 3                      | baseline |             0.392 |       0.257 |     16.311 |      -0.015 |
| v1 HGB-Poisson-Scaled                 | legacy   |             0.396 |       0.202 |     12.833 |       0.015 |
| Moving Average 6                      | baseline |             0.451 |       0.301 |     19.145 |       0.057 |
| Seasonal-3                            | baseline |             0.481 |       0.311 |     19.746 |      -0.018 |

## Test error by segment (WAPE)

history = months since first sale at the origin; channel = share of the product's units sold to resellers so far; demand class = Syntetos-Boylan on history so far; volume = 6-month mean units.

| segment      | value        |   LightGBM reseller + last-month online |   Naive |   v1 HGB-Poisson-Scaled |    rows |     units |
|:-------------|:-------------|----------------------------------------:|--------:|------------------------:|--------:|----------:|
| category     | Accessories  |                                   0.120 |   0.139 |                   0.150 | 132.000 | 25535.000 |
| category     | Bikes        |                                   0.168 |   0.298 |                   0.207 | 389.000 | 20982.000 |
| category     | Clothing     |                                   0.193 |   0.228 |                   0.185 | 159.000 | 18628.000 |
| category     | Components   |                                   0.305 |   0.532 |                   0.363 | 495.000 |  9476.000 |
| channel      | mixed        |                                   0.131 |   0.171 |                   0.118 | 155.000 | 19457.000 |
| channel      | online       |                                   0.111 |   0.129 |                   0.201 | 103.000 | 11500.000 |
| channel      | reseller     |                                   0.211 |   0.327 |                   0.240 | 917.000 | 43664.000 |
| demand_class | erratic      |                                   0.149 |   0.152 |                   0.105 |  39.000 |  5818.000 |
| demand_class | intermittent |                                   0.444 |   0.525 |                   0.339 | 175.000 |  1219.000 |
| demand_class | lumpy        |                                   0.781 |   0.554 |                   0.490 |  65.000 |   195.000 |
| demand_class | smooth       |                                   0.171 |   0.259 |                   0.207 | 896.000 | 67389.000 |
| history      | 13+ m        |                                   0.189 |   0.228 |                   0.165 | 371.000 | 21901.000 |
| history      | 3-6 m        |                                   0.187 |   0.385 |                   0.335 | 272.000 | 14706.000 |
| history      | 7-12 m       |                                   0.163 |   0.222 |                   0.172 | 532.000 | 38014.000 |
| volume       | 20-60        |                                   0.222 |   0.410 |                   0.275 | 466.000 | 15708.000 |
| volume       | 5-20         |                                   0.378 |   0.463 |                   0.327 | 131.000 |  1621.000 |
| volume       | <=5          |                                   2.198 |   1.000 |                   1.000 | 177.000 |   179.000 |
| volume       | >60          |                                   0.150 |   0.205 |                   0.176 | 401.000 | 57113.000 |

## Top 10 features of the reseller model (share of LightGBM gain)

| feature      |   reseller |   importance_mae |
|:-------------|-----------:|-----------------:|
| r_lag0       |      0.533 |            0.533 |
| rc_lag0      |      0.130 |            0.130 |
| r_cycle_mean |      0.086 |            0.086 |
| ewm          |      0.055 |            0.055 |
| t_phase      |      0.031 |            0.031 |
| mean12       |      0.028 |            0.028 |
| mean3        |      0.020 |            0.020 |
| lag0         |      0.014 |            0.014 |
| std6         |      0.013 |            0.013 |
| rc_due       |      0.010 |            0.010 |

## Next-month forecast (2014-05-01)

183 products (0 with less than 7 months of history, which v1 could not forecast), total **11,810 units** (resellers 6,338, online 5,471; last complete month actual 15,559).
