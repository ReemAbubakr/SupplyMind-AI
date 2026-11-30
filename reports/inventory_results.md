# Inventory Optimization Results

Service level z = 1.65 (~95%), ordering cost $50, holding cost 25% of unit cost per year.

- Finished goods evaluated: **186** (209 manufacturing components excluded, plus discontinued/inactive items)
- High-priority actions: **49**
- Recommended purchase/production value: **$1,435,705**
- Excess stock value (overstock + dead + discontinued stock): **$11,194,533** of $20,092,679 total stock value
- Agreement with AdventureWorks' own reorder decision (order / don't order) on active finished goods: 80%

## Status summary

| status        |   products |   stock_units |   order_units |   order_value |   excess_value |
|:--------------|-----------:|--------------:|--------------:|--------------:|---------------:|
| Component     |        209 |       258,156 |             0 |             0 |              0 |
| Healthy       |         81 |        18,630 |             0 |             0 |              0 |
| Discontinued  |         79 |        26,053 |             0 |             0 |      8,442,979 |
| Stockout Risk |         49 |         1,224 |         12746 |       920,461 |              0 |
| Overstock     |         35 |        25,659 |             0 |             0 |      2,676,617 |
| Reorder       |         18 |         3,713 |          5009 |       515,244 |              0 |
| Inactive      |         14 |             0 |             0 |             0 |              0 |
| Dead Stock    |          3 |         2,539 |             0 |             0 |         74,936 |

## Top orders

|   productid | name                           | status        | priority   |   current_stock |   forecast_demand |   reorder_point |   recommended_order |   order_value |
|------------:|:-------------------------------|:--------------|:-----------|----------------:|------------------:|----------------:|--------------------:|--------------:|
|         889 | HL Touring Frame - Yellow, 54  | Stockout Risk | High       |               0 |                80 |              77 |                 103 |        61,980 |
|         892 | HL Touring Frame - Blue, 54    | Stockout Risk | High       |               0 |                79 |              77 |                 103 |        61,980 |
|         885 | HL Touring Frame - Yellow, 60  | Stockout Risk | High       |               0 |                65 |              63 |                  86 |        51,750 |
|         893 | HL Touring Frame - Blue, 60    | Stockout Risk | High       |               0 |                57 |              56 |                  78 |        46,936 |
|         838 | HL Road Frame - Black, 44      | Stockout Risk | High       |               0 |                38 |              37 |                  52 |        45,169 |
|         742 | HL Mountain Frame - Silver, 46 | Stockout Risk | High       |               0 |                40 |              39 |                  56 |        41,843 |
|         743 | HL Mountain Frame - Black, 42  | Stockout Risk | High       |               0 |                39 |              39 |                  55 |        40,647 |
|         718 | HL Road Frame - Red, 44        | Stockout Risk | High       |               0 |                28 |              29 |                  42 |        36,483 |
|         891 | HL Touring Frame - Blue, 50    | Stockout Risk | High       |               0 |                41 |              41 |                  60 |        36,105 |
|         717 | HL Road Frame - Red, 62        | Stockout Risk | High       |               0 |                28 |              28 |                  41 |        35,614 |

## Largest excess stock

|   productid | name                           | status       |   current_stock |   forecast_demand |   excess_units |   excess_value |
|------------:|:-------------------------------|:-------------|----------------:|------------------:|---------------:|---------------:|
|         747 | HL Mountain Frame - Black, 38  | Overstock    |             834 |                23 |            796 |        588,277 |
|         748 | HL Mountain Frame - Silver, 38 | Overstock    |             738 |                42 |            677 |        505,855 |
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
