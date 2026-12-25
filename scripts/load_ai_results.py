"""
Write all model outputs into the `ai` schema of the AdventureWorks database
(design: database/erd/ai_erd.dml, DDL: database/sql/ai_schema.sql).

Each run replaces the previous results (latest-run semantics): the ai
tables are truncated and reloaded inside one transaction.

    python -m scripts.load_ai_results
"""

import json
from datetime import datetime

import pandas as pd
from psycopg2.extras import execute_values

from config.config import ARTIFACT_DIR, OUTPUT_DIR, SQL_DIR
from database.connection import get_connection

AI_TABLES = [
    "aialert", "productrecommendation", "customersegment", "inventoryrecommendation",
    "demandforecast", "modelfeature", "featurestore", "modelmetric", "prediction", "aimodel",
]

MODELS = {
    "forecasting": ("Demand Forecaster", "Next-month demand per product",
                    "LightGBM per sales channel (Poisson), rolling-origin backtest", "demand_forecaster"),
    "inventory": ("Inventory Optimizer", "Safety stock, reorder point and EOQ recommendations",
                  "Statistical inventory policy (z-score safety stock + EOQ)", None),
    "segmentation": ("Customer Segmenter", "Behavioural customer segments and churn risk",
                     "K-Means segments + churn model per customer type", "customer_segmentation"),
    "recommendation": ("Product Recommender", "Frequently bought together / next purchase",
                       "Item-item CF blended with recent popularity", "product_recommender"),
}


def read(module: str, filename: str) -> pd.DataFrame:
    path = OUTPUT_DIR / module / filename
    if not path.exists():
        raise FileNotFoundError(f"{path} missing — run the models first.")
    return pd.read_csv(path)


def metrics_for(module: str) -> dict:
    return json.loads((OUTPUT_DIR / module / "metrics.json").read_text())


