"""
Validate the processed datasets and write reports/data_validation.md and outputs/monitoring/validation.json.

Checks:
    - required columns are present and not null
    - primary keys are unique
    - foreign keys point to existing rows
    - numeric ranges make business sense

ERROR checks stop the pipeline (exit code 1); WARN checks are reported only.

    python -m scripts.validate_data
"""

import json
import sys
from datetime import datetime

import pandas as pd

from config.config import OUTPUT_DIR, PROCESSED_DIR, REPORTS_DIR

REQUIRED = {
    "products": ["productid", "name", "standardcost", "listprice"],
    "sales": ["salesorderid", "orderdate", "customerid", "productid", "orderqty", "unitprice"],
    "customers": ["customerid", "territoryid"],
    "inventory": ["productid", "locationid", "quantity"],
    "territories": ["territoryid", "name"],
}

PRIMARY_KEYS = {
    "products": ["productid"],
    "customers": ["customerid"],
    "territories": ["territoryid"],
    "inventory": ["productid", "locationid"],
    "sales": ["salesorderdetailid"],
}

FOREIGN_KEYS = [
    ("sales", "productid", "products", "productid"),
    ("sales", "customerid", "customers", "customerid"),
    ("customers", "territoryid", "territories", "territoryid"),
    ("inventory", "productid", "products", "productid"),
]


def load_all() -> dict[str, pd.DataFrame]:
    tables = {}
    for name in REQUIRED:
        path = PROCESSED_DIR / f"{name}.csv"
        if not path.exists():
            raise FileNotFoundError(f"{path} missing. Run scripts.process_data first.")
        tables[name] = pd.read_csv(path)
    return tables


def run_checks(tables: dict[str, pd.DataFrame]) -> list[dict]:
    results = []

    def add(level, table, check, passed, detail=""):
        results.append(
            {"level": level, "table": table, "check": check,
             "status": "PASS" if passed else "FAIL", "detail": detail}
        )

    # Required columns + nulls
    for table, cols in REQUIRED.items():
        df = tables[table]
        missing = [c for c in cols if c not in df.columns]
        add("ERROR", table, "required columns present", not missing, f"missing: {missing}" if missing else "")
        for col in [c for c in cols if c in df.columns]:
            nulls = int(df[col].isna().sum())
            add("ERROR", table, f"`{col}` not null", nulls == 0, f"{nulls} nulls" if nulls else "")

    # Primary keys
    for table, keys in PRIMARY_KEYS.items():
        df = tables[table]
        if not set(keys) <= set(df.columns):
            continue
        dupes = int(df.duplicated(subset=keys).sum())
        add("ERROR", table, f"primary key {keys} unique", dupes == 0, f"{dupes} duplicates" if dupes else "")

    # Foreign keys
    for child, fk, parent, pk in FOREIGN_KEYS:
        values = tables[child][fk].dropna()
        orphans = int((~values.isin(tables[parent][pk])).sum())
        add("ERROR", child, f"`{fk}` exists in {parent}", orphans == 0, f"{orphans} orphan rows" if orphans else "")

    # Ranges
    sales, products, inventory = tables["sales"], tables["products"], tables["inventory"]
    add("ERROR", "sales", "order quantity > 0", (sales["orderqty"] > 0).all())
    add("ERROR", "sales", "unit price >= 0", (sales["unitprice"] >= 0).all())
    add("ERROR", "products", "list price & cost >= 0",
        ((products["listprice"] >= 0) & (products["standardcost"] >= 0)).all())
    add("ERROR", "inventory", "stock quantity >= 0", (inventory["quantity"] >= 0).all())

    sold = products[products["listprice"] > 0]
    below_cost = int((sold["listprice"] < sold["standardcost"]).sum())
    add("WARN", "products", "list price >= standard cost", below_cost == 0,
        f"{below_cost} products priced below cost" if below_cost else "")

    dates = pd.to_datetime(sales["orderdate"], errors="coerce")
    add("ERROR", "sales", "order dates parse", dates.notna().all())

    never_sold = int((~products["productid"].isin(sales["productid"])).sum())
    add("WARN", "products", "every product has sales", never_sold == 0,
        f"{never_sold} products never sold (components / discontinued)" if never_sold else "")

    return results


def write_report(results: list[dict]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(results)
    failed_errors = df[(df["level"] == "ERROR") & (df["status"] == "FAIL")]
    lines = [
        "# Data Validation Report",
        "",
        f"- Checks run: **{len(df)}**",
        f"- Passed: **{(df['status'] == 'PASS').sum()}**",
        f"- Failed errors: **{len(failed_errors)}**",
        f"- Warnings: **{((df['level'] == 'WARN') & (df['status'] == 'FAIL')).sum()}**",
        "",
        "| Level | Table | Check | Status | Detail |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['level']} | {r['table']} | {r['check']} | {r['status']} | {r['detail']} |")
    (REPORTS_DIR / "data_validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_summary(results: list[dict]) -> None:
    """The same results for the dashboard, the API and the metrics summary."""
    failed = [r for r in results if r["status"] == "FAIL"]
    path = OUTPUT_DIR / "monitoring" / "validation.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "run_at": datetime.now().isoformat(timespec="seconds"), "checks": len(results), "passed": len(results) - len(failed),
        "errors": sum(r["level"] == "ERROR" for r in failed), "warnings": sum(r["level"] == "WARN" for r in failed),
        "failed": failed,
    }, indent=2), encoding="utf-8")


def main() -> int:
    results = run_checks(load_all())
    write_report(results)
    write_summary(results)

    for r in results:
        if r["status"] == "FAIL":
            print(f"[{r['level']}] {r['table']}: {r['check']} -> {r['detail']}")

    errors = [r for r in results if r["level"] == "ERROR" and r["status"] == "FAIL"]
    print(f"\n{len(results)} checks, {len(errors)} errors. Report: reports/data_validation.md")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
