"""The input contract, the two connectors, and what happens to data that does not fit."""

import json
from pathlib import Path

import pandas as pd
import pytest

from ingestion import contract, get_connector, publish as publishing
from ingestion.adventureworks import SQL, AdventureWorks
from ingestion.csv_files import CsvFiles
from scripts import process_data


@pytest.fixture
def tables():
    """The smallest valid delivery: required columns only."""
    return {
        "sales": pd.DataFrame({"salesorderdetailid": [1, 2], "salesorderid": [1, 1], "orderdate": ["2024-01-31", "2024-02-01"],
                               "customerid": [7, 8], "territoryid": [1, 1], "onlineorderflag": [1, 0], "productid": [5, 5],
                               "orderqty": [2, 3], "unitprice": [10.0, 9.5]}),
        "products": pd.DataFrame({"productid": [5], "name": ["Helmet"], "standardcost": [4.0], "listprice": [10.0],
                                  "daystomanufacture": [0], "makeflag": [0], "finishedgoodsflag": [1]}),
        "customers": pd.DataFrame({"customerid": [7, 8], "territoryid": [1, 1], "customer_type": ["Individual", "Store"]}),
        "inventory": pd.DataFrame({"productid": [5], "locationid": [1], "quantity": [12]}),
        "territories": pd.DataFrame({"territoryid": [1], "name": ["North"]}),
    }


@pytest.fixture
def folders(tmp_path, monkeypatch):
    raw, processed = tmp_path / "raw", tmp_path / "processed"
    monkeypatch.setattr(publishing, "RAW_DIR", raw)
    monkeypatch.setattr(process_data, "RAW_DIR", raw)
    monkeypatch.setattr(process_data, "PROCESSED_DIR", processed)
    monkeypatch.setattr(process_data, "DATA_SOURCE", "csv")
    return raw, processed


def export(tables, folder: Path) -> Path:
    folder.mkdir(exist_ok=True)
    for name, df in tables.items():
        df.to_csv(folder / f"{name}.csv", index=False)
    return folder


# ------------------------------------------------------------------------------- contract

def test_a_minimal_delivery_is_valid(tables):
    assert contract.missing_tables(tables) == []
    assert [p for name, df in tables.items() for p in contract.problems(name, df)] == []


@pytest.mark.parametrize("table, column, value, message", [
    ("sales", "orderdate", "31/01/2024", "date like"), ("sales", "orderdate", "2024-02-30", "date like"),
    ("sales", "orderqty", "two", "valid number"), ("sales", "productid", "SKU-5", "valid integer"),
    ("sales", "productid", "5.5", "valid integer"), ("sales", "unitprice", "9,50", "valid number"),
    ("sales", "unitprice", "inf", "valid number"), ("sales", "onlineorderflag", "yes", "1 or 0"),
    ("sales", "customerid", None, "1 empty values"), ("customers", "customer_type", "B2B", "Store or Individual"),
    ("customers", "customerid", 8, "repeat the key")])
def test_wrong_values_are_named(tables, table, column, value, message):
    df = tables[table].astype(object)
    df.loc[0, column] = value
    found = contract.problems(table, df)
    assert len(found) == 1 and message in found[0] and table in found[0]


def test_missing_columns_tables_and_empty_tables_are_named(tables):
    assert contract.problems("sales", tables["sales"].drop(columns="unitprice")) == ["sales.unitprice: the column is missing"]
    assert contract.problems("sales", tables["sales"].iloc[:0]) == ["sales: the table is empty"]
    assert contract.missing_tables(["sales"]) == [f"{t}: the table is missing" for t in
                                                  ("products", "customers", "inventory", "territories")]       # lead_times is optional


def test_online_orders_alone_are_refused_with_the_reason(tables):
    assert "no reseller orders" in contract.problems("sales", tables["sales"].assign(onlineorderflag="True"))[0]


def test_exact_copies_are_left_to_the_cleaning_step(tables):
    assert contract.problems("customers", pd.concat([tables["customers"]] * 2)) == []


def test_documentation_contains_the_contract():
    text = (Path(__file__).parents[1] / "docs" / "Data_Contract.md").read_text(encoding="utf-8")
    assert contract.markdown().strip() in text, "run: python -m ingestion.contract, and copy it into docs/Data_Contract.md"


# ------------------------------------------------------------------------------- AdventureWorks

class FakeETL:
    def extract(self, path):
        return pd.DataFrame({"customerid": [1, 2], "storeid": [None, 9.0], "territoryid": [1, 1], "table": path.stem})


def test_adventureworks_delivers_every_table_and_derives_the_customer_type():
    source = AdventureWorks()
    source.etl = FakeETL()
    assert set(source.tables()) == set(contract.TABLES)
    assert source.extract("customers")["customer_type"].tolist() == ["Individual", "Store"]
    assert "customer_type" not in source.extract("sales")


def test_adventureworks_queries_only_read():
    for file in SQL.glob("*.sql"):
        sql = "\n".join(line.split("--")[0] for line in file.read_text(encoding="utf-8").splitlines()).upper()
        assert sql.strip().startswith(("SELECT", "WITH")), file.name
        assert not {"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE"} & set(sql.split()), file.name


def test_source_tables_are_named_only_in_the_connector():
    root = Path(__file__).parents[1]
    names = ("production.product", "sales.salesorder", "purchasing.", "production.workorder", "sales.customer")
    for folder in ("scripts", "models", "api", "dashboard"):
        for file in (root / folder).rglob("*.py"):
            assert not any(n in file.read_text(encoding="utf-8").lower() for n in names), file


