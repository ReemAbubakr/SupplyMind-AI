from scripts.etl import ETL


def main():
    etl = ETL()

    df = etl.extract("database/sql/extract_territories.sql")

    print(df.head())
    print(f"\nRows: {len(df)}")

    etl.save_csv(df, "database/data/raw/territories.csv")

    etl.close()


if __name__ == "__main__":
    main()