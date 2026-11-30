# SupplyMind-AI Data Dictionary

## Overview

This document describes all datasets used in the SupplyMind-AI project.

The data is extracted from the AdventureWorks PostgreSQL database and organized into five main datasets.

Each section includes:

- Dataset purpose
- Source table(s)
- Primary key(s)
- Relationships
- Column descriptions
- Data types

---

# 1. Products Dataset

## Source

Production.Product

## Purpose

Contains information about every product sold by AdventureWorks.

This dataset is used for:

- Demand Forecasting
- Inventory Optimization
- Product Recommendation

## Primary Key

ProductID

## Relationships

| Related Dataset | Key |
|-----------------|-----|
| Inventory | ProductID |
| Sales | ProductID |

## Columns

| Column | Type | Description |
|--------|------|-------------|
| ProductID | Integer | Unique identifier of the product |
| Name | String | Product name |
| ProductNumber | String | Internal product code |
| Color | String | Product color |
| StandardCost | Decimal | Manufacturing cost |
| ListPrice | Decimal | Selling price |
| SafetyStockLevel | Integer | Minimum inventory level |
| ReorderPoint | Integer | Inventory reorder threshold |
| Weight | Decimal | Product weight |
| SellStartDate | Date | Product availability start date |

---

# 2. Inventory Dataset

## Source

Production.ProductInventory

## Purpose

Contains current inventory quantities stored at different warehouse locations.

Used for:

- Inventory Optimization
- Stock Level Monitoring

## Primary Key

(ProductID, LocationID)

## Relationships

| Related Dataset | Key |
|-----------------|-----|
| Products | ProductID |

## Columns

| Column | Type | Description |
|--------|------|-------------|
| ProductID | Integer | Product identifier |
| LocationID | Integer | Warehouse location |
| Quantity | Integer | Current stock quantity |

---

# 3. Customers Dataset

## Source

Sales.Customer

## Purpose

Contains customer identifiers and sales territory assignments.

Used for:

- Customer Segmentation
- Sales Analytics

## Primary Key

CustomerID

## Relationships

| Related Dataset | Key |
|-----------------|-----|
| Sales | CustomerID |
| Territories | TerritoryID |

## Columns

| Column | Type | Description |
|--------|------|-------------|
| CustomerID | Integer | Unique customer identifier |
| PersonID | Integer | Person associated with customer |
| TerritoryID | Integer | Sales territory |

---

# 4. Sales Dataset

## Source

Sales.SalesOrderHeader
Sales.SalesOrderDetail

## Purpose

Contains historical sales transactions.

Used for:

- Demand Forecasting
- Product Recommendation
- Revenue Analysis

## Primary Key

SalesOrderID + ProductID

## Relationships

| Related Dataset | Key |
|-----------------|-----|
| Products | ProductID |
| Customers | CustomerID |

## Columns

| Column | Type | Description |
|--------|------|-------------|
| SalesOrderID | Integer | Order identifier |
| OrderDate | Date | Date of purchase |
| CustomerID | Integer | Customer placing the order |
| ProductID | Integer | Purchased product |
| OrderQty | Integer | Quantity ordered |
| UnitPrice | Decimal | Price per unit |
| TotalDue | Decimal | Total order amount |

---

# 5. Territories Dataset

## Source

Sales.SalesTerritory

## Purpose

Contains geographical sales regions.

Used for:

- Sales Analysis
- Customer Segmentation

## Primary Key

TerritoryID

## Relationships

| Related Dataset | Key |
|-----------------|-----|
| Customers | TerritoryID |

## Columns

| Column | Type | Description |
|--------|------|-------------|
| TerritoryID | Integer | Territory identifier |
| Name | String | Territory name |
| CountryRegionCode | String | Country code |
| Group | String | Region group (e.g., Europe, North America) |
| SalesYTD | Decimal | Year-to-date sales |
| SalesLastYear | Decimal | Previous year's sales |
| CostYTD | Decimal | Year-to-date costs |
| CostLastYear | Decimal | Previous year's costs |

---

# Entity Relationship Summary

```
Products
     │
     ├─────────────┐
     │             │
Inventory        Sales
                    │
              Customers
                    │
             Sales Territory
```

---

# AI Modules Using Each Dataset

| AI Module | Products | Inventory | Sales | Customers | Territories |
|-----------|----------|-----------|-------|-----------|-------------|
| Demand Forecasting | ✓ | ✓ | ✓ | | |
| Inventory Optimization | ✓ | ✓ | ✓ | | |
| Customer Segmentation | | | ✓ | ✓ | ✓ |
| Product Recommendation | ✓ | | ✓ | ✓ | |

---

# Data Pipeline

```
AdventureWorks PostgreSQL
            │
            ▼
      SQL Extraction
            │
            ▼
        Raw CSV Files
            │
            ▼
     Data Processing
            │
            ▼
   Processed CSV Files
            │
            ▼
  Feature Engineering
            │
            ▼
       AI Models
```

---

# Extended Columns (November 2026)

The extracts were widened so the models have what they need. Column names are lower-case in the CSVs.

| Dataset | Added columns | Source | Used by |
|---|---|---|---|
| Products | `safetystocklevel`, `reorderpoint`, `daystomanufacture`, `makeflag`, `finishedgoodsflag`, `productline`, `class`, `style`, `subcategory`, `category`, `sellstartdate`, `sellenddate`, `discontinueddate` | Product + ProductSubcategory + ProductCategory | inventory, forecasting, ABC |
| Products (derived) | `is_active` = no SellEndDate | process_data | inventory, forecasting |
| Inventory | `location_name`, `shelf`, `bin` | ProductInventory + Location | inventory |
| Customers | `storeid`; derived `customer_type` (Store / Individual) | Customer | segmentation |
| Sales | `salesorderdetailid` (primary key), `territoryid`, `onlineorderflag`, `unitpricediscount`, `linetotal`, `subtotal` | SalesOrderHeader + SalesOrderDetail | all |
| Territories | `"group"` renamed `region_group` | SalesTerritory | dashboard |

---

# Output Datasets

| File (`database/data/outputs/`) | Grain | Key columns |
|---|---|---|
| `forecasting/demand_forecast.csv` | product | `forecast_month`, `forecast_quantity`, `lower_bound`, `upper_bound`, `confidence_score` |
| `forecasting/test_predictions.csv` | product × month | `actual`, `prediction_model`, `prediction_naive` |
| `forecasting/model_comparison.csv` | model × split | `MAE`, `RMSE`, `R2`, `WAPE` |
| `inventory/inventory_recommendations.csv` | product | `status`, `priority`, `safety_stock`, `reorder_point`, `eoq`, `recommended_order`, `excess_value`, `reason` |
| `inventory/alerts.csv` | alert | `alert_type`, `severity`, `title`, `description` |
| `segmentation/customer_segments.csv` | customer | `segment`, `lifetime_value`, `frequency`, `recency_days`, `churn_risk` |
| `segmentation/segment_profiles.csv` | segment | size, medians, revenue share, recommended action |
| `recommendation/product_recommendations.csv` | product × rank | `recommended_productid`, `orders_together`, `confidence`, `lift`, `reason` |
| `recommendation/customer_recommendations.csv` | customer × rank | `recommended_productid` |

The same results are loaded into the `ai` schema; see `database/erd/ai_erd.dml`.
