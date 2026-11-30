# Demand Forecasting Results

Target: next-month units per product. Protocol: walk-forward (retrain every month), training rows recency-weighted (half-life 12 months).
Test months (feature month t): 2013-12-01 → 2014-04-01, 960 product-months.

**Selected model: HGB-Poisson-Scaled** (chosen on validation WAPE only)

- Test WAPE **0.616** vs Naive **0.936** → **34.1%** lower error
- Test MAE 38.22 units vs Naive 58.01
- 80% prediction interval (split-conformal, calibrated on validation separately for 2 recent-volume group(s): x0.40-x1.70; x0.75-x1.26) covers **45.5%** of test actuals

## All models

| model              | type     |   MAE test |   MAE validation |   WAPE test |   WAPE validation |
|:-------------------|:---------|-----------:|-----------------:|------------:|------------------:|
| HGB-Poisson-Scaled | ml       |     38.218 |            9.143 |       0.616 |             0.160 |
| Ensemble           | ml       |     38.139 |            9.212 |       0.615 |             0.161 |
| HGB-Poisson        | ml       |     41.487 |           10.757 |       0.669 |             0.188 |
| RF-Scaled          | ml       |     34.374 |           10.976 |       0.554 |             0.192 |
| Naive              | baseline |     58.015 |           12.855 |       0.936 |             0.225 |
| Moving Average 3   | baseline |     36.580 |           14.031 |       0.590 |             0.246 |
| Lag-2              | baseline |     30.224 |           21.734 |       0.487 |             0.381 |
| Moving Average 6   | baseline |     36.720 |           22.356 |       0.592 |             0.392 |

## Top 10 features (permutation importance, MAE increase)

| feature               |   importance_mae |
|:----------------------|-----------------:|
| demand_lag_1          |           20.029 |
| demand_mean_6_incl    |            8.964 |
| quantity_sold         |            6.616 |
| demand_rolling_mean_3 |            4.611 |
| demand_mean_3_incl    |            4.522 |
| ratio_demand_lag_1    |            4.482 |
| demand_trend_3        |            4.270 |
| demand_expanding_mean |            3.074 |
| daystomanufacture     |            2.662 |
| log_listprice         |            2.547 |

## Next-month forecast (2014-06-01)

183 products, total forecast **21,030 units** (last month actual: 15,884).
