# Customer Segmentation Results

K-Means on 7 behavioural features (log_recency_days, log_frequency, log_monetary, log_avg_order_value, distinct_categories, online_ratio, is_store), 19,119 customers.

- k = **5** (silhouette 0.347; best silhouette was k=3). k is fixed in config for interpretability: fewer clusters merge one-time and repeat bike buyers.
- Hierarchical (Ward) on a 5,000-customer sample: silhouette 0.359 vs K-Means 0.354; agreement (ARI) 0.85. K-Means is kept: it scales to all customers and assigns new customers directly.
- Stability: refitting on 10 random 80% samples reproduces the segments with ARI 1.00 on average (min 0.99); Davies-Bouldin index 1.12 (lower = more separated).

## Segments

| segment               |   customers |   median_recency_days |   avg_frequency |   median_monetary | revenue_share   | store_share   |   avg_churn_risk | recommended_action                                           |
|:----------------------|------------:|----------------------:|----------------:|------------------:|:----------------|:--------------|-----------------:|:-------------------------------------------------------------|
| Reseller Accounts     |         635 |                 92.00 |            5.99 |         45,502.97 | 73.3%           | 100.0%        |             0.28 | Account management, volume pricing, reorder reminders.       |
| Loyal High-Value      |        5132 |                160.00 |            2.34 |          4,416.03 | 20.4%           | 0.0%          |             0.62 | VIP programme, early access to new bikes, accessory bundles. |
| One-Time Big Spenders |        4110 |                203.00 |            1.00 |          1,228.83 | 5.8%            | 0.0%          |             0.54 | Cross-sell accessories and clothing that match their bike.   |
| Occasional Low-Value  |        6951 |                210.00 |            1.12 |             42.28 | 0.3%            | 0.0%          |             0.61 | Low-cost automated promotions only.                          |
| New Low-Value         |        2291 |                 39.00 |            1.63 |             69.97 | 0.2%            | 0.0%          |             0.33 | Onboarding emails; nudge towards a second, larger purchase.  |

## Choosing k

|   k |   silhouette |   inertia |
|----:|-------------:|----------:|
|   3 |        0.421 |    48,296 |
|   4 |        0.395 |    40,023 |
|   5 |        0.347 |    34,319 |
|   6 |        0.358 |    30,822 |
|   7 |        0.355 |    27,666 |
|   8 |        0.358 |    25,467 |

## Churn risk

Probability of no order in the next 180 days (one model per customer type, chosen on a validation window). Out-of-time check: trained 360 days before the last order, scored 180 days before it, compared with who really ordered afterwards (10,922 customers). AUC: 0.5 = random, 1.0 = perfect ranking.

Data cut at 2014-04-30 (last month complete in both channels). Estimator chosen on an earlier window (fit 540 days before the end, scored 360 days before): **{'Individual': 'rule', 'Store': 'gbm'}** (validation AUC {'Individual': {'rule': 0.4376, 'logistic': 0.4376, 'gbm': 0.4376}, 'Store': {'rule': 0.7227, 'logistic': 0.7353, 'gbm': 0.7584}}).

| customers   |   churn rate |   AUC model |   PR-AUC model |   Brier model |   Brier constant |   precision @0.8 |   recall @0.8 |   AUC rule |   AUC rule inverted |
|:------------|-------------:|------------:|---------------:|--------------:|-----------------:|-----------------:|--------------:|-----------:|--------------------:|
| all         |        0.592 |       0.764 |          0.791 |         0.240 |            0.241 |            0.812 |         0.635 |      0.291 |               0.709 |
| individual  |        0.612 |       0.746 |          0.788 |         0.248 |            0.237 |            0.810 |         0.641 |      0.254 |               0.746 |
| store       |        0.267 |       0.912 |          0.830 |         0.116 |            0.196 |            0.924 |         0.435 |      0.930 |               0.070 |

The recency rule ranks individuals backwards (AUC < 0.5): recent one-time buyers churn more than older repeat buyers. The fair simple bar is the inverted rule.

Validation could not separate the estimators for: Individual (no learnable model in the earlier window, so every candidate fell back to the raw rule). The tie goes to the simplest estimator; that tie-break was set after the test window had been seen, so the test score for these customers is not a clean holdout estimate.

Calibration (test window, all customers):

| bin           |   customers |   predicted |   observed |
|:--------------|------------:|------------:|-----------:|
| (-0.001, 0.2] |         203 |       0.141 |      0.030 |
| (0.2, 0.4]    |         177 |       0.277 |      0.062 |
| (0.4, 0.6]    |         123 |       0.494 |      0.382 |
| (0.6, 0.8]    |        5564 |       0.741 |      0.442 |
| (0.8, 1.0]    |        4855 |       0.812 |      0.812 |

> Horizon 180 days for both types. Individuals' median gap to a second order is about a year, so for them the label mostly means 'no purchase in the next 6 months', not lost for good.
