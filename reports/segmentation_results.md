# Customer Segmentation Results

K-Means on 7 behavioural features (log_recency_days, log_frequency, log_monetary, log_avg_order_value, distinct_categories, online_ratio, is_store), 19,119 customers.

- k = **5** (silhouette 0.347; best silhouette was k=3). k is fixed in config for interpretability: fewer clusters merge one-time and repeat bike buyers.
- Hierarchical (Ward) on a 5,000-customer sample: silhouette 0.359 vs K-Means 0.354; agreement (ARI) 0.85. K-Means is kept: it scales to all customers and assigns new customers directly.

## Segments

| segment               |   customers |   median_recency_days |   avg_frequency |   median_monetary | revenue_share   | store_share   |   avg_churn_risk | recommended_action                                           |
|:----------------------|------------:|----------------------:|----------------:|------------------:|:----------------|:--------------|-----------------:|:-------------------------------------------------------------|
| Reseller Accounts     |         635 |                 92.00 |            5.99 |         45,502.97 | 73.3%           | 100.0%        |             0.44 | Account management, volume pricing, reorder reminders.       |
| Loyal High-Value      |        5132 |                160.00 |            2.34 |          4,416.03 | 20.4%           | 0.0%          |             0.68 | VIP programme, early access to new bikes, accessory bundles. |
| One-Time Big Spenders |        4110 |                203.00 |            1.00 |          1,228.83 | 5.8%            | 0.0%          |             0.74 | Cross-sell accessories and clothing that match their bike.   |
| Occasional Low-Value  |        6951 |                210.00 |            1.12 |             42.28 | 0.3%            | 0.0%          |             0.73 | Low-cost automated promotions only.                          |
| New Low-Value         |        2291 |                 39.00 |            1.63 |             69.97 | 0.2%            | 0.0%          |             0.85 | Onboarding emails; nudge towards a second, larger purchase.  |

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

Probability of no order in the next 180 days (logistic regression per customer type). Out-of-time check: trained 360 days before the last order, scored 180 days before it, compared with who really ordered afterwards (13,134 customers). AUC: 0.5 = random, 1.0 = perfect ranking.

| customers   |   AUC model |   AUC recency rule |
|:------------|------------:|-------------------:|
| all         |       0.789 |              0.290 |
| individual  |       0.766 |              0.255 |
| store       |       0.947 |              0.923 |
