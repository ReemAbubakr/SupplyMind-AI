"""
AdventureWorks connector: the only place that knows its tables and their peculiarities.

- The SQL files in sql/ read the AdventureWorks schemas and name the columns as the contract does.
- Customer type: AdventureWorks has no such column. A customer with a store is a reseller.
- Line totals are a computed column in SQL Server and missing in some PostgreSQL ports: sql/sales.sql computes them.
- Reseller orders dated the 1st belong to the month before (docs/Database_Analysis.md, section 4). This is a rule about
  demand months, not about a column, so it is a setting: config.DEMAND_REBUCKET_RESELLER_DAY1 is on for this source only.
- Newer releases carry the same orders with all dates moved by 11 years. The pipeline reads the dates as they are.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

SQL = Path(__file__).parent / "sql"


def customer_type(customers: pd.DataFrame) -> pd.Series:
    return customers["storeid"].notna().map({True: "Store", False: "Individual"})


class AdventureWorks:
    name = "adventureworks"

    def __enter__(self):
        from scripts.etl import ETL
        self.etl = ETL()
        return self

    def __exit__(self, *exc):
        self.etl.close()

    def tables(self) -> list[str]:
        return sorted(f.stem for f in SQL.glob("*.sql"))

    def extract(self, table: str) -> pd.DataFrame:
        df = self.etl.extract(SQL / f"{table}.sql")
        return df.assign(customer_type=customer_type(df)) if table == "customers" else df
