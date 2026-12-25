"""
Central configuration for SupplyMind-AI.

Database credentials come from a `.env` file (project root or config/).
Everything else (paths and model parameters) lives here so that every
script reads the same values.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# ==========================================================
# Paths
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Load .env from the project root first, then config/.env (either works).
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "config" / ".env")

DATA_DIR = PROJECT_ROOT / "database" / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
FEATURE_DIR = DATA_DIR / "features"
OUTPUT_DIR = DATA_DIR / "outputs"
SQL_DIR = PROJECT_ROOT / "database" / "sql"

ARTIFACT_DIR = PROJECT_ROOT / "artifacts"          # trained model files (git-ignored)
REPORTS_DIR = PROJECT_ROOT / "reports"             # markdown reports (committed)

# ==========================================================
# Database
# ==========================================================

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "database": os.getenv("DB_NAME", "Adventureworks"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", ""),
    # fail fast instead of hanging when the server is unreachable
    "connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "10")),
}

# ==========================================================
# Data source (ingestion/, docs/Data_Contract.md)
# ==========================================================

DATA_SOURCE = os.getenv("DATA_SOURCE", "").strip().lower() or "adventureworks"    # or "csv"
DATA_SOURCE_DIR = os.getenv("DATA_SOURCE_DIR", "").strip()                         # folder of the CSV exports

# ==========================================================
# Data preparation
# ==========================================================

# AdventureWorks ends abruptly: the last month(s) only contain part of the
# usual orders. Trailing months whose quantity is below this fraction of the
# median of the preceding 6 months are treated as incomplete and excluded
# from modelling.
INCOMPLETE_MONTH_THRESHOLD = 0.6

# ==========================================================
# Demand forecasting
# ==========================================================

FORECAST_TRAIN_FRACTION = 0.70        # chronological split by month
FORECAST_VALIDATION_FRACTION = 0.15   # remaining 15% is the test set
FORECAST_INTERVAL = (0.10, 0.90)      # quantiles for lower/upper bounds
# Training rows are weighted 0.5 ** (age in months / half-life) so the model
# adapts faster when demand shifts. 12 improved every model on both the dev
# and validation windows; None = unweighted.
FORECAST_RECENCY_HALF_LIFE = 12
RANDOM_STATE = 42

# ==========================================================
# Inventory optimisation
# ==========================================================

SERVICE_LEVEL_Z = 1.65                # ~95% cycle service level
PROCUREMENT_LEAD_DAYS = 14            # added to Product.DaysToManufacture
ORDERING_COST = 50.0                  # cost per purchase/production order
HOLDING_COST_RATE = 0.25              # yearly holding cost as % of unit cost
OVERSTOCK_MONTHS_OF_COVER = 6         # more cover than this = overstock
DEMAND_HISTORY_MONTHS = 12            # months used for demand mean/std

# ==========================================================
# Customer segmentation
# ==========================================================

SEGMENT_K_RANGE = range(3, 9)         # candidate cluster counts (scored by silhouette)
SEGMENT_K = 5                         # fixed k for interpretability; None = best silhouette
SILHOUETTE_SAMPLE = 5000
CHURN_HORIZON_DAYS = 180              # churn = no order within this many days

# ==========================================================
# Product recommendation
# ==========================================================

MIN_PAIR_ORDERS = 10                  # min orders containing a product pair
TOP_N_RECOMMENDATIONS = 5
POPULARITY_HALF_LIFE_DAYS = 30        # Hybrid popularity counts recent orders more; None = all-time
REBUY_FOR_STORES = True               # resellers re-order: put their past products first ("Buy again")

# ==========================================================
# Demand forecasting v2 (models/forecasting.py; research in experiments/)
# ==========================================================

# Reseller orders dated the 1st belong to the replenishment cycle of the previous month
# (docs/Database_Analysis.md section 4). False = calendar month of the order date. This is a habit of AdventureWorks,
# so other sources use the calendar month unless RESELLER_DAY1_CLOSES_MONTH=true is set.
DEMAND_REBUCKET_RESELLER_DAY1 = (os.getenv("RESELLER_DAY1_CLOSES_MONTH", "").strip().lower()
                                 or str(DATA_SOURCE == "adventureworks").lower()) == "true"
FORECAST_VALIDATION_ORIGINS = 6       # rolling origins used for every choice (model, intervals)
FORECAST_TEST_ORIGINS = 6             # last origins: final scores only
FORECAST_INTERVAL_ORIGINS = 6         # latest backtest months that calibrate the prediction interval
# Online units: "days" = last month adjusted for the number of days in the month (experiments/run_stage9),
# "naive" = last month unchanged, "gbm" = a second LightGBM
FORECAST_ONLINE = "days"
# LightGBM settings, tuned with Optuna on the 6 origins before validation (experiments/run_stage3c.py)
FORECAST_LGB_PARAMS = dict(n_estimators=450, learning_rate=0.0387, num_leaves=12, min_child_samples=18,
                           colsample_bytree=0.74, reg_lambda=0.065)
