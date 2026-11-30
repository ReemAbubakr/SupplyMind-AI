# Data Validation Report

- Checks run: **38**
- Passed: **37**
- Failed errors: **0**
- Warnings: **1**

| Level | Table | Check | Status | Detail |
|---|---|---|---|---|
| ERROR | products | required columns present | PASS |  |
| ERROR | products | `productid` not null | PASS |  |
| ERROR | products | `name` not null | PASS |  |
| ERROR | products | `standardcost` not null | PASS |  |
| ERROR | products | `listprice` not null | PASS |  |
| ERROR | sales | required columns present | PASS |  |
| ERROR | sales | `salesorderid` not null | PASS |  |
| ERROR | sales | `orderdate` not null | PASS |  |
| ERROR | sales | `customerid` not null | PASS |  |
| ERROR | sales | `productid` not null | PASS |  |
| ERROR | sales | `orderqty` not null | PASS |  |
| ERROR | sales | `unitprice` not null | PASS |  |
| ERROR | customers | required columns present | PASS |  |
| ERROR | customers | `customerid` not null | PASS |  |
| ERROR | customers | `territoryid` not null | PASS |  |
| ERROR | inventory | required columns present | PASS |  |
| ERROR | inventory | `productid` not null | PASS |  |
| ERROR | inventory | `locationid` not null | PASS |  |
| ERROR | inventory | `quantity` not null | PASS |  |
| ERROR | territories | required columns present | PASS |  |
| ERROR | territories | `territoryid` not null | PASS |  |
| ERROR | territories | `name` not null | PASS |  |
| ERROR | products | primary key ['productid'] unique | PASS |  |
| ERROR | customers | primary key ['customerid'] unique | PASS |  |
| ERROR | territories | primary key ['territoryid'] unique | PASS |  |
| ERROR | inventory | primary key ['productid', 'locationid'] unique | PASS |  |
| ERROR | sales | primary key ['salesorderdetailid'] unique | PASS |  |
| ERROR | sales | `productid` exists in products | PASS |  |
| ERROR | sales | `customerid` exists in customers | PASS |  |
| ERROR | customers | `territoryid` exists in territories | PASS |  |
| ERROR | inventory | `productid` exists in products | PASS |  |
| ERROR | sales | order quantity > 0 | PASS |  |
| ERROR | sales | unit price >= 0 | PASS |  |
| ERROR | products | list price & cost >= 0 | PASS |  |
| ERROR | inventory | stock quantity >= 0 | PASS |  |
| WARN | products | list price >= standard cost | PASS |  |
| ERROR | sales | order dates parse | PASS |  |
| WARN | products | every product has sales | FAIL | 238 products never sold (components / discontinued) |
