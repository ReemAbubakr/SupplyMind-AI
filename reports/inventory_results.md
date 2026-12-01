# Inventory Optimization Results

Service level z = 1.65 (~95%), ordering cost $50, holding cost 25% of unit cost per year.

- Finished goods evaluated: **186** (209 manufacturing components excluded, plus discontinued/inactive items)
- High-priority actions: **61**
- Recommended purchase/production value: **$702,323**
- Excess stock value (overstock + dead + discontinued stock): **$12,394,373** of $20,092,679 total stock value
- Agreement with AdventureWorks' own reorder decision (order / don't order) on active finished goods: 89%
- Safety-stock backtest on 1,175 held-out product-months: forecast + safety buffer covered actual demand **98.4%** of the time (target 95.1%; smaller products 97.1%, larger 99.7%)

## Status summary

| status        |   products |   stock_units |   order_units |   order_value |   excess_value |
|:--------------|-----------:|--------------:|--------------:|--------------:|---------------:|
| Component     |        209 |       258,156 |             0 |             0 |              0 |
| Discontinued  |         79 |        26,053 |             0 |             0 |      8,442,979 |
| Overstock     |         60 |        33,690 |             0 |             0 |      3,876,458 |
| Healthy       |         58 |        11,972 |             0 |             0 |              0 |
| Stockout Risk |         57 |         1,620 |         13715 |       639,999 |              0 |
| Inactive      |         14 |             0 |             0 |             0 |              0 |
| Reorder       |          8 |         1,944 |          3444 |        62,324 |              0 |
| Dead Stock    |          3 |         2,539 |             0 |             0 |         74,936 |

## Top orders

|   productid | name                            | status        | priority   |   current_stock |   forecast_demand |   reorder_point |   recommended_order |   order_value |
|------------:|:--------------------------------|:--------------|:-----------|----------------:|------------------:|----------------:|--------------------:|--------------:|
|         717 | HL Road Frame - Red, 62         | Stockout Risk | High       |               0 |                17 |              27 |                  37 |        32,139 |
|         718 | HL Road Frame - Red, 44         | Stockout Risk | High       |               0 |                16 |              26 |                  36 |        31,271 |
|         838 | HL Road Frame - Black, 44       | Stockout Risk | High       |               0 |                16 |              26 |                  36 |        31,271 |
|         739 | HL Mountain Frame - Silver, 42  | Stockout Risk | High       |               0 |                17 |              27 |                  38 |        28,394 |
|         742 | HL Mountain Frame - Silver, 46  | Stockout Risk | High       |               0 |                16 |              26 |                  37 |        27,646 |
|         876 | Hitch Rack - 4-Bike             | Stockout Risk | High       |               0 |               184 |             443 |                 584 |        26,210 |
|         743 | HL Mountain Frame - Black, 42   | Stockout Risk | High       |               0 |                25 |              21 |                  34 |        25,127 |
|         892 | HL Touring Frame - Blue, 54     | Stockout Risk | High       |               0 |                23 |              19 |                  33 |        19,858 |
|         884 | Short-Sleeve Classic Jersey, XL | Stockout Risk | High       |              72 |               218 |             379 |                 466 |        19,373 |
|         883 | Short-Sleeve Classic Jersey, L  | Stockout Risk | High       |              36 |               198 |             346 |                 462 |        19,206 |

## Largest excess stock

|   productid | name                           | status       |   current_stock |   forecast_demand |   excess_units |   excess_value |
|------------:|:-------------------------------|:-------------|----------------:|------------------:|---------------:|---------------:|
|         747 | HL Mountain Frame - Black, 38  | Overstock    |             834 |                16 |            790 |        583,842 |
|         748 | HL Mountain Frame - Silver, 38 | Overstock    |             738 |                31 |            684 |        511,085 |
|         750 | Road-150 Red, 44               | Discontinued |             223 |                 0 |            223 |        484,199 |
|         776 | Mountain-100 Black, 42         | Discontinued |             194 |                 0 |            194 |        368,230 |
|         753 | Road-150 Red, 56               | Discontinued |             163 |                 0 |            163 |        353,921 |
|         774 | Mountain-100 Silver, 48        | Discontinued |             164 |                 0 |            164 |        313,593 |
|         792 | Road-250 Red, 58               | Overstock    |             227 |                17 |            198 |        307,880 |
|         751 | Road-150 Red, 48               | Discontinued |             140 |                 0 |            140 |        303,981 |
|         773 | Mountain-100 Silver, 44        | Discontinued |             158 |                 0 |            158 |        302,120 |
|         775 | Mountain-100 Black, 38         | Discontinued |             155 |                 0 |            155 |        294,205 |

> Note: AdventureWorks' ProductInventory is a static snapshot that is not updated by the
> sales history, so absolute stock levels are illustrative. The logic is what carries over to real data.
