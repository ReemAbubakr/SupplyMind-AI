# Demand Forecasting Results

Target: next-month units per product. Protocol: walk-forward (retrain every month).
Test months (feature month t): 2024-11-01 → 2025-03-01, 971 product-months.

**Selected model: Ensemble** (chosen on validation WAPE only)

- Test WAPE **0.177** vs Naive **0.206** → **13.9%** lower error
- Test MAE 11.81 units vs Naive 13.72
- 80% prediction interval (split-conformal, calibrated on validation: forecast × 0.29 to × 1.30) covers **84.0%** of test actuals

## All models

| model              | type     |   MAE test |   MAE validation |   WAPE test |   WAPE validation |
|:-------------------|:---------|-----------:|-----------------:|------------:|------------------:|
| Ensemble           | ml       |     11.810 |           10.605 |       0.177 |             0.188 |
| HGB-Poisson-Scaled | ml       |     11.665 |           11.237 |       0.175 |             0.199 |
| HGB-Poisson        | ml       |     13.415 |           11.437 |       0.201 |             0.202 |
| RF-Scaled          | ml       |     10.615 |           13.134 |       0.159 |             0.232 |
| Moving Average 3   | baseline |     15.013 |           15.356 |       0.225 |             0.272 |
| Naive              | baseline |     13.717 |           19.164 |       0.206 |             0.339 |
| Lag-2              | baseline |     19.655 |           21.892 |       0.294 |             0.387 |
| Moving Average 6   | baseline |     16.611 |           24.547 |       0.249 |             0.434 |

## Top 10 features (permutation importance, MAE increase)

| feature               |   importance_mae |
|:----------------------|-----------------:|
| quantity_sold         |           29.988 |
| demand_mean_3_incl    |           16.273 |
| ratio_quantity_sold   |            5.833 |
| orders                |            4.198 |
| demand_mean_6_incl    |            3.020 |
| demand_expanding_mean |            2.789 |
| demand_lag_2          |            2.743 |
| sales                 |            1.626 |
| demand_rolling_std_6  |            0.891 |
| category_code         |            0.695 |

## Next-month forecast (2025-05-01)

188 products, total forecast **12,946 units** (last month actual: 15,539).
