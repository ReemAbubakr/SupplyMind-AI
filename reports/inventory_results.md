# Inventory Optimization Results

Service level z = 1.65 (~95%), ordering cost $50, holding cost 25% of unit cost per year.

- Finished goods evaluated: **186** (209 manufacturing components excluded, plus discontinued/inactive items)
- High-priority actions: **50**
- Recommended purchase/production value: **$827,407**
- Excess stock value (overstock + dead + discontinued stock): **$11,883,766** of $20,092,679 total stock value
- Agreement with AdventureWorks' own reorder decision (order / don't order) on active finished goods: 92%

## Status summary

| status        |   products |   stock_units |   order_units |   order_value |   excess_value |
|:--------------|-----------:|--------------:|--------------:|--------------:|---------------:|
| Component     |        209 |       258,156 |             0 |             0 |              0 |
| Discontinued  |         79 |        26,053 |             0 |             0 |      8,442,979 |
| Healthy       |         75 |        14,983 |             0 |             0 |              0 |
| Stockout Risk |         50 |           180 |          4848 |       783,956 |              0 |
| Overstock     |         49 |        32,227 |             0 |             0 |      3,365,850 |
| Inactive      |         14 |             0 |             0 |             0 |              0 |
| Reorder       |          9 |         1,836 |          5678 |        43,450 |              0 |
| Dead Stock    |          3 |         2,539 |             0 |             0 |         74,936 |

## Top orders

|   productid | name                           | status        | priority   |   current_stock |   forecast_demand |   reorder_point |   recommended_order |   order_value |
|------------:|:-------------------------------|:--------------|:-----------|----------------:|------------------:|----------------:|--------------------:|--------------:|
|         743 | HL Mountain Frame - Black, 42  | Stockout Risk | High       |               0 |                42 |              41 |                  58 |        42,864 |
|         885 | HL Touring Frame - Yellow, 60  | Stockout Risk | High       |               0 |                45 |              45 |                  64 |        38,512 |
|         892 | HL Touring Frame - Blue, 54    | Stockout Risk | High       |               0 |                44 |              43 |                  62 |        37,308 |
|         742 | HL Mountain Frame - Silver, 46 | Stockout Risk | High       |               0 |                33 |              33 |                  48 |        35,866 |
|         893 | HL Touring Frame - Blue, 60    | Stockout Risk | High       |               0 |                39 |              39 |                  57 |        34,299 |
|         889 | HL Touring Frame - Yellow, 54  | Stockout Risk | High       |               0 |                38 |              37 |                  55 |        33,096 |
|         838 | HL Road Frame - Black, 44      | Stockout Risk | High       |               0 |                25 |              25 |                  37 |        32,139 |
|         717 | HL Road Frame - Red, 62        | Stockout Risk | High       |               0 |                24 |              24 |                  36 |        31,271 |
|         718 | HL Road Frame - Red, 44        | Stockout Risk | High       |               0 |                24 |              24 |                  36 |        31,271 |
|         739 | HL Mountain Frame - Silver, 42 | Stockout Risk | High       |               0 |                21 |              22 |                  34 |        25,405 |

## Largest excess stock

|   productid | name                           | status       |   current_stock |   forecast_demand |   excess_units |   excess_value |
|------------:|:-------------------------------|:-------------|----------------:|------------------:|---------------:|---------------:|
|         747 | HL Mountain Frame - Black, 38  | Overstock    |             834 |                34 |            784 |        579,408 |
|         748 | HL Mountain Frame - Silver, 38 | Overstock    |             738 |                27 |            696 |        520,051 |
|         750 | Road-150 Red, 44               | Discontinued |             223 |                 0 |            223 |        484,199 |
|         776 | Mountain-100 Black, 42         | Discontinued |             194 |                 0 |            194 |        368,230 |
|         753 | Road-150 Red, 56               | Discontinued |             163 |                 0 |            163 |        353,921 |
|         774 | Mountain-100 Silver, 48        | Discontinued |             164 |                 0 |            164 |        313,593 |
|         751 | Road-150 Red, 48               | Discontinued |             140 |                 0 |            140 |        303,981 |
|         773 | Mountain-100 Silver, 44        | Discontinued |             158 |                 0 |            158 |        302,120 |
|         792 | Road-250 Red, 58               | Overstock    |             227 |                25 |            190 |        295,440 |
|         775 | Mountain-100 Black, 38         | Discontinued |             155 |                 0 |            155 |        294,205 |

> Note: AdventureWorks' ProductInventory is a static snapshot that is not updated by the
> sales history, so absolute stock levels are illustrative. The logic is what carries over to real data.
