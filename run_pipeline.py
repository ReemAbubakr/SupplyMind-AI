"""
SupplyMind-AI — run the whole pipeline end to end.

    python run_pipeline.py                     # everything (needs PostgreSQL)
    python run_pipeline.py --skip-etl          # start from existing raw CSVs
    python run_pipeline.py --skip-db-load      # don't write results to the ai schema
    python run_pipeline.py --skip-etl --skip-db-load   # no database at all
    python run_pipeline.py --from forecasting  # resume from a stage
    python run_pipeline.py --list              # show stages
    python run_pipeline.py --watch 15          # keep results up to date: check the database
                                               # every 15 minutes, rerun when the data changed

Then open the dashboard:  streamlit run dashboard/app.py
(an open dashboard reloads by itself when a run finishes)
"""

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime

import psycopg2

from config.config import OUTPUT_DIR, RAW_DIR

STAGES = [
    ("etl", "Extract AdventureWorks tables to CSV", "scripts.run_etl"),
    ("process", "Clean raw data", "scripts.process_data"),
    ("validate", "Validate processed data", "scripts.validate_data"),
    ("profile", "Profile processed data", "scripts.profile_data"),
    ("features", "Build feature datasets", "scripts.feature_engineering.build_all_features"),
    ("forecast_dataset", "Build forecasting dataset", "scripts.forecasting.build_forecasting_dataset"),
    ("baselines", "Evaluate forecasting baselines", "scripts.forecasting.evaluate_baselines"),
    ("forecasting", "Train demand forecasting models", "models.forecasting"),
    ("inventory", "Optimise inventory", "models.inventory"),
    ("segmentation", "Segment customers", "models.segmentation"),
    ("recommendation", "Build product recommendations", "models.recommendation"),
    ("monitor", "Check model health", "models.monitoring"),
    ("summary", "Write the metrics summary", "scripts.build_metrics_summary"),
    ("load_db", "Write results to the ai schema", "scripts.load_ai_results"),
]

DB_STAGES = {"etl", "load_db"}

# Written after every successful run; the dashboard watches it to reload.
STATE_FILE = OUTPUT_DIR / "pipeline_state.json"


def run_stage(module_name: str) -> None:
    module = __import__(module_name, fromlist=["main"])
    if module_name == "scripts.run_etl":
        result = module.main(None)
    else:
        result = module.main()
    if module_name == "scripts.validate_data" and result:
        raise SystemExit("Data validation failed — see reports/data_validation.md")


def data_fingerprint() -> str:
    """SHA-256 of the raw extracts: changes whenever any extracted value changes."""
    digest = hashlib.sha256()
    for path in sorted(RAW_DIR.glob("*.csv")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def read_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def write_state(fingerprint: str | None = None) -> None:
    """Tell the dashboard and API that new results are ready. Default fingerprint: the current raw data."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "data_fingerprint": data_fingerprint() if fingerprint is None else fingerprint,
    }, indent=2))


def run_stages(stages) -> None:
    total = time.time()
    for i, (name, description, module_name) in enumerate(stages, start=1):
        print(f"\n{'#' * 70}\n# [{i}/{len(stages)}] {description} ({name})\n{'#' * 70}")
        started = time.time()
        if name == "load_db" and i > 1:
            # The result files are complete, so publish them even if the database write fails. The
            # old fingerprint stays until the run finishes, so --watch retries the failed write.
            write_state(read_state().get("data_fingerprint", ""))
        try:
            run_stage(module_name)
        except psycopg2.OperationalError as exc:
            if name not in DB_STAGES:
                raise
            hint = ("The model results are saved and visible in the dashboard; only the copy in the ai schema "
                    "is missing. Retry with --from load_db." if name == "load_db" and i > 1 else
                    "Check .env, or run without a database: --skip-etl --skip-db-load.")
            raise SystemExit(f"\nPostgreSQL is not available: {exc}\n{hint}") from exc
        except FileNotFoundError as exc:
            raise SystemExit(f"\nStage '{name}' is missing an input: {exc}\n"
                             "Run the earlier stages first (python run_pipeline.py --list).") from exc
        print(f"-> {name} done in {time.time() - started:.1f}s")

    write_state()
    print(f"\nPipeline finished in {time.time() - total:.0f}s. Reports in reports/, outputs in database/data/outputs/.")
    print("Dashboard: streamlit run dashboard/app.py")


def watch(stages, minutes: float) -> None:
    """Re-extract every `minutes`; rerun the other stages only when the data changed."""
    rest = [s for s in stages if s[0] != "etl"]
    print(f"Watching the database every {minutes:g} min. Press Ctrl+C to stop.")
    while True:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        try:
            run_stage("scripts.run_etl")
            if data_fingerprint() == read_state().get("data_fingerprint"):
                print(f"[{stamp}] No data changes since the last run.")
            else:
                print(f"[{stamp}] Data changed: refreshing results...")
                run_stages(rest)
        except (Exception, SystemExit) as exc:   # SystemExit: validation failed / no connection
            print(f"[{stamp}] Refresh failed: {exc}\n"
                  f"The previous results stay in place. Retrying in {minutes:g} min.")
        time.sleep(minutes * 60)


def main():
    # Reports print non-ASCII characters (→, €); on Windows a redirected stdout defaults to cp1252.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-etl", action="store_true", help="use existing database/data/raw/*.csv")
    parser.add_argument("--skip-db-load", action="store_true", help="do not write to the ai schema")
    parser.add_argument("--from", dest="start", choices=[s[0] for s in STAGES], help="first stage to run")
    parser.add_argument("--list", action="store_true", help="list stages and exit")
    parser.add_argument("--watch", type=float, metavar="MINUTES",
                        help="keep running: check the database every MINUTES and rerun when data changed")
    args = parser.parse_args()

    if args.list:
        for name, description, _ in STAGES:
            print(f"{name:18s} {description}")
        return
    if args.watch is not None and (args.skip_etl or args.watch <= 0):
        parser.error("--watch needs a positive number of minutes and cannot be combined with --skip-etl")

    stages = STAGES
    if args.start:
        names = [s[0] for s in STAGES]
        stages = STAGES[names.index(args.start):]
    if args.skip_etl:
        stages = [s for s in stages if s[0] != "etl"]
    if args.skip_db_load:
        stages = [s for s in stages if s[0] != "load_db"]

    try:
        if args.watch is not None:
            watch(stages, args.watch)
        else:
            run_stages(stages)
    except KeyboardInterrupt:
        sys.exit("\nStopped.")


if __name__ == "__main__":
    main()