# ------------------------------------------------------------------------------- CSV files

def test_csv_export_with_other_names_becomes_canonical(tables, tmp_path):
    source = export(tables, tmp_path / "export")
    (source / "sales.csv").unlink()
    tables["sales"].rename(columns={"orderdate": "Order Date", "productid": "ProductID"}).assign(internal="x").to_csv(
        source / "lines.csv", index=False, encoding="utf-8-sig")
    (source / "mapping.json").write_text(json.dumps({"sales": {"file": "lines.csv", "columns": {"orderdate": "Order Date"}}}))
    connector = CsvFiles(source)
    df = connector.extract("sales")
    assert "internal" not in df and df["orderdate"].tolist() == ["2024-01-31", "2024-02-01"] and df["productid"].tolist() == ["5", "5"]
    assert "lead_times" not in connector.tables() and "sales" in connector.tables()


@pytest.mark.parametrize("mapping, message", [
    ("{", "not a valid mapping"), ('{"orders": {}}', "not in the contract: orders"),
    ('{"sales": {"columns": {"price": "P"}}}', "sales.price")])
def test_a_wrong_mapping_is_explained(tables, tmp_path, mapping, message):
    source = export(tables, tmp_path / "export")
    (source / "mapping.json").write_text(mapping)
    with pytest.raises(SystemExit, match=message):
        CsvFiles(source)


def test_a_mapped_column_that_is_absent_is_explained(tables, tmp_path):
    source = export(tables, tmp_path / "export")
    (source / "mapping.json").write_text('{"sales": {"columns": {"orderdate": "Date"}}}')
    with pytest.raises(SystemExit, match="does not have: Date"):
        CsvFiles(source).extract("sales")


def test_unknown_source_and_missing_folder_are_explained(monkeypatch):
    with pytest.raises(SystemExit, match="Unknown DATA_SOURCE"):
        get_connector("odoo")
    with pytest.raises(SystemExit, match="not a folder"):
        CsvFiles("does/not/exist")


# ------------------------------------------------------------------------------- publishing

def test_a_bad_delivery_leaves_the_previous_data_in_place(tables, folders, tmp_path):
    raw, _ = folders
    publishing.publish(CsvFiles(export(tables, tmp_path / "good")))
    before = {f.name: f.read_bytes() for f in raw.glob("*.csv")}
    tables["sales"]["orderqty"] = [99, 99]
    tables["products"]["standardcost"] = ["free"]                                      # one bad table stops all of them
    with pytest.raises(SystemExit, match="products.standardcost"):
        publishing.publish(CsvFiles(export(tables, tmp_path / "bad")))
    assert {f.name: f.read_bytes() for f in raw.glob("*.csv")} == before and not (raw / "incoming").exists()


def test_an_optional_table_that_disappears_is_removed(tables, folders, tmp_path):
    raw, processed = folders
    lead_times = pd.DataFrame({"productid": [5], "production_days_p50": [None], "production_days_p90": [None], "vendor_lead_days": [9]})
    publishing.publish(CsvFiles(export({**tables, "lead_times": lead_times}, tmp_path / "with")))
    process_data.main()
    assert (processed / "lead_times.csv").exists()
    publishing.publish(CsvFiles(export(tables, tmp_path / "without")))
    process_data.main()
    assert not (raw / "lead_times.csv").exists() and not (processed / "lead_times.csv").exists()


def test_two_sources_never_mix(tables, folders, tmp_path):
    raw, _ = folders
    raw.mkdir()
    (raw / "sales.csv").write_text("extracted before the marker existed")
    with pytest.raises(SystemExit, match="separate copy"):
        publishing.publish(CsvFiles(export(tables, tmp_path / "export")))
    assert (raw / "sales.csv").read_text().startswith("extracted")


# ------------------------------------------------------------------------------- cleaning

def test_optional_columns_are_filled_so_later_steps_find_them(tables, folders, tmp_path):
    _, processed = folders
    publishing.publish(CsvFiles(export(tables, tmp_path / "export")))
    process_data.main()
    sales, products = pd.read_csv(processed / "sales.csv"), pd.read_csv(processed / "products.csv")
    assert sales["linetotal"].tolist() == [20.0, 28.5] and sales["unitpricediscount"].tolist() == [0, 0]
    assert products["category"][0] == "Unassigned" and products["is_active"][0] == 1 and pd.isna(products["reorderpoint"][0])


def test_extracts_from_before_the_contract_still_work(tables, folders, monkeypatch):
    raw, processed = folders
    monkeypatch.setattr(process_data, "DATA_SOURCE", "adventureworks")
    tables["customers"] = pd.DataFrame({"customerid": [7, 8], "personid": [1, None], "storeid": [None, 3], "territoryid": [1, 1]})
    export(tables, raw)
    process_data.main()
    assert pd.read_csv(processed / "customers.csv")["customer_type"].tolist() == ["Individual", "Store"]


def test_files_placed_by_hand_are_checked_too(tables, folders):
    raw, processed = folders
    (raw).mkdir()
    (raw / "source.json").write_text('{"source": "csv"}')
    tables["sales"].loc[0, "productid"] = None
    export(tables, raw)
    with pytest.raises(SystemExit, match="sales.productid: 1 empty values"):
        process_data.main()
    assert not list(processed.glob("*.csv"))
