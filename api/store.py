"""
Everything the API serves, loaded once from the pipeline's outputs and model artifacts.

Inference only: nothing here trains a model. When a pipeline run finishes (outputs/pipeline_state.json
changes), the next request reloads the store, so the API always serves the latest results.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from config.config import ARTIFACT_DIR, FEATURE_DIR, OUTPUT_DIR
from models.utils import REGISTRY_DIR, load_model, model_metadata

log = logging.getLogger(__name__)

STATE_FILE = OUTPUT_DIR / "pipeline_state.json"
MODULES = ["forecasting", "inventory", "segmentation", "recommendation"]
ARTIFACTS = {"forecasting": "demand_forecaster", "segmentation": "customer_segmentation",
             "recommendation": "product_recommender"}


class NotReady(RuntimeError):
    """Pipeline outputs are missing: run `python run_pipeline.py` first."""


def _csv(path: Path, **kwargs) -> pd.DataFrame:
    if not path.exists():
        raise NotReady(f"missing {path.name}")
    return pd.read_csv(path, **kwargs)


@dataclass
class Store:
    loaded_state: float | None = None
    forecast: pd.DataFrame = field(default_factory=pd.DataFrame)
    inventory: pd.DataFrame = field(default_factory=pd.DataFrame)
    alerts: pd.DataFrame = field(default_factory=pd.DataFrame)
    customers: pd.DataFrame = field(default_factory=pd.DataFrame)
    products: pd.DataFrame = field(default_factory=pd.DataFrame)
    baskets: pd.DataFrame = field(default_factory=pd.DataFrame)
    recommender: object = None
    metrics: dict = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def _state(self) -> float | None:
        return STATE_FILE.stat().st_mtime if STATE_FILE.exists() else None

    def ensure_loaded(self) -> "Store":
        state = self._state()
        if self.recommender is not None and state == self.loaded_state:
            return self
        with self.lock:
            if self.recommender is None or state != self.loaded_state:
                self._load()
                self.loaded_state = state
        return self

    def _load(self) -> None:
        log.info("Loading pipeline outputs and model artifacts")
        self.forecast = _csv(OUTPUT_DIR / "forecasting" / "demand_forecast.csv").set_index("productid")
        self.inventory = _csv(OUTPUT_DIR / "inventory" / "inventory_recommendations.csv").set_index("productid")
        self.alerts = _csv(OUTPUT_DIR / "inventory" / "alerts.csv")
        self.customers = _csv(OUTPUT_DIR / "segmentation" / "customer_segments.csv").set_index("customerid")
        self.products = _csv(FEATURE_DIR / "products" / "product_features.csv").set_index("productid")
        self.baskets = _csv(FEATURE_DIR / "products" / "order_baskets.csv", parse_dates=["orderdate"]).sort_values("orderdate")
        if not (ARTIFACT_DIR / "product_recommender.pkl").exists():
            raise NotReady("missing product_recommender.pkl")
        self.recommender = load_model("product_recommender")
        self.metrics = {m: json.loads(p.read_text()) for m in MODULES
                        if (p := OUTPUT_DIR / m / "metrics.json").exists()}

    # ---- model information ------------------------------------------------------------------
    def model_info(self, module: str) -> dict:
        meta = model_metadata(ARTIFACTS[module]) if module in ARTIFACTS else {}
        if module == "forecasting":
            name = self.metrics.get("forecasting", {}).get("selected_model", meta.get("model"))
        elif module == "recommendation":
            name = "Hybrid (item-item CF + recent popularity)"
        elif module == "inventory":
            name = "Safety stock / reorder point / EOQ policy"
        else:
            name = "K-Means segments + churn model per customer type"
        return {"module": module, "name": name, "version": meta.get("model_version"),
                "trained_at": meta.get("trained_at")}

    def versions(self, module: str) -> list[dict]:
        path = REGISTRY_DIR / ARTIFACTS.get(module, "") / "versions.json"
        return json.loads(path.read_text()) if module in ARTIFACTS and path.exists() else []

    def product_name(self, pid: int) -> str | None:
        return self.products["name"].get(pid)


store = Store()
