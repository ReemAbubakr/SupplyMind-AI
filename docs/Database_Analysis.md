# AdventureWorks Database Analysis

Read-only investigation of the PostgreSQL database configured in `.env` (PostgreSQL 18.4), carried out
before any model changes. Every number below comes from a query against that database; nothing was
written to it. Date: 2026-11-30.

> **Which AdventureWorks is this?** The classic release: orders from **2011-05-31 to 2014-06-30**.
> `docs/AI_Modules.md` describes a "newer release, May 2022 – June 2025". That is the same data moved
> 11 years later, so the structure is identical, but **the documented results do not reproduce on this
> database** (see [Model_Audit.md](Model_Audit.md)).

---

## 1. Database architecture

| Schema | Tables / views | Used by the project today |
|---|---|---|
| `sales` | 19 tables, 8 views | customer, salesorderheader, salesorderdetail, salesterritory |
| `production` | 25 tables, 2 views | product (+ subcategory, category), productinventory, location |
| `purchasing` | 5 tables, 2 views | none |
| `person` | 13 tables, 1 view | none |
| `humanresources` | 6 tables, 6 views | none (not relevant to supply chain) |
| `ai` | 10 tables | written by `scripts/load_ai_results.py` |
| `hr`, `pe`, `pr`, `pu`, `sa` | views only | short-name aliases of the schemas above |

Row counts of the supply-chain tables:

| Table | Rows | Coverage |
|---|---:|---|
| sales.salesorderheader | 31,465 | 2011-05-31 → 2014-06-30 |
| sales.salesorderdetail | 121,317 | same |
| sales.customer | 19,820 (19,119 ever ordered) | |
| production.product | 504 (295 finished goods, 266 ever sold) | sell start 2008-04 → 2013-05 |
| production.transactionhistory (+archive) | 113,443 + 89,253 | 2011-04-16 → 2014-08-03 |
| production.workorder | 72,591 | 2011-06 → 2014-06 |
| production.productinventory | 1,069 | snapshot, see §6 |
| production.billofmaterials | 2,679 (2,480 current) | |
| production.productlistpricehistory / costhistory | 395 / 395 | changes on 2011-05-31, 2012-05-30, 2013-05-30 |
| purchasing.purchaseorderheader / detail | 4,012 / 8,845 | 2011-04 → 2014-09 |
| purchasing.productvendor | 460 (265 products, 86 vendors) | |
| sales.specialoffer / specialofferproduct | 16 / 538 | 2011-05 → 2014-11 |
| sales.salesorderheadersalesreason | 27,647 | online orders only |

## 2. Entity relationships (verified foreign keys)

55 foreign keys across `production`, `sales` and `purchasing`. The ones that matter for modelling:

```
productcategory 1─* productsubcategory 1─* product *─1 productmodel
product 1─* salesorderdetail *─1 salesorderheader *─1 customer *─1 salesterritory
                     │                         └─*1 salesperson (reseller orders only)
                     └─*1 specialofferproduct *─1 specialoffer            (promotion per line)
product 1─* productinventory *─1 location           (stock snapshot)
product 1─* transactionhistory                      (S = sale, W = work order, P = purchase)
product 1─* workorder                               (production runs, scrap, due vs end date)
product 1─* billofmaterials (as assembly and as component)
product *─* vendor via productvendor                (average lead time, min/max order qty)
vendor 1─* purchaseorderheader 1─* purchaseorderdetail *─1 product
customer ─ store (resellers, 635 with orders) | customer ─ person (individuals)
```

## 3. Data quality

Structurally clean:

| Check | Result |
|---|---:|
| order lines with quantity ≤ 0 / unit price ≤ 0 | 0 / 0 |
| duplicate (order, product) lines | 0 |
| headers whose subtotal ≠ sum of lines (> $1) | 0 |
| orders without lines | 0 |
| ship date before order date | 0 |
| order territory ≠ customer territory | 0 |
| lines sold before the product's SellStartDate | 0 |
| lines sold **after** the product's SellEndDate | **64** |
| products with SellEndDate that sold after it | 24 |
| `S` transactions vs order lines (units per product) | identical for all 266 products |

Semantic limitations:

- **Order dates have no time of day** (every `orderdate` is 00:00:00).
- **`DiscontinuedDate` is always NULL.** Only `SellEndDate` marks the end of a product (98 products).
- About half the product attributes are NULL: color 248/504, size 293, weight 299, class 257,
  productline 226. Usable only as "unknown" categories.
