from pathlib import Path

import pandas as pd

from database.connection import get_connection


class ETL:
    """Run SQL files against AdventureWorks and save the results as CSV."""

    def __init__(self):
        self.conn = get_connection()

    def extract(self, sql_file) -> pd.DataFrame:
        query = Path(sql_file).read_text(encoding="utf-8")

        # Use a plain cursor instead of pd.read_sql, which warns for
        # non-SQLAlchemy connections.
        with self.conn.cursor() as cursor:
            cursor.execute(query)
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

        return pd.DataFrame(rows, columns=columns)

    def save_csv(self, dataframe: pd.DataFrame, output_file):
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        dataframe.to_csv(output_path, index=False)
        print(f"Saved -> {output_path}")

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