def flatten(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            out[key] = v
    return out


def insert(cur, table: str, columns: list, rows: list):
    if rows:
        execute_values(cur, f"INSERT INTO ai.{table} ({', '.join(columns)}) VALUES %s", rows, page_size=2000)


def none_if_nan(v):
    return None if pd.isna(v) else v


def main():
    now = datetime.now()
    version = now.strftime("%Y.%m.%d")

    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute((SQL_DIR / "ai_schema.sql").read_text())
            cur.execute(f"TRUNCATE {', '.join('ai.' + t for t in AI_TABLES)} RESTART IDENTITY CASCADE")

            model_ids, prediction_ids = {}, {}
            for module, (name, purpose, algorithm, artifact) in MODELS.items():
                trained, model_version = now, version
                if artifact and (ARTIFACT_DIR / f"{artifact}.json").exists():
                    meta = json.loads((ARTIFACT_DIR / f"{artifact}.json").read_text())
                    trained = meta["trained_at"]
                    # same version number as the model registry and the API
                    model_version = f"v{meta['model_version']}" if meta.get("model_version") else version
                cur.execute(
                    "INSERT INTO ai.aimodel (name, purpose, algorithm, version, status, trainingdate, lastinference) "
                    "VALUES (%s, %s, %s, %s, 'Active', %s, %s) RETURNING modelid",
                    (name, purpose, algorithm, model_version, trained, now),
                )
                model_ids[module] = cur.fetchone()[0]

                metrics = flatten(metrics_for(module))
                insert(cur, "modelmetric", ["modelid", "metricname", "metricvalue", "dataset"],
                       [(model_ids[module], k, float(v), "evaluation") for k, v in metrics.items()])

            def new_prediction(module, prediction_type, confidence=None):
                cur.execute(
                    "INSERT INTO ai.prediction (modelid, predictiontype, confidencescore, status) "
                    "VALUES (%s, %s, %s, 'Completed') RETURNING predictionid",
                    (model_ids[module], prediction_type, confidence),
                )
                return cur.fetchone()[0]

            # --- demand forecast -------------------------------------------------
            forecast = read("forecasting", "demand_forecast.csv")
            pid = new_prediction("forecasting", "DemandForecast", float(forecast["confidence_score"].mean()))
            insert(cur, "demandforecast",
                   ["predictionid", "productid", "forecastdate", "forecastquantity", "lowerbound", "upperbound"],
                   [(pid, int(r.productid), r.forecast_month, float(r.forecast_quantity), float(r.lower_bound),
                     float(r.upper_bound)) for r in forecast.itertuples()])

            # --- features + importance -------------------------------------------
            importance = read("forecasting", "feature_importance.csv")
            insert(cur, "featurestore", ["featurename", "description", "sourcetable", "datatype", "refreshfrequency"],
                   [(f, "Forecasting feature", "scripts/forecasting/demand_features.py", "numeric", "Monthly")
                    for f in importance["feature"]])
            cur.execute("SELECT featureid, featurename FROM ai.featurestore")
            feature_ids = {name: fid for fid, name in cur.fetchall()}
            insert(cur, "modelfeature", ["modelid", "featureid", "importance"],
                   [(model_ids["forecasting"], feature_ids[r.feature], float(r.importance_mae))
                    for r in importance.itertuples()])

            # --- inventory ---------------------------------------------------------
            inventory = read("inventory", "inventory_recommendations.csv")
            actionable = inventory[~inventory["status"].isin(["Component", "Inactive"])]
            pid = new_prediction("inventory", "InventoryRecommendation")
            insert(cur, "inventoryrecommendation",
                   ["predictionid", "productid", "currentstock", "forecastdemand", "recommendedorder", "priority", "reason"],
                   [(pid, int(r.productid), int(r.current_stock), float(r.forecast_demand), int(r.recommended_order),
                     r.priority, r.reason[:500]) for r in actionable.itertuples()])

            alerts = read("inventory", "alerts.csv")
            insert(cur, "aialert", ["predictionid", "alerttype", "severity", "title", "description"],
                   [(pid, r.alert_type, r.severity, r.title[:300], r.description) for r in alerts.itertuples()])

            # --- segments ----------------------------------------------------------
            segments = read("segmentation", "customer_segments.csv")
            pid = new_prediction("segmentation", "CustomerSegment")
            insert(cur, "customersegment",
                   ["predictionid", "customerid", "segmentname", "clusternumber", "lifetimevalue",
                    "purchasefrequency", "recency", "churnrisk"],
                   [(pid, int(r.customerid), r.segment, int(r.cluster), float(r.lifetime_value), float(r.frequency),
                     int(r.recency_days), float(r.churn_risk)) for r in segments.itertuples()])

            # --- product recommendations -------------------------------------------
            recs = read("recommendation", "product_recommendations.csv")
            pid = new_prediction("recommendation", "ProductRecommendation")
            insert(cur, "productrecommendation",
                   ["predictionid", "productid", "recommendedproductid", "recommendationscore", "reason"],
                   [(pid, int(r.productid), int(r.recommended_productid),
                     none_if_nan(r.confidence if r.source == "bought together" else r.similarity), r.reason)
                    for r in recs.itertuples()])

            cur.execute("""
                SELECT 'demandforecast', count(*) FROM ai.demandforecast UNION ALL
                SELECT 'inventoryrecommendation', count(*) FROM ai.inventoryrecommendation UNION ALL
                SELECT 'customersegment', count(*) FROM ai.customersegment UNION ALL
                SELECT 'productrecommendation', count(*) FROM ai.productrecommendation UNION ALL
                SELECT 'aialert', count(*) FROM ai.aialert UNION ALL
                SELECT 'modelmetric', count(*) FROM ai.modelmetric
            """)
            for table, count in cur.fetchall():
                print(f"ai.{table}: {count:,} rows")
    finally:
        conn.close()

    print("AI results loaded into the database.")


if __name__ == "__main__":
    main()