- **`vpersondemographics` is empty in this port** (no income, education or children data), so there
  are no customer demographic features.
- `salesorderheadersalesreason` exists only for online orders, and it records the reason *after* the
  purchase.

## 4. Temporal coverage

| | |
|---|---|
| First order | 2011-05-31 (May 2011 is one day: partial) |
| Last order | 2014-06-30 |
| Complete months | **2011-06 → 2014-04** (35 months), see the reseller calendar below |
| Incomplete | 2011-05 (one day), 2014-05 (end-of-May reseller batch missing), 2014-06 (no reseller orders; online orders are accessories only, $49k revenue vs ~$5M usual) |

### The reseller order calendar (the most important finding)

Resellers (635 store customers, **78% of units, 73% of revenue**) order on a strict **quarterly cycle**:
2,970 of 3,171 repeat reseller orders come exactly 3 months after the previous one. Almost every
reseller order is dated on the **last day of a month** (days 28–31: 3,192 orders), but **614 are dated
the 1st** of the following month. The cohort check proves these are the same end-of-month batches:

| Order date | Previous order of the same resellers | Count |
|---|---|---:|
| 2014-03-01 | 2013-11-30 (3 months earlier) | 85 |
| 2014-05-01 | 2014-01-29 (3 months earlier) | 164 |

The calendar month therefore swings with **which day the batch was keyed**, not with demand:

| Month | Units as dated | Units with day-1 reseller orders assigned to the previous month |
|---|---:|---:|
| 2014-01 | 11,463 | 11,463 |
| 2014-02 | **4,287** | 11,415 |
| 2014-03 | **22,582** | 15,454 |
| 2014-04 | **5,313** | 15,573 |
| 2014-05 | 15,884 | **5,624** (incomplete: the end-of-May batch is missing) |

This happens in the forecasting test months, so it dominates the current test error (see the audit).

### Demand regime shift

Online (individual) units were 150–380 a month until May 2013, then **1,444 in June and ~4,000–5,600
from July 2013**. 130 new products (mostly accessories and clothing) launched in May 2013, and online
customers went from 2,743 first-time buyers in 2012 to 8,522 in 2013. Any model trained before mid-2013
has never seen the current online business.

## 5. Product-level demand

| | |
|---|---|
| Products ever sold | 266 (250 through resellers, 130 online, 114 both) |
| Launch waves (first sale) | 2011-06/07: 51 · **2012-05: 72** · **2013-05/06: 134** |
| Selling life | median **13 months**, max 35; 62 products ≥ 24 months; **15 products < 7 months** |
| Stopped selling before 2014-03 | 88 (71 have SellEndDate) |
| Selling in the last complete month | 166 |
| Concentration | 120 of 266 products make 80% of units; **64 make 80% of revenue** |

