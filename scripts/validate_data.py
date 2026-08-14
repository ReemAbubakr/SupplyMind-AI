from pathlib import Path
import pandas as pd


RAW_DIR = Path("database/data/raw")


def validate_csv(file_path):
    print(f"\n{'=' * 60}")
    print(file_path.name)
    print('=' * 60)

    df = pd.read_csv(file_path)

    print(f"Rows: {len(df)}")
    print(f"Columns: {len(df.columns)}")

    print("\nMissing Values:")
    print(df.isnull().sum())

    print("\nDuplicate Rows:", df.duplicated().sum())

    print("\nData Types:")
    print(df.dtypes)


def main():
    csv_files = sorted(RAW_DIR.glob("*.csv"))

    if not csv_files:
        print("No CSV files found.")
        return

    for csv in csv_files:
        validate_csv(csv)


if __name__ == "__main__":
    main()