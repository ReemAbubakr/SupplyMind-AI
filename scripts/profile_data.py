from pathlib import Path
import pandas as pd

DATA_DIR = Path("database/data/processed")


def profile(file):

    df = pd.read_csv(file)

    print("\n")
    print("=" * 70)
    print(file.name)
    print("=" * 70)

    print("Rows:", len(df))
    print("Columns:", len(df.columns))

    print("\nData Types")
    print(df.dtypes)

    print("\nMissing Values")
    print(df.isnull().sum())

    print("\nDuplicates")
    print(df.duplicated().sum())

    print("\nSummary")
    print(df.describe(include="all"))


def main():

    for file in DATA_DIR.glob("*.csv"):
        profile(file)


if __name__ == "__main__":
    main()