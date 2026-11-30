# Feature Engineering

All scripts live in `scripts/feature_engineering/` and share
`feature_utils.py` (paths, loading, saving, validation, month helpers).
Run them all with `python -m scripts.feature_engineering.build_all_features`.

## Shared

### `build_sales_features.py` → `shared/sales_features.csv`
One row per order line, enriched with product and customer attributes.

| Feature | Definition |
|---|---|
| `revenue` | `linetotal` = qty × price × (1 − discount) |
| `discount_amount`, `has_discount` | gross − revenue; discount > 0 |
| `cost`, `gross_profit` | qty × standard cost; revenue − cost |
| `category`, `subcategory`, `customer_type` | joined from products / customers |
| `order_month`, `year`, `quarter`, `day_of_week` | calendar |
| `lines_in_order` | number of lines in the same order |

### `build_calendar_features.py` → `shared/calendar_features.csv`
Year, quarter, month, ISO week, weekday, weekend / month start / month end flags per order date.

### `build_territory_features.py` → `shared/territory_features.csv`
Revenue, profit, orders, customers, units, online share, revenue per customer, average order value,
revenue share and year-over-year growth (last two complete calendar years) per territory.

## Products

### `build_product_features.py` → `products/product_features.csv`
Product master data plus: total quantity / revenue / profit, order and customer counts, average price
and discount, online share, first/last sale, active months, average monthly quantity, demand
coefficient of variation, margin, price band, revenue rank and **ABC class** (A = top 80% of revenue,
B = next 15%, C = rest).

### `build_recommendation_dataset.py` → `products/order_baskets.csv`
One row per (order, product) with customer, date, quantity and customer type.

## Inventory

### `build_inventory_features.py` → `inventory/inventory_features.csv`
Stock summed over locations, number of locations, empty locations, stock concentration, stock value and
flags for being below AdventureWorks' own safety stock / reorder point.

### `build_inventory_dataset.py` → `inventory/inventory_dataset.csv`
Every product that is stocked **or** sold (sold-but-never-stocked products are the stock-out risks),
with cost, lead time (`DaysToManufacture` + `PROCUREMENT_LEAD_DAYS`) and demand mean / std / months with
demand over the last 12 complete months (zeros included).

## Customers

### `build_customer_features.py` → `customers/customer_features.csv`
RFM per customer, measured against the day after the last order in the data:
recency, frequency, monetary, average order value, items per order, online ratio, tenure, average days
between orders, distinct products and categories, discount share, favourite category, and 1–5 R/F/M scores.

### `build_segmentation_dataset.py` → `customers/segmentation_dataset.csv`
`log1p` of recency, frequency, monetary and average order value (they are heavily skewed by resellers),
plus distinct categories, online ratio and an `is_store` flag. Scaling happens inside the model pipeline.

## Demand

### `build_demand_dataset.py` → `demand/monthly_product_demand.csv`
Quantity, revenue and orders per product per month. **Only complete months are kept**:
`complete_month_range()` drops a partial first month and trailing months whose total quantity is below
`INCOMPLETE_MONTH_THRESHOLD` (0.6) × the median of the previous 6 months. In AdventureWorks the reseller
channel stops after the last full month, so the final 1–2 months contain only online orders and would
look like a demand collapse.

### `scripts/forecasting/build_forecasting_dataset.py` → `demand/forecasting_dataset.csv`
Product × month rows, target = next month's quantity.

| Feature group | Features |
|---|---|
| Current month | `quantity_sold`, `sales`, `orders` |
| Lags | `demand_lag_1/2/3/6` |
| Rolling (history only) | `demand_rolling_mean_3/6`, `demand_rolling_std_3/6` |
| Rolling (incl. current month) | `demand_mean_3_incl`, `demand_mean_6_incl`, `demand_expanding_mean`, `demand_trend_3` |
| Lifecycle | `months_since_first_sale` |
| Calendar | `year`, `month_number`, `quarter`, `month_sin`, `month_cos` |
| Product | `log_listprice`, `standardcost`, `daystomanufacture`, `category_code` |
| Scale-free (added in `models/forecasting.py`) | `ratio_*` = demand column / (6-month mean + 1) |

Leakage rules: features at month *t* use data up to and including *t*; the target is *t+1*; rows need 6
months of history; the split is by calendar month (70 / 15 / 15) and stored in the `split` column.
