from pathlib import Path
import pandas as pd
from database.connection import get_connection


class ETL:

    def __init__(self):
        self.conn = get_connection()

    def extract(self, sql_file: str):

        sql_path = Path(sql_file)

        with open(sql_path, "r", encoding="utf-8") as f:
            query = f.read()

        return pd.read_sql(query, self.conn)

    def save_csv(self, dataframe, output_file):

        output_path = Path(output_file)

        output_path.parent.mkdir(parents=True, exist_ok=True)

        dataframe.to_csv(output_path, index=False)

        print(f"Saved -> {output_path}")

    def close(self):
        self.conn.close()