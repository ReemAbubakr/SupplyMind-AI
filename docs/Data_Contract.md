# Data contract

The pipeline reads six tables and nothing else. A connector turns a source system into these tables, checks them, and
writes them to `database/data/raw/`. Cleaning, features, models, dashboard and API do not know where the data came from.

```text
AdventureWorks  -> ingestion/adventureworks/ (SQL, field mapping) -┐
CSV exports     -> ingestion/csv_files.py    (renaming)           -┴-> contract check -> database/data/raw/*.csv -> pipeline
```

| Setting in `.env` | Values |
|---|---|
| `DATA_SOURCE` | `adventureworks` (default) or `csv` |
| `DATA_SOURCE_DIR` | for `csv`: the folder with the exported files |
| `RESELLER_DAY1_CLOSES_MONTH` | `true` if reseller orders dated the 1st belong to the month before. Default: on for AdventureWorks, off otherwise |

## Rules for every table

- **Files:** CSV, UTF-8, comma separated, decimal point, header in the first line.
- **Keys and references** are whole numbers. If the source uses text such as `SKU-12`, the export has to translate it to a
  number that never changes, because decisions and model history refer to it.
- **Dates** are `YYYY-MM-DD`. A time after the date is allowed. Give the business's local date; time zones are not converted.
- **Money** is one currency for all tables, without tax.
- **Quantities** use one unit per product everywhere: if stock is counted in pieces, orders are too.
- **Flags** are `1`/`0`, `true`/`false` or `t`/`f`.
- **Empty** means unknown. Only columns marked "may be empty" can be empty.
- **Returns** are not netted. Lines with a quantity of 0 or below are dropped, so a large share of returns overstates demand.

## Tables

### sales

One row per order line. Only real orders: no quotes and no cancelled orders.

Key: `salesorderdetailid`

| Column | Type | Required | May be empty | Meaning |
|---|---|---|---|---|
| `salesorderdetailid` | integer | yes | no | Unique number of the order line |
| `salesorderid` | integer | yes | no | Order number; lines of one order share it |
| `orderdate` | date | yes | no | Business date of the order, in the local time of the business |
| `customerid` | integer | yes | no | Customer, as in `customers` |
| `territoryid` | integer | yes | no | Sales territory of the order, as in `territories` |
| `onlineorderflag` | flag | yes | no | 1 = ordered online by an end customer, 0 = placed by a reseller. Some reseller orders are needed |
| `productid` | integer | yes | no | Product, as in `products` |
| `orderqty` | number | yes | no | Units ordered, in the same unit as `inventory.quantity`. Lines at or below 0 are dropped |
| `unitprice` | number | yes | no | Price per unit before discount, without tax. Lines below 0 are dropped |
| `unitpricediscount` | number | no | yes | Discount as a share: 0.10 = 10% |
| `linetotal` | number | no | yes | Line revenue after discount. Empty: quantity x price x (1 - discount) |

### products

One row per product, including discontinued ones that appear in sales.

Key: `productid`

| Column | Type | Required | May be empty | Meaning |
|---|---|---|---|---|
| `productid` | integer | yes | no | Unique product number |
| `name` | text | yes | no | Product name as people know it |
| `standardcost` | number | yes | no | Cost per unit, same currency as the prices |
| `listprice` | number | yes | no | List price per unit; 0 for parts that are not sold |
| `daystomanufacture` | number | yes | no | Days to make one batch; 0 for purchased products |
| `makeflag` | flag | yes | no | 1 = made in-house, 0 = purchased |
| `finishedgoodsflag` | flag | yes | no | 1 = sold to customers, 0 = component |
| `category` | text | no | yes | Product group; empty becomes "Unassigned" |
| `subcategory` | text | no | yes | Product subgroup; empty becomes "Unassigned" |
| `productmodelid` | integer | no | yes | Number shared by variants of one model (sizes, colours) |
| `sellstartdate` | date | no | yes | First day the product was sold |
| `sellenddate` | date | no | yes | Last day of sale; empty = still sold |
| `discontinueddate` | date | no | yes | Day it was discontinued |
| `productnumber` | text | no | yes | Article number, shown in Product lookup |
| `color` | text | no | yes | Colour |
| `safetystocklevel` | number | no | yes | Safety stock set in the source system; for comparison only |
| `reorderpoint` | number | no | yes | Reorder point set in the source system; for comparison only |

### customers

One row per customer.

Key: `customerid`

| Column | Type | Required | May be empty | Meaning |
|---|---|---|---|---|
| `customerid` | integer | yes | no | Unique customer number |
| `territoryid` | integer | yes | no | Sales territory of the customer |
| `customer_type` | text | yes | no | `Store` = business that buys to resell, `Individual` = end customer |

### inventory

