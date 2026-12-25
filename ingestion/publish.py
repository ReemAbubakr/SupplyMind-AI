"""Write the canonical tables to database/data/raw/: all of them after every check passed, or none."""

from __future__ import annotations

import json
import shutil

import pandas as pd

from config.config import RAW_DIR
from ingestion import Connector
from ingestion.contract import TABLES, missing_tables, problems


class ContractError(SystemExit):
    """The source does not deliver what the contract asks for. Ends a run with the list of problems."""

    def __init__(self, found: list[str]):
        super().__init__("The input data does not follow the contract (docs/Data_Contract.md):\n"
                         + "\n".join(f"  - {p}" for p in found))


def check_source(name: str) -> None:
    """Results, model versions and decisions of two sources must not mix, because their product numbers overlap."""
    marker = RAW_DIR / "source.json"
    if marker.exists():
        present = json.loads(marker.read_text(encoding="utf-8")).get("source")
    else:                               # extracts from before the marker existed
        present = "adventureworks" if (RAW_DIR / "sales.csv").exists() else None
    if present and present != name:
        raise SystemExit(f"This project folder holds data from '{present}', but DATA_SOURCE is '{name}'. Use a separate copy of "
                         "the project with its own database for each source (docs/Data_Contract.md).")


def publish(connector: Connector, only: str | None = None) -> dict[str, int]:
    """Extract, check and save. Returns the number of rows per table."""
    check_source(connector.name)
    names = connector.tables()
    if only:
        if only not in names:
            raise SystemExit(f"'{only}' is not a table of {connector.name}. Available: {', '.join(names)}")
        names = [only]
    incoming, found, rows = RAW_DIR / "incoming", [] if only else missing_tables(names), {}
    if found:
        raise ContractError(found)
    shutil.rmtree(incoming, ignore_errors=True)
    incoming.mkdir(parents=True)
    try:
        for name in names:
            path = incoming / f"{name}.csv"
            df = connector.extract(name)
            df.to_csv(path, index=False)
            found += problems(name, pd.read_csv(path, dtype=str))       # what the pipeline will read, not what is in memory
            rows[name] = len(df)
            print(f"{name}: {len(df):,} rows")
        if found:
            raise ContractError(found)
        for name in names:
            (incoming / f"{name}.csv").replace(RAW_DIR / f"{name}.csv")
    finally:
        shutil.rmtree(incoming, ignore_errors=True)
    if not only:
        for name in set(TABLES) - set(names):       # an optional table the source no longer has
            (RAW_DIR / f"{name}.csv").unlink(missing_ok=True)
    (RAW_DIR / "source.json").write_text(json.dumps({"source": connector.name}), encoding="utf-8")
    return rows
