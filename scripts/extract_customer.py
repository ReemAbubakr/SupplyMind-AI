from scripts.etl import ETL


def main():
    etl = ETL()

    df = etl.extract("database/sql/extract_customers.sql")

    print(df.head())
    print(f"\nRows: {len(df)}")

    etl.save_csv(df, "database/data/raw/customers.csv")

    etl.close()


if __name__ == "__main__":
    main()