Stock on hand at one moment, one row per product and location. Take it right after the last order date.

Key: `productid`, `locationid`

| Column | Type | Required | May be empty | Meaning |
|---|---|---|---|---|
| `productid` | integer | yes | no | Product, as in `products` |
| `locationid` | integer | yes | no | Warehouse or location number; use 1 if there is only one |
| `quantity` | number | yes | no | Units on hand. Values below 0 are set to 0 |
| `location_name` | text | no | yes | Name of the location |
| `shelf` | text | no | yes | Shelf |
| `bin` | integer | no | yes | Bin number |

### territories

One row per sales territory. Use a single one if the business has none.

Key: `territoryid`

| Column | Type | Required | May be empty | Meaning |
|---|---|---|---|---|
| `territoryid` | integer | yes | no | Unique territory number |
| `name` | text | yes | no | Name |

### lead_times (optional)

Observed replenishment times, at most one row per product. Products without a row use `daystomanufacture` + 14 days.

Key: `productid`

| Column | Type | Required | May be empty | Meaning |
|---|---|---|---|---|
| `productid` | integer | yes | no | Product, as in `products` |
| `production_days_p50` | number | yes | yes | In-house: median days from start to end of production |
| `production_days_p90` | number | yes | yes | In-house: 90th percentile of the same |
| `vendor_lead_days` | number | yes | yes | Purchased: median days from order to arrival |
| `late_share` | number | no | yes | Share of production orders finished late, 0 to 1 |
| `vendors` | number | no | yes | Number of vendors |

## What is checked, and when

| Step | Checks | If it fails |
|---|---|---|
| Extract (`scripts/run_etl.py`) | tables, columns, types, empty values, allowed values, unique keys | Nothing is replaced: the previous extract stays. The message lists every problem |
| Clean (`scripts/process_data.py`) | the same again, for files placed there by hand | Stops before cleaning |
| Validate (`scripts/validate_data.py`) | references between tables, value ranges | Errors stop the run, warnings are shown in the MLOps view |

A check cannot see whether the numbers are *right*: a wrong unit or a missing sales channel passes. Compare monthly revenue
and total stock value with the source system before trusting a first run.

## Using CSV exports

1. Use a **separate copy of the project with its own database**. Product numbers of two sources overlap, so results, model
   history and decisions would mix. The extract refuses to replace the data of another source.
2. Put the exports in one folder. If names differ, add a `mapping.json`:

   ```json
   {
     "sales": {"file": "order_lines.csv", "columns": {"orderdate": "Order Date", "orderqty": "Qty"}},
     "customers": {"columns": {"customerid": "Client No"}}
   }
   ```

   It renames files and columns. It does not convert values: other date formats, text keys or `B2B` instead of `Store` have to
   be changed in the export.
3. Set `DATA_SOURCE=csv` and `DATA_SOURCE_DIR`, then run `python run_pipeline.py --skip-db-load` until the figures make sense.

The containers use AdventureWorks. The CSV route is for a local Python setup.

## What to expect with real data

- **Enough history.** The backtest compares 12 monthly forecasts with what happened, on top of the months it learns from.
  It has been run on about three years of orders. A shorter history has not been tested.
- **Both channels.** There must be reseller orders. Data with only online orders is refused, because the demand model learns
  from reseller orders. Data with only reseller orders runs.
- **Stock is one snapshot**, not a history. Order quantities follow from it; the service level is tested on demand only.
- **Settings to review** in `config/config.py`: ordering cost ($50), holding cost (25% a year), service level (95%),
  churn horizon (180 days). They are assumptions for AdventureWorks. The interface shows amounts in dollars.
- **Model settings were chosen on AdventureWorks.** Look at the comparison with "repeat last month" in the metrics summary.
  If the model does not beat it, do not use its forecasts.

## Existing extracts

Extracts made before this contract stay valid: column names have not changed. The one new column, `customer_type`, is worked
out from `storeid` when it is missing. The next extraction adds it, which counts as changed data once, so `--watch` runs one
extra time.

## Adding a connector for an ERP system

There is no Shopify, Odoo or NetSuite connector: without an account and a confirmed export format it could not be tested.
To write one, add a class with the methods of `Connector` in `ingestion/__init__.py` (`tables`, `extract`, opening and closing)
and a line in `get_connector`. It should only read, take its credentials from `.env`, and leave all checks to the contract.
Compare its first extract with a CSV export of the same system before using it.

## Evidence that nothing changed

On 25 December 2026 the full pipeline ran on the same AdventureWorks database before and after this boundary was added. All
cleaned tables, features, forecasts, order recommendations, segments and product recommendations were byte-identical. The
same data exported to CSV with renamed columns gave identical forecasts, orders, segments and recommendations. With only the
required columns and no `lead_times`, the run completes with different figures, because it knows less.
