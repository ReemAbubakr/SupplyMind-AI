"""
CSV connector: canonical tables from files that another system exported.

    DATA_SOURCE=csv
    DATA_SOURCE_DIR=C:/exports        # sales.csv, products.csv, customers.csv, inventory.csv, territories.csv
                                      # and, if known, lead_times.csv (UTF-8, comma separated, decimal point)

If the export uses other names, put a mapping.json next to the files. It renames; it does not convert values:

    {"sales": {"file": "order_lines.csv", "columns": {"orderdate": "Order Date", "orderqty": "Qty"}}}
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from config.config import DATA_SOURCE_DIR
from ingestion.contract import TABLES


class CsvFiles:
    name = "csv"

    def __init__(self, folder: str | Path | None = None):
        folder = folder or DATA_SOURCE_DIR
        if not folder:
            raise SystemExit("DATA_SOURCE=csv needs DATA_SOURCE_DIR: the folder with the exported files.")
        self.folder = Path(folder)
        if not self.folder.is_dir():
            raise SystemExit(f"DATA_SOURCE_DIR is not a folder: {self.folder}")
        self.mapping = self._mapping()

    def _mapping(self) -> dict:
        path = self.folder / "mapping.json"
        if not path.exists():
            return {}
        try:
            mapping = json.loads(path.read_text(encoding="utf-8-sig"))
            unknown = [t for t in mapping if t not in TABLES] + [
                f"{t}.{c}" for t, m in mapping.items() if t in TABLES
                for c in m.get("columns", {}) if c not in {x.name for x in TABLES[t].columns}]
        except (ValueError, AttributeError, TypeError) as exc:
            raise SystemExit(f"{path} is not a valid mapping: {exc}") from exc
        if unknown:
            raise SystemExit(f"{path} names tables or columns that are not in the contract: {', '.join(unknown)}")
        return mapping

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def _file(self, table: str) -> Path:
        return self.folder / self.mapping.get(table, {}).get("file", f"{table}.csv")

    def tables(self) -> list[str]:
        return sorted(t for t in TABLES if self._file(t).is_file())

    def extract(self, table: str) -> pd.DataFrame:
        """The columns of the contract, as text exactly as exported. Other columns are left out."""
        path = self._file(table)
        try:
            df = pd.read_csv(path, dtype=str, encoding="utf-8-sig", skipinitialspace=True)
        except (ValueError, pd.errors.ParserError) as exc:         # includes a wrong encoding and an empty file
            raise SystemExit(f"{path} could not be read as a UTF-8 CSV file: {exc}") from exc
        df.columns = df.columns.str.strip()
        names = {source: canonical for canonical, source in self.mapping.get(table, {}).get("columns", {}).items()}
        absent = [source for source in names if source not in df]
        if absent:
            raise SystemExit(f"mapping.json expects columns that {path.name} does not have: {', '.join(absent)}")
        df = df.drop(columns=[c for c in names.values() if c in df and c not in names]).rename(columns=names)
        df = df.rename(columns={c: c.lower() for c in df if c.lower() not in df})
        return df[[c.name for c in TABLES[table].columns if c.name in df]]
