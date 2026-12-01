# Product Recommendation Results

Trained on 26,063 orders, evaluated on the last 90 days (5,402 orders).

**Method: Hybrid (item-item CF blended with popularity)**, weight tuned on the 90 days before the holdout (basket w=0.5, customer w=0.3). Popularity in the blend is recency-weighted (half-life 30 days) and, for customers, by customer type; resellers get products they bought before first (on).

- Product page (basket completion) hit@5: **42.8%** vs popularity 25.8%
- Customer next purchase hit@5: **55.2%** vs popularity 51.6%
- Customer next purchase, new products only: 50.3% vs popularity 51.1% (re-orders excluded)

| method            |   basket_hit@5 |   next_purchase_hit@5 |   next_purchase_new_hit@5 |   basket_tasks |   next_purchase_customers |
|:------------------|---------------:|----------------------:|--------------------------:|---------------:|--------------------------:|
| Popularity        |          0.258 |                 0.516 |                     0.511 |           4374 |                      2240 |
| Association Rules |          0.378 |                 0.266 |                     0.234 |           4374 |                      2240 |
| Item-Item CF      |          0.387 |                 0.176 |                     0.148 |           4374 |                      2240 |
| Hybrid            |          0.428 |                 0.552 |                     0.503 |           4374 |                      2240 |

### Ranking quality, coverage and diversity

NDCG@n weights hits by rank; precision / recall @n on the customer's later purchases; coverage = share of recommendable products that appear in any list; diversity = distinct subcategories per list.

| method            |   basket_ndcg@5 |   next_precision@5 |   next_recall@5 |   next_ndcg@5 |   catalog_coverage |   intra_list_diversity |
|:------------------|----------------:|-------------------:|----------------:|--------------:|-------------------:|-----------------------:|
| Popularity        |           0.165 |              0.129 |           0.201 |         0.184 |              0.049 |                  0.737 |
| Association Rules |           0.293 |              0.080 |           0.099 |         0.107 |              0.602 |                  0.599 |
| Item-Item CF      |           0.309 |              0.056 |           0.069 |         0.076 |              0.665 |                  0.641 |
| Hybrid            |           0.322 |              0.158 |           0.217 |         0.212 |              0.669 |                  0.688 |

- 20,086 association rules (pairs bought together in ≥10 orders with lift > 1)
- Recommendations for 171 products and 19,119 customers (only currently-selling products are suggested; 2,924 customer suggestions are "Buy again")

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
