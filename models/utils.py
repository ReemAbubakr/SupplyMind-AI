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


REGISTRY_DIR = ARTIFACT_DIR / "registry"


def save_model(model, name: str, metadata: dict | None = None) -> Path:
    """
    Save a trained model as a new version and make it the current one.

        artifacts/registry/<name>/v<N>/model.pkl + metadata.json   every version, never overwritten
        artifacts/registry/<name>/versions.json                    index: version, trained_at, metrics
        artifacts/<name>.pkl + <name>.json                         current version (what the pipeline,
                                                                   dashboard and API load)
    """
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    model_dir = REGISTRY_DIR / name
    model_dir.mkdir(parents=True, exist_ok=True)
    index_path = model_dir / "versions.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else []
    # Count folders too: an interrupted run can leave a version folder that is not in the index.
    used = [v["model_version"] for v in index]
    used += [int(p.name[1:]) for p in model_dir.glob("v*") if p.name[1:].isdigit()]
    version = max(used, default=0) + 1

    # registry keys come last so model metadata can never overwrite them
    meta = {"name": name, **(metadata or {}), "model_version": version,
            "trained_at": datetime.now().isoformat(timespec="seconds")}
    version_dir = model_dir / f"v{version}"
    version_dir.mkdir()
    payload = pickle.dumps(model)
    for target in (version_dir / "model.pkl", ARTIFACT_DIR / f"{name}.pkl"):
        target.write_bytes(payload)
    meta_text = json.dumps(meta, indent=2, default=str)
    (version_dir / "metadata.json").write_text(meta_text)
    (ARTIFACT_DIR / f"{name}.json").write_text(meta_text)

    summary = {k: v for k, v in meta.items() if isinstance(v, (int, float, str)) and k != "name"}
    index.append(summary)
    index_path.write_text(json.dumps(index, indent=2, default=str))
    return ARTIFACT_DIR / f"{name}.pkl"


def load_model(name: str, version: int | None = None):
    """Current version by default, or a specific registered version."""
    path = ARTIFACT_DIR / f"{name}.pkl" if version is None else REGISTRY_DIR / name / f"v{version}" / "model.pkl"
    with open(path, "rb") as f:
        return pickle.load(f)


def model_metadata(name: str) -> dict:
    path = ARTIFACT_DIR / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else {}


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