Demand type per product (Syntetos–Boylan, over each product's selling life, monthly buckets):

| Class | Products | Meaning |
|---|---:|---|
| smooth | 199 | regular demand, low size variability |
| intermittent | 39 | many zero months, stable size |
| erratic | 16 | rarely zero, very variable size |
| lumpy | 11 | many zeros and variable size |
| single sale | 1 | |

The "smooth" share is flattering: many reseller-only products look smooth at the monthly grain but
are driven by three quarterly reseller cohorts, so a product's month-to-month pattern depends on which
cohorts buy it.

**Seasonality:** 35 months with a regime shift in the middle is too short to estimate yearly
seasonality per product. The dominant periodic signal is the **3-month reseller cycle**, not a
calendar season.

**Prices:** list prices change only at the yearly model-year launch (end of May). Within a year the
realised unit price varies with reseller volume discounts (2–20%, by quantity) and 11 dated promotions.
The promotion calendar (`specialoffer` start/end dates) is **known in advance**, so it is a valid
forward-looking feature. Promotions cover ~4,300 of 275k units, so the effect is small.

## 6. Customer behaviour

| | Resellers (Store) | Individuals (online) |
|---|---:|---|
| Customers | 635 | 18,484 |
| Orders | 3,806 | 27,659 |
| Repeat customers | 95.3% | 37.1% |
| Orders per customer | 5.99 | 1.50 |
| Units per line | 3.5 (max 44) | always 1 |
| Lines per order | 16.0 | 2.2 |
| Top 10% of customers' revenue share | 42.7% | 40.3% |
| Typical gap between orders | 3 months (fixed cycle) | median **369 days** to a second order |
| Category mix (units) | Bikes 35%, Clothing 30%, Components 23%, Accessories 12% | Accessories 60%, Bikes 25%, Clothing 15% |

The two channels are different businesses and should be modelled separately (or with channel-level
features): resellers are scheduled, bulk and predictable per customer; individuals are one-off,
unit-quantity and driven by the online launch. After July 2013, 38% of online orders are
accessories-only.

## 7. Inventory, production and purchasing

**`productinventory` is a static snapshot that cannot be reconciled with history.** Its
`modifieddate` values range from 2011-05 to 2014-08. Snapshot minus the net transaction flows
(P + W − S) gives a **negative opening stock for 214 of 503 products** (down to −910k units). Stock
levels over time cannot be reconstructed, so **no inventory policy can be backtested against real
stockouts**. Current stock is illustrative only.

What *is* real and unused today:

| Source | What it gives | Numbers |
|---|---|---|
| `transactionhistory` S | daily sales flows | equal to order lines |
| `transactionhistory` W / `workorder` | production per product | 72,591 work orders; duration median **11 days** (10–32); **31% finish after their due date**; scrap 0.24% |
| `productvendor` | supplier lead time per purchased product | median **17 days** (10–120); min/max order qty |
| `purchaseorder*` | real purchase cycle | due 14 days after order (median); ship 9 days; 3.1% rejected |
| `billofmaterials` | component demand from finished-good demand | 238 assemblies, 190 of them sold |

The current inventory model uses `DaysToManufacture + 14 days` for every product. Real per-product
lead times (vendor lead time for the 95 sold products that are purchased, work-order duration for
manufactured ones) and their variability (31% late work orders) are available.

## 8. Feature availability matrix

| Feature family | Source | Known at forecast time? | Used today |
|---|---|---|---|
| Demand lags, rolling stats | order lines | yes | yes |
| Product age / lifecycle stage | first sale, SellStartDate | yes | partly (months since first sale) |
| SellEndDate (planned end) | product | **only if set in advance**; the snapshot value is the final one, so using it is look-ahead | yes, as current `is_active` (leak risk) |
| Category / subcategory / model | product | yes | category only |
| Model-level and subcategory demand | order lines | yes | tried, not adopted |
| Channel split (reseller vs online units) | header.onlineorderflag | yes | no |
| Reseller cohort cycle (which resellers are due) | per-customer order history | **yes, very strong** | no |
| Number of active resellers buying the product | order lines | yes | no |
| Promotion active next month | specialoffer dates | yes (planned calendar) | no |
| Price / discount level | listprice history, unitprice | yes | list price only |
| Territory demand | header.territoryid | yes | dashboard only |
| Supplier lead time, production time | productvendor, workorder | yes | no |
| Inventory level history | none reliable | no | — |
| Customer demographics | empty view | no | — |
| Calendar month, quarter | date | yes | yes (with < 3 years, weak) |

## 9. Predictive relationships worth testing

1. **Reseller due-cohorts → next month's reseller demand.** Resellers re-order every 3 months, so
   "units this product sold to resellers 3 months ago" (and "which resellers are due next month") should
   predict reseller demand far better than last month's units.
2. **Channel decomposition.** Forecast reseller and online demand separately; they have different
   dynamics (scheduled bulk vs launch-driven unit demand).
3. **Launch-wave similarity.** New products in a wave behave like their model/subcategory siblings,
   which is the case for a global model with hierarchy features.
4. **Lifecycle end.** 88 products stop selling; their final months (and the zeros after them) need to
   be in training and evaluation.

## 10. Limitations

- 35 complete months; 13-month median product history; one regime shift. Too short for per-product
  statistical models with yearly seasonality.
- No reliable inventory history, so inventory decisions can be evaluated only against demand, not
  against real stockouts.
- Dates without time of day, and batch orders keyed on the 1st of the next month.
- Last two months incomplete (May and June 2014).
- No demographics; many NULL product attributes.

## 11. Opportunities

1. Fix the demand representation (reseller batches, incomplete May 2014) before any model work.
2. Add channel-level and cohort features; evaluate global models across products.
3. Use real supplier and production lead times (and their variability) in inventory.
4. Plan component demand from finished-good forecasts through the bill of materials.
5. Use the promotion calendar as a known-in-advance feature.
