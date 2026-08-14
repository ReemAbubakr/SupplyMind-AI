from pathlib import Path
import pandas as pd

RAW_DIR = Path("database/data/raw")
PROCESSED_DIR = Path("database/data/processed")

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


def clean_dataframe(df):

    # remove duplicate rows
    df = df.drop_duplicates()

    # remove leading/trailing spaces from column names
    df.columns = df.columns.str.strip()

    # remove leading/trailing spaces from strings
    for col in df.select_dtypes(include="object"):
        df[col] = df[col].str.strip()

    return df


def process(csv_file):

    print(f"\nProcessing {csv_file.name}")

    df = pd.read_csv(csv_file)

    df = clean_dataframe(df)

    output = PROCESSED_DIR / csv_file.name

    df.to_csv(output, index=False)

    print(f"Saved {output}")


def main():

    csv_files = RAW_DIR.glob("*.csv")

    for file in csv_files:
        process(file)

    print("\nProcessing Complete")


if __name__ == "__main__":
    main()