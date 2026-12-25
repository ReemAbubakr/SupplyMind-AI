"""
Clean raw CSVs into database/data/processed/.

Generic cleaning (all tables):
    - strip column names and string values
    - drop exact duplicate rows

Table-specific rules:
    products     unknown colour -> "Unknown", missing category -> "Unassigned",
                 parse dates, booleans -> 0/1
    sales        parse dates, booleans -> 0/1, drop lines with qty <= 0 or
                 negative price, recompute missing line totals
    inventory    negative quantities clipped to 0
    customers    customer_type from the store number, for extracts made before the contract had this column
    territories  nothing extra

Every rule that changes rows is logged, so the effect is visible.
"""

import pandas as pd

from config.config import DATA_SOURCE, PROCESSED_DIR, RAW_DIR
from ingestion.adventureworks import customer_type
from ingestion.contract import TABLES, complete, missing_tables, problems
from ingestion.publish import ContractError, check_source

BOOL_MAP = {"true": 1, "false": 0, "t": 1, "f": 0, "1": 1, "0": 0, "True": 1, "False": 0}


def to_int_flag(series: pd.Series) -> pd.Series:
    """Normalise True/False, t/f or 1/0 columns to 0/1 integers."""
    return series.astype(str).str.strip().map(BOOL_MAP).fillna(0).astype(int)


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = df.columns.str.strip().str.lower()

    for col in df.select_dtypes(include=["object", "string"]):
        df[col] = df[col].str.strip()

    before = len(df)
    df = df.drop_duplicates()
    if before != len(df):
        print(f"  removed {before - len(df)} duplicate rows")

    return df


def clean_products(df: pd.DataFrame) -> pd.DataFrame:
    df["color"] = df["color"].fillna("Unknown")
    for col in ["category", "subcategory"]:
        if col in df:
            df[col] = df[col].fillna("Unassigned")
    for col in ["sellstartdate", "sellenddate", "discontinueddate"]:
        if col in df:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    for col in ["makeflag", "finishedgoodsflag"]:
        if col in df:
            df[col] = to_int_flag(df[col])
    df["is_active"] = df["sellenddate"].isna().astype(int) if "sellenddate" in df else 1
    return df


def clean_sales(df: pd.DataFrame) -> pd.DataFrame:
    df["orderdate"] = pd.to_datetime(df["orderdate"])
    if "onlineorderflag" in df:
        df["onlineorderflag"] = to_int_flag(df["onlineorderflag"])
    if "unitpricediscount" not in df:
        df["unitpricediscount"] = 0.0

    invalid = (df["orderqty"] <= 0) | (df["unitprice"] < 0)
    if invalid.any():
        print(f"  dropped {invalid.sum()} lines with non-positive qty / negative price")
    df = df[~invalid].copy()

    expected_total = df["orderqty"] * df["unitprice"] * (1 - df["unitpricediscount"])
    if "linetotal" not in df:
        df["linetotal"] = expected_total
    else:
        df["linetotal"] = df["linetotal"].fillna(expected_total)
    return df


def clean_inventory(df: pd.DataFrame) -> pd.DataFrame:
    negative = df["quantity"] < 0
    if negative.any():
        print(f"  clipped {negative.sum()} negative stock quantities to 0")
    df["quantity"] = df["quantity"].clip(lower=0)
    return df


def clean_customers(df: pd.DataFrame) -> pd.DataFrame:
    if "customer_type" not in df:
        df["customer_type"] = customer_type(df)
    return df


TABLE_RULES = {
    "products": clean_products,
    "sales": clean_sales,
    "inventory": clean_inventory,
    "customers": clean_customers,
}


def check_contract(csv_files) -> None:
    """Stop before anything is cleaned when an extract cannot be used. Also covers files put there by hand."""
    found = missing_tables({f.stem for f in csv_files})
    for file in csv_files:
        if file.stem in TABLES:
            df = pd.read_csv(file, dtype=str)
            if file.stem == "customers" and "customer_type" not in df and "storeid" in df:
                df["customer_type"] = customer_type(df)
            found += problems(file.stem, df)
    if found:
        raise ContractError(found)


def process(csv_file):
    print(f"\nProcessing {csv_file.name}")
    df = pd.read_csv(csv_file)
    df = clean_dataframe(df)
    if csv_file.stem in TABLES:
        df = complete(csv_file.stem, df)

    rule = TABLE_RULES.get(csv_file.stem)
    if rule:
        df = rule(df)

    output = PROCESSED_DIR / csv_file.name
    df.to_csv(output, index=False)
    print(f"  saved {output} ({len(df)} rows)")
    return df


def main():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    csv_files = sorted(RAW_DIR.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No raw CSVs in {RAW_DIR}. Run the ETL first.")
    check_source(DATA_SOURCE)
    check_contract(csv_files)
    for name in set(TABLES) - {f.stem for f in csv_files}:      # left over from an earlier run
        (PROCESSED_DIR / f"{name}.csv").unlink(missing_ok=True)

    for file in csv_files:
        process(file)

    print("\nProcessing Complete")


if __name__ == "__main__":
    main()
