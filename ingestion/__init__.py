"""Data sources. Each connector turns one system into the canonical tables of `ingestion.contract`."""

from __future__ import annotations

from typing import Protocol

import pandas as pd


class Connector(Protocol):
    name: str

    def __enter__(self) -> "Connector": ...

    def __exit__(self, *exc) -> None: ...

    def tables(self) -> list[str]:
        """The canonical tables this source delivers."""

    def extract(self, table: str) -> pd.DataFrame:
        """One canonical table. Read-only: a connector never writes to the source."""


def get_connector(name: str) -> Connector:
    if name == "adventureworks":
        from ingestion.adventureworks import AdventureWorks
        return AdventureWorks()
    if name == "csv":
        from ingestion.csv_files import CsvFiles
        return CsvFiles()
    raise SystemExit(f"Unknown DATA_SOURCE '{name}'. Use adventureworks or csv.")
