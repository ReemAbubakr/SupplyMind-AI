# Inventory Optimization Results

Service level z = 1.65 (~95%), ordering cost $50, holding cost 25% of unit cost per year.

- Finished goods evaluated: **186** (209 manufacturing components excluded, plus discontinued/inactive items)
- High-priority actions: **49**
- Recommended purchase/production value: **$1,050,138**
- Excess stock value (overstock + dead + discontinued stock): **$11,171,811** of $20,092,679 total stock value
- Agreement with AdventureWorks' own reorder decision (order / don't order) on active finished goods: 87%
- Safety-stock backtest on 960 held-out product-months: forecast + safety buffer covered actual demand **82.7%** of the time (target 95.1%; smaller products 81.0%, larger 84.4%)

## Status summary

| status        |   products |   stock_units |   order_units |   order_value |   excess_value |
|:--------------|-----------:|--------------:|--------------:|--------------:|---------------:|
| Component     |        209 |       258,156 |             0 |             0 |              0 |
| Healthy       |         92 |        20,781 |             0 |             0 |              0 |
| Discontinued  |         79 |        26,053 |             0 |             0 |      8,442,979 |
| Stockout Risk |         42 |           144 |          5574 |       924,372 |              0 |
| Overstock     |         35 |        25,659 |             0 |             0 |      2,653,895 |
| Inactive      |         14 |             0 |             0 |             0 |              0 |
| Reorder       |         14 |         2,642 |          8678 |       125,766 |              0 |
| Dead Stock    |          3 |         2,539 |             0 |             0 |         74,936 |

## Top orders

|   productid | name                           | status        | priority   |   current_stock |   forecast_demand |   reorder_point |   recommended_order |   order_value |
|------------:|:-------------------------------|:--------------|:-----------|----------------:|------------------:|----------------:|--------------------:|--------------:|
|         889 | HL Touring Frame - Yellow, 54  | Stockout Risk | High       |               0 |                80 |              88 |                 114 |        68,599 |
|         892 | HL Touring Frame - Blue, 54    | Stockout Risk | High       |               0 |                79 |              88 |                 114 |        68,599 |
|         885 | HL Touring Frame - Yellow, 60  | Stockout Risk | High       |               0 |                65 |              71 |                  94 |        56,564 |
|         893 | HL Touring Frame - Blue, 60    | Stockout Risk | High       |               0 |                57 |              64 |                  86 |        51,750 |
|         838 | HL Road Frame - Black, 44      | Stockout Risk | High       |               0 |                38 |              43 |                  58 |        50,381 |
|         742 | HL Mountain Frame - Silver, 46 | Stockout Risk | High       |               0 |                40 |              45 |                  62 |        46,326 |
|         743 | HL Mountain Frame - Black, 42  | Stockout Risk | High       |               0 |                39 |              44 |                  60 |        44,342 |
|         718 | HL Road Frame - Red, 44        | Stockout Risk | High       |               0 |                28 |              33 |                  46 |        39,957 |
|         891 | HL Touring Frame - Blue, 50    | Stockout Risk | High       |               0 |                41 |              46 |                  65 |        39,113 |
|         717 | HL Road Frame - Red, 62        | Stockout Risk | High       |               0 |                28 |              32 |                  45 |        39,089 |

## Largest excess stock

|   productid | name                           | status       |   current_stock |   forecast_demand |   excess_units |   excess_value |
|------------:|:-------------------------------|:-------------|----------------:|------------------:|---------------:|---------------:|
|         747 | HL Mountain Frame - Black, 38  | Overstock    |             834 |                23 |            793 |        586,060 |
|         748 | HL Mountain Frame - Silver, 38 | Overstock    |             738 |                42 |            671 |        501,371 |
|         750 | Road-150 Red, 44               | Discontinued |             223 |                 0 |            223 |        484,199 |
|         776 | Mountain-100 Black, 42         | Discontinued |             194 |                 0 |            194 |        368,230 |
|         753 | Road-150 Red, 56               | Discontinued |             163 |                 0 |            163 |        353,921 |
|         774 | Mountain-100 Silver, 48        | Discontinued |             164 |                 0 |            164 |        313,593 |
|         751 | Road-150 Red, 48               | Discontinued |             140 |                 0 |            140 |        303,981 |
|         773 | Mountain-100 Silver, 44        | Discontinued |             158 |                 0 |            158 |        302,120 |
|         775 | Mountain-100 Black, 38         | Discontinued |             155 |                 0 |            155 |        294,205 |
|         772 | Mountain-100 Silver, 42        | Discontinued |             153 |                 0 |            153 |        292,560 |

> Note: AdventureWorks' ProductInventory is a static snapshot that is not updated by the
> sales history, so absolute stock levels are illustrative. The logic is what carries over to real data.
