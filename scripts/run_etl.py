"""
Extract every SQL file in database/sql/ into database/data/raw/.

    python -m scripts.run_etl                 # all tables
    python -m scripts.run_etl --only sales    # one table
"""

import argparse

from config.config import RAW_DIR, SQL_DIR
from scripts.etl import ETL


def main(only: str | None = None):
    sql_files = sorted(SQL_DIR.glob("extract_*.sql"))

    if only:
        sql_files = [f for f in sql_files if f.stem == f"extract_{only}"]

    if not sql_files:
        raise FileNotFoundError(f"No matching SQL files in {SQL_DIR}")

    with ETL() as etl:
        for sql_file in sql_files:
            print(f"\nRunning {sql_file.name}...")
            df = etl.extract(sql_file)
            output_path = RAW_DIR / (sql_file.stem.replace("extract_", "") + ".csv")
            etl.save_csv(df, output_path)
            print(f"Rows exported: {len(df)}")

    print("\nETL completed successfully!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="table name, e.g. sales, products")
    main(parser.parse_args().only)
