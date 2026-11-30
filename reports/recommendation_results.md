# Product Recommendation Results

Trained on 26,063 orders, evaluated on the last 90 days (5,402 orders).

**Method: Hybrid (item-item CF blended with popularity)**, weight tuned on the 90 days before the holdout (basket w=0.5, customer w=0.1).

- Product page (basket completion) hit@5: **42.1%** vs popularity 25.8%
- Customer next purchase hit@5: **51.7%** vs popularity 51.6%

| method            |   basket_hit@5 |   next_purchase_hit@5 |   basket_tasks |   next_purchase_customers |
|:------------------|---------------:|----------------------:|---------------:|--------------------------:|
| Popularity        |          0.258 |                 0.516 |           4374 |                      2240 |
| Association Rules |          0.378 |                 0.267 |           4374 |                      2240 |
| Item-Item CF      |          0.387 |                 0.176 |           4374 |                      2240 |
| Hybrid            |          0.421 |                 0.517 |           4374 |                      2240 |

- 20,086 association rules (pairs bought together in ≥10 orders with lift > 1)
- Recommendations for 171 products and 19,119 customers (only currently-selling products are suggested)

## Strongest product associations (≥50 shared orders)

| product_name                   | recommended_name              |   orders_together |   confidence |   lift |
|:-------------------------------|:------------------------------|------------------:|-------------:|-------:|
| Men's Bib-Shorts, M            | Sport-100 Helmet, Blue        |               328 |         0.93 |   9.46 |
| Women's Tights, S              | AWC Logo Cap                  |               388 |         0.92 |   8.55 |
| Road Bottle Cage               | Water Bottle - 30 oz.         |              1521 |         0.89 |   5.96 |
| ML Mountain Seat/Saddle        | LL Mountain Frame - Black, 44 |               120 |         0.87 | 120.53 |
| Touring Tire                   | Touring Tire Tube             |               808 |         0.86 |  18.27 |
| Full-Finger Gloves, M          | Full-Finger Gloves, L         |               307 |         0.86 |  73.92 |
| LL Bottom Bracket              | LL Crankset                   |               128 |         0.85 | 152.56 |
| HL Mountain Seat/Saddle        | ML Mountain Handlebars        |               189 |         0.85 |  52.84 |
| LL Mountain Frame - Silver, 42 | LL Mountain Frame - Black, 44 |               190 |         0.85 | 117.57 |
| LL Mountain Pedal              | ML Mountain Handlebars        |               165 |         0.85 |  52.51 |
