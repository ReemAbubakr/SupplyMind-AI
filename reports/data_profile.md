# Data Profile

## customers

Rows: **19,820** · Columns: **5** · Duplicate rows: **0**

| column        | dtype   |   nulls |   null_% |   distinct |   min |   max |
|:--------------|:--------|--------:|---------:|-----------:|------:|------:|
| customerid    | int64   |       0 |      0   |      19820 |     1 | 30118 |
| personid      | float64 |     701 |      3.5 |      19119 |   291 | 20777 |
| storeid       | float64 |   18484 |     93.3 |        701 |   292 |  2051 |
| territoryid   | int64   |       0 |      0   |         10 |     1 |    10 |
| customer_type | str     |       0 |      0   |          2 |       |       |

## inventory

Rows: **1,069** · Columns: **6** · Duplicate rows: **0**

| column        | dtype   |   nulls |   null_% |   distinct |   min |   max |
|:--------------|:--------|--------:|---------:|-----------:|------:|------:|
| productid     | int64   |       0 |      0   |        432 |     1 |   999 |
| locationid    | int64   |       0 |      0   |         14 |     1 |    60 |
| location_name | str     |       0 |      0   |         14 |       |       |
| shelf         | str     |     290 |     27.1 |         20 |       |       |
| bin           | int64   |       0 |      0   |         62 |     0 |    61 |
| quantity      | int64   |       0 |      0   |        343 |     0 |   924 |

## lead_times

Rows: **503** · Columns: **8** · Duplicate rows: **0**

| column              | dtype   |   nulls |   null_% |   distinct |   min |   max |
|:--------------------|:--------|--------:|---------:|-----------:|------:|------:|
| productid           | int64   |       0 |      0   |        503 |     1 |   999 |
| makeflag            | bool    |       0 |      0   |          2 |     0 |     1 |
| production_days_p50 | float64 |     265 |     52.7 |          7 |    10 |    16 |
| production_days_p90 | float64 |     265 |     52.7 |         34 |    10 |    30 |
| late_share          | float64 |     265 |     52.7 |        128 |     0 |     1 |
| work_orders         | float64 |     265 |     52.7 |        150 |     9 |  1105 |
| vendor_lead_days    | float64 |     238 |     47.3 |         16 |    10 |   120 |
| vendors             | float64 |     238 |     47.3 |          3 |     1 |     3 |

## products

Rows: **504** · Columns: **22** · Duplicate rows: **0**

| column               | dtype   |   nulls |   null_% |   distinct |   min |     max |
|:---------------------|:--------|--------:|---------:|-----------:|------:|--------:|
| productid            | int64   |       0 |      0   |        504 |     1 |  999    |
| name                 | str     |       0 |      0   |        504 |       |         |
| productnumber        | str     |       0 |      0   |        504 |       |         |
| color                | str     |       0 |      0   |         10 |       |         |
| standardcost         | float64 |       0 |      0   |        114 |     0 | 2171.29 |
| listprice            | float64 |       0 |      0   |        103 |     0 | 3578.27 |
| safetystocklevel     | int64   |       0 |      0   |          6 |     4 | 1000    |
| reorderpoint         | int64   |       0 |      0   |          6 |     3 |  750    |
| daystomanufacture    | int64   |       0 |      0   |          4 |     0 |    4    |
| makeflag             | int64   |       0 |      0   |          2 |     0 |    1    |
| finishedgoodsflag    | int64   |       0 |      0   |          2 |     0 |    1    |
| productline          | str     |     226 |     44.8 |          4 |       |         |
| class                | str     |     257 |     51   |          3 |       |         |
| style                | str     |     293 |     58.1 |          3 |       |         |
| productsubcategoryid | float64 |     209 |     41.5 |         37 |     1 |   37    |
| subcategory          | str     |       0 |      0   |         38 |       |         |
| category             | str     |       0 |      0   |          5 |       |         |
| productmodelid       | float64 |     209 |     41.5 |        119 |     1 |  128    |
| sellstartdate        | str     |       0 |      0   |          4 |       |         |
| sellenddate          | str     |     406 |     80.6 |          2 |       |         |
| discontinueddate     | float64 |     504 |    100   |          0 |   nan |  nan    |
| is_active            | int64   |       0 |      0   |          2 |     0 |    1    |

## sales

Rows: **121,317** · Columns: **13** · Duplicate rows: **0**

| column             | dtype   |   nulls |   null_% |   distinct |        min |       max |
|:-------------------|:--------|--------:|---------:|-----------:|-----------:|----------:|
| salesorderid       | int64   |       0 |        0 |      31465 | 43659      |  75123    |
| salesorderdetailid | int64   |       0 |        0 |     121317 |     1      | 121317    |
| orderdate          | str     |       0 |        0 |       1124 |            |           |
| customerid         | int64   |       0 |        0 |      19119 | 11000      |  30118    |
| territoryid        | int64   |       0 |        0 |         10 |     1      |     10    |
| onlineorderflag    | int64   |       0 |        0 |          2 |     0      |      1    |
| productid          | int64   |       0 |        0 |        266 |   707      |    999    |
| orderqty           | int64   |       0 |        0 |         41 |     1      |     44    |
| unitprice          | float64 |       0 |        0 |        287 |     1.3282 |   3578.27 |
| unitpricediscount  | float64 |       0 |        0 |          9 |     0      |      0.4  |
| linetotal          | float64 |       0 |        0 |       1488 |     1.374  |  27893.6  |
| subtotal           | float64 |       0 |        0 |       4747 |     1.374  | 163930    |
| totaldue           | float64 |       0 |        0 |       4754 |     1.5183 | 187488    |

## territories

Rows: **10** · Columns: **8** · Duplicate rows: **0**

| column            | dtype   |   nulls |   null_% |   distinct |         min |          max |
|:------------------|:--------|--------:|---------:|-----------:|------------:|-------------:|
| territoryid       | int64   |       0 |        0 |         10 | 1           | 10           |
| name              | str     |       0 |        0 |         10 |             |              |
| countryregioncode | str     |       0 |        0 |          6 |             |              |
| region_group      | str     |       0 |        0 |          3 |             |              |
| salesytd          | float64 |       0 |        0 |         10 | 2.40218e+06 |  1.05109e+07 |
| saleslastyear     | float64 |       0 |        0 |         10 | 1.30795e+06 |  5.69399e+06 |
| costytd           | int64   |       0 |        0 |          1 | 0           |  0           |
| costlastyear      | int64   |       0 |        0 |          1 | 0           |  0           |
