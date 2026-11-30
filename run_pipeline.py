"""
SupplyMind-AI — run the whole pipeline end to end.

    python run_pipeline.py                     # everything (needs PostgreSQL)
    python run_pipeline.py --skip-etl          # start from existing raw CSVs
    python run_pipeline.py --skip-db-load      # don't write results to the ai schema
    python run_pipeline.py --from forecasting  # resume from a stage
    python run_pipeline.py --list              # show stages

Then open the dashboard:  streamlit run dashboard/app.py
"""

import argparse
import sys
import time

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
    ("load_db", "Write results to the ai schema", "scripts.load_ai_results"),
]

DB_STAGES = {"etl", "load_db"}


def run_stage(module_name: str) -> None:
    module = __import__(module_name, fromlist=["main"])
    if module_name == "scripts.run_etl":
        result = module.main(None)
    else:
        result = module.main()
    if module_name == "scripts.validate_data" and result:
        raise SystemExit("Data validation failed — see reports/data_validation.md")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-etl", action="store_true", help="use existing database/data/raw/*.csv")
    parser.add_argument("--skip-db-load", action="store_true", help="do not write to the ai schema")
    parser.add_argument("--from", dest="start", choices=[s[0] for s in STAGES], help="first stage to run")
    parser.add_argument("--list", action="store_true", help="list stages and exit")
    args = parser.parse_args()

    if args.list:
        for name, description, _ in STAGES:
            print(f"{name:18s} {description}")
        return

    stages = STAGES
    if args.start:
        names = [s[0] for s in STAGES]
        stages = STAGES[names.index(args.start):]
    if args.skip_etl:
        stages = [s for s in stages if s[0] != "etl"]
    if args.skip_db_load:
        stages = [s for s in stages if s[0] != "load_db"]

    total = time.time()
    for i, (name, description, module_name) in enumerate(stages, start=1):
        print(f"\n{'#' * 70}\n# [{i}/{len(stages)}] {description} ({name})\n{'#' * 70}")
        started = time.time()
        try:
            run_stage(module_name)
        except Exception as exc:
            if name in DB_STAGES and "connect" in str(exc).lower():
                print(f"\nCould not connect to PostgreSQL: {exc}\n"
                      "Check .env, or rerun with --skip-etl / --skip-db-load.")
                sys.exit(1)
            raise
        print(f"-> {name} done in {time.time() - started:.1f}s")

    print(f"\nPipeline finished in {time.time() - total:.0f}s. Reports in reports/, outputs in database/data/outputs/.")
    print("Dashboard: streamlit run dashboard/app.py")


if __name__ == "__main__":
    main()
