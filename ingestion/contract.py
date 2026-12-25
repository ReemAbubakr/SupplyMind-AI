"""
The canonical input tables: what every data source has to deliver, whatever system it comes from.

A connector writes these tables as CSV files into database/data/raw/. Everything after that reads only them.
Column names are the ones the pipeline has always used, so existing extracts stay valid.

    python -m ingestion.contract       # print the contract as Markdown (docs/Data_Contract.md contains it)
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

FLAGS = {"true", "false", "t", "f", "1", "0"}
DATE = r"\d{4}-\d{2}-\d{2}(?:[ T].*)?"


@dataclass(frozen=True)
class Column:
    name: str
    type: str                           # integer, number, text, date or flag
    about: str
    required: bool = True               # must be delivered; an optional column may be missing
    nullable: bool = False              # may contain empty values
    allowed: tuple[str, ...] = ()
    default: object = None              # used for a missing optional column


def optional(name: str, type: str, about: str, default: object = None) -> Column:
    return Column(name, type, about, required=False, nullable=True, default=default)


@dataclass(frozen=True)
class Table:
    name: str
    about: str
    key: tuple[str, ...]
    columns: tuple[Column, ...]
    required: bool = True


TABLES = {t.name: t for t in (
    Table("sales", "One row per order line. Only real orders: no quotes and no cancelled orders.", ("salesorderdetailid",), (
        Column("salesorderdetailid", "integer", "Unique number of the order line"),
        Column("salesorderid", "integer", "Order number; lines of one order share it"),
        Column("orderdate", "date", "Business date of the order, in the local time of the business"),
        Column("customerid", "integer", "Customer, as in `customers`"),
        Column("territoryid", "integer", "Sales territory of the order, as in `territories`"),
        Column("onlineorderflag", "flag", "1 = ordered online by an end customer, 0 = placed by a reseller. Some reseller orders are needed"),
        Column("productid", "integer", "Product, as in `products`"),
        Column("orderqty", "number", "Units ordered, in the same unit as `inventory.quantity`. Lines at or below 0 are dropped"),
        Column("unitprice", "number", "Price per unit before discount, without tax. Lines below 0 are dropped"),
        optional("unitpricediscount", "number", "Discount as a share: 0.10 = 10%", 0.0),
        optional("linetotal", "number", "Line revenue after discount. Empty: quantity x price x (1 - discount)"),
    )),
    Table("products", "One row per product, including discontinued ones that appear in sales.", ("productid",), (
        Column("productid", "integer", "Unique product number"),
        Column("name", "text", "Product name as people know it"),
        Column("standardcost", "number", "Cost per unit, same currency as the prices"),
        Column("listprice", "number", "List price per unit; 0 for parts that are not sold"),
        Column("daystomanufacture", "number", "Days to make one batch; 0 for purchased products"),
        Column("makeflag", "flag", "1 = made in-house, 0 = purchased"),
        Column("finishedgoodsflag", "flag", "1 = sold to customers, 0 = component"),
        optional("category", "text", "Product group; empty becomes \"Unassigned\""),
        optional("subcategory", "text", "Product subgroup; empty becomes \"Unassigned\""),
        optional("productmodelid", "integer", "Number shared by variants of one model (sizes, colours)"),
        optional("sellstartdate", "date", "First day the product was sold"),
        optional("sellenddate", "date", "Last day of sale; empty = still sold"),
        optional("discontinueddate", "date", "Day it was discontinued"),
        optional("productnumber", "text", "Article number, shown in Product lookup"),
        optional("color", "text", "Colour"),
        optional("safetystocklevel", "number", "Safety stock set in the source system; for comparison only"),
        optional("reorderpoint", "number", "Reorder point set in the source system; for comparison only"),
    )),
    Table("customers", "One row per customer.", ("customerid",), (
        Column("customerid", "integer", "Unique customer number"),
        Column("territoryid", "integer", "Sales territory of the customer"),
        Column("customer_type", "text", "`Store` = business that buys to resell, `Individual` = end customer",
               allowed=("Store", "Individual")),
    )),
    Table("inventory", "Stock on hand at one moment, one row per product and location. Take it right after the last order date.",
          ("productid", "locationid"), (
        Column("productid", "integer", "Product, as in `products`"),
        Column("locationid", "integer", "Warehouse or location number; use 1 if there is only one"),
        Column("quantity", "number", "Units on hand. Values below 0 are set to 0"),
        optional("location_name", "text", "Name of the location"),
        optional("shelf", "text", "Shelf"),
        optional("bin", "integer", "Bin number"),
    )),
    Table("territories", "One row per sales territory. Use a single one if the business has none.", ("territoryid",), (
        Column("territoryid", "integer", "Unique territory number"),
        Column("name", "text", "Name"),
    )),
    Table("lead_times", "Observed replenishment times, at most one row per product. Products without a row use "
          "`daystomanufacture` + 14 days.", ("productid",), (
        Column("productid", "integer", "Product, as in `products`"),
        Column("production_days_p50", "number", "In-house: median days from start to end of production", nullable=True),
        Column("production_days_p90", "number", "In-house: 90th percentile of the same", nullable=True),
        Column("vendor_lead_days", "number", "Purchased: median days from order to arrival", nullable=True),
        optional("late_share", "number", "Share of production orders finished late, 0 to 1"),
        optional("vendors", "number", "Number of vendors"),
    ), required=False),
)}


def _filled(series: pd.Series) -> pd.Series:
    """The values that are not empty, as trimmed text."""
    text = series.dropna().astype(str).str.strip()
    return text[text != ""]


def _wrong(values: pd.Series, column: Column) -> pd.Series:
    if column.allowed:
        return values[~values.isin(column.allowed)]
    if column.type in ("integer", "number"):
        numbers = pd.to_numeric(values, errors="coerce")
        bad = numbers.isna() | numbers.isin([float("inf"), float("-inf")])
        return values[bad | (numbers % 1 != 0)] if column.type == "integer" else values[bad]
    if column.type == "date":
        iso = values.str.fullmatch(DATE)
        return values[~iso | pd.to_datetime(values.str[:10], format="%Y-%m-%d", errors="coerce").isna()]
    if column.type == "flag":
        return values[~values.str.lower().isin(FLAGS)]
    return values.iloc[:0]


def problems(name: str, df: pd.DataFrame) -> list[str]:
    """Everything in `df` that breaks the contract of table `name`, as sentences. An empty list means it is valid."""
    table, found = TABLES[name], []
    if df.empty:
        return [f"{name}: the table is empty"]
    for column in table.columns:
        if column.name not in df:
            if column.required:
                found.append(f"{name}.{column.name}: the column is missing")
            continue
        values = _filled(df[column.name])
        if not column.nullable and len(values) < len(df):
            found.append(f"{name}.{column.name}: {len(df) - len(values):,} empty values")
        wrong = _wrong(values, column)
        if len(wrong):
            kind = " or ".join(column.allowed) or {"date": "a date like 2024-01-31", "flag": "1 or 0"}.get(column.type, f"a valid {column.type}")
            found.append(f"{name}.{column.name}: {len(wrong):,} values are not {kind}, for example {wrong.iloc[0][:40]!r}")
    if name == "sales" and "onlineorderflag" in df and len(flags := _filled(df["onlineorderflag"]).str.lower()):
        if flags.isin(["1", "true", "t"]).all():
            found.append("sales.onlineorderflag: there are no reseller orders. The demand model learns from them and cannot be "
                         "trained on online orders alone")
    if set(table.key) <= set(df.columns):
        repeated = int(df.drop_duplicates().duplicated(subset=list(table.key)).sum())     # cleaning drops exact copies
        if repeated:
            found.append(f"{name}: {repeated:,} rows repeat the key {', '.join(table.key)}")
    return found


def missing_tables(names) -> list[str]:
    return [f"{t.name}: the table is missing" for t in TABLES.values() if t.required and t.name not in names]


def complete(name: str, df: pd.DataFrame) -> pd.DataFrame:
    """Add the optional columns the source does not have. Existing columns are never changed."""
    missing = {c.name: c.default for c in TABLES[name].columns if not c.required and c.name not in df}
    return df.assign(**missing) if missing else df


def markdown() -> str:
    lines = []
    for t in TABLES.values():
        lines += [f"### {t.name}" + ("" if t.required else " (optional)"), "", t.about, "", f"Key: `{'`, `'.join(t.key)}`", "",
                  "| Column | Type | Required | May be empty | Meaning |", "|---|---|---|---|---|"]
        lines += [f"| `{c.name}` | {c.type} | {'yes' if c.required else 'no'} | {'yes' if c.nullable else 'no'} | {c.about} |"
                  for c in t.columns] + [""]
    return "\n".join(lines)


if __name__ == "__main__":
    print(markdown())
