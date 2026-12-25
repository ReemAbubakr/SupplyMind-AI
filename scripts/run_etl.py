"""
Extract the canonical tables from the configured source (DATA_SOURCE) into database/data/raw/.

    python -m scripts.run_etl                 # all tables
    python -m scripts.run_etl --only sales    # one table

Nothing is replaced unless every table follows the contract (docs/Data_Contract.md).
"""

import argparse

from config.config import DATA_SOURCE
from ingestion import get_connector
from ingestion.publish import publish


def main(only: str | None = None):
    print(f"Source: {DATA_SOURCE}")
    with get_connector(DATA_SOURCE) as connector:
        publish(connector, only)
    print("\nETL completed successfully!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", help="table name, e.g. sales, products")
    main(parser.parse_args().only)
