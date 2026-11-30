"""Shared helpers for the SupplyMind-AI models."""

import json
import pickle
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from config.config import ARTIFACT_DIR, OUTPUT_DIR, REPORTS_DIR


def wape(actual, predicted) -> float:
    """Weighted absolute percentage error: sum|a-p| / sum|a| (safe with zeros)."""
    actual, predicted = np.asarray(actual, float), np.asarray(predicted, float)
    denominator = np.abs(actual).sum()
    return float(np.abs(actual - predicted).sum() / denominator) if denominator else float("nan")


def regression_metrics(actual, predicted) -> dict:
    return {
        "MAE": float(mean_absolute_error(actual, predicted)),
        "RMSE": float(np.sqrt(mean_squared_error(actual, predicted))),
        "R2": float(r2_score(actual, predicted)),
        "WAPE": wape(actual, predicted),
    }


def output_path(module: str, filename: str) -> Path:
    folder = OUTPUT_DIR / module
    folder.mkdir(parents=True, exist_ok=True)
    return folder / filename


def save_output(df: pd.DataFrame, module: str, filename: str) -> Path:
    path = output_path(module, filename)
    df.to_csv(path, index=False)
    print(f"Saved {path} ({len(df):,} rows)")
    return path


def save_model(model, name: str, metadata: dict | None = None) -> Path:
    """Pickle a trained model plus a JSON sidecar with its metadata."""
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    path = ARTIFACT_DIR / f"{name}.pkl"
    with open(path, "wb") as f:
        pickle.dump(model, f)
    meta = {"name": name, "trained_at": datetime.now().isoformat(timespec="seconds"), **(metadata or {})}
    (ARTIFACT_DIR / f"{name}.json").write_text(json.dumps(meta, indent=2, default=str))
    return path


def load_model(name: str):
    with open(ARTIFACT_DIR / f"{name}.pkl", "rb") as f:
        return pickle.load(f)


def save_metrics(module: str, metrics: dict) -> None:
    """Machine-readable metrics for the dashboard: outputs/<module>/metrics.json."""
    output_path(module, "metrics.json").write_text(json.dumps(metrics, indent=2, default=str))


def write_report(filename: str, lines: list[str]) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / filename
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report: {path.relative_to(REPORTS_DIR.parent)}")
    return path


def df_to_markdown(df: pd.DataFrame, floatfmt: str = ".3f") -> str:
    return df.to_markdown(index=False, floatfmt=floatfmt)
