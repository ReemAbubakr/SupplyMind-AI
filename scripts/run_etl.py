from pathlib import Path
from scripts.etl import ETL


def main():
    etl = ETL()

    sql_folder = Path("database/sql")
    output_folder = Path("database/data/raw")

    sql_files = sorted(sql_folder.glob("*.sql"))

    if not sql_files:
        print("No SQL files found.")
        return

    for sql_file in sql_files:
        print(f"\nRunning {sql_file.name}...")

        df = etl.extract(sql_file)

        output_name = sql_file.stem.replace("extract_", "") + ".csv"
        output_path = output_folder / output_name

        etl.save_csv(df, output_path)

        print(f"Rows exported: {len(df)}")

    etl.close()

    print("\nETL completed successfully!")


if __name__ == "__main__":
    main()