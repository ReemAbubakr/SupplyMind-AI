"""
Model monitoring: runs after the models on every pipeline run.

Appends this run's key metrics to outputs/monitoring/metrics_history.csv
(one row per run, so `--watch` builds a history) and checks model health.
Results go to outputs/monitoring/health.json, are printed, and are shown
on the dashboard. Warnings never stop the pipeline: they tell you when to
look closer.

Checks
    forecast_vs_baseline_recent  model vs the best simple baseline (chosen on validation) on the
                              last 3 evaluated months.
                              Models learn from history, so after a sudden demand
                              shift they lag (AdventureWorks, June 2024): this is
                              the early warning.
    forecast_degradation      test WAPE more than 20% worse than the previous run
    safety_stock              backtested service level more than 2 points below target
    churn_model               churn AUC below 0.60 or not better than the recency rule
    recommendations           hybrid not better than popularity on product pages

    python -m models.monitoring
"""

import json
from datetime import datetime

import pandas as pd

from config.config import OUTPUT_DIR
from models.utils import wape

MONITOR_DIR = OUTPUT_DIR / "monitoring"
HISTORY_PATH = MONITOR_DIR / "metrics_history.csv"
HEALTH_PATH = MONITOR_DIR / "health.json"

RECENT_MONTHS = 3
MAX_DEGRADATION = 0.20
SERVICE_LEVEL_TOLERANCE = 0.02
MIN_CHURN_AUC = 0.60


def read_metrics(module: str) -> dict:
    path = OUTPUT_DIR / module / "metrics.json"
    return json.loads(path.read_text()) if path.exists() else {}


def recent_forecast_scores(months: int = RECENT_MONTHS) -> dict:
    path = OUTPUT_DIR / "forecasting" / "test_predictions.csv"
    if not path.exists():
        return {}
    t = pd.read_csv(path, parse_dates=["forecast_month"])
    recent = t[t["forecast_month"].isin(sorted(t["forecast_month"].unique())[-months:])]
    reference = "prediction_best_baseline" if "prediction_best_baseline" in recent else "prediction_naive"
    return {
        "recent_wape_model": wape(recent["actual"], recent["prediction_model"]),
        "recent_wape_naive": wape(recent["actual"], recent["prediction_naive"]),
        "recent_wape_baseline": wape(recent["actual"], recent[reference]),
    }


def snapshot() -> dict:
    """This run's key metrics in one flat row."""
    fc, inv, seg, rec = (read_metrics(m) for m in ["forecasting", "inventory", "segmentation", "recommendation"])
    evaluation, n = rec.get("evaluation", {}), rec.get("top_n", 5)
    service = inv.get("service_level_backtest", {})
    return {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "forecast_month": fc.get("forecast_month"),
        "forecast_wape": fc.get("test", {}).get("WAPE"),
        "naive_wape": fc.get("naive_test", {}).get("WAPE"),
        **recent_forecast_scores(),
        "interval_coverage": fc.get("interval_coverage_test"),
        "service_level_achieved": service.get("achieved"),
        "service_level_target": service.get("target"),
        "churn_auc_model": seg.get("churn", {}).get("auc_model_all"),
        # the rule in whichever direction ranks better (AUC < 0.5 means it ranks backwards)
        "churn_auc_rule": seg.get("churn", {}).get("auc_rule_best_all", seg.get("churn", {}).get("auc_rule_all")),
        "basket_hit_hybrid": evaluation.get("Hybrid", {}).get(f"basket_hit@{n}"),
        "basket_hit_popularity": evaluation.get("Popularity", {}).get(f"basket_hit@{n}"),
        "next_hit_hybrid": evaluation.get("Hybrid", {}).get(f"next_purchase_hit@{n}"),
    }


def check(name: str, ok, detail: str) -> dict:
    status = "n/a" if ok is None else ("ok" if ok else "warning")
    return {"check": name, "status": status, "detail": detail}


def missing(*values) -> bool:
    return any(v is None or pd.isna(v) for v in values)


def health_checks(row: dict, previous: dict | None = None) -> list[dict]:
    checks = []

    m = row.get("recent_wape_model")
    nv = row.get("recent_wape_baseline", row.get("recent_wape_naive"))
    checks.append(check(
        "forecast_vs_baseline_recent", None if missing(m, nv) else m <= nv,
        "" if missing(m, nv) else
        f"last {RECENT_MONTHS} months WAPE: model {m:.1%} vs best simple baseline {nv:.1%}"
        + ("" if m <= nv else " (demand may have shifted; the model needs a few months to adapt)")))

    cur, prev = row.get("forecast_wape"), (previous or {}).get("forecast_wape")
    checks.append(check(
        "forecast_degradation", None if missing(cur, prev) else cur <= prev * (1 + MAX_DEGRADATION),
        "first run, nothing to compare" if missing(cur, prev) else f"test WAPE {cur:.1%} (previous run {prev:.1%})"))

    got, target = row.get("service_level_achieved"), row.get("service_level_target")
    checks.append(check(
        "safety_stock", None if missing(got, target) else got >= target - SERVICE_LEVEL_TOLERANCE,
        "" if missing(got, target) else f"backtested service level {got:.1%} (target {target:.1%})"))

    auc, rule = row.get("churn_auc_model"), row.get("churn_auc_rule")
    checks.append(check(
        "churn_model", None if missing(auc) else auc >= MIN_CHURN_AUC and (missing(rule) or auc > rule),
        "" if missing(auc) else f"out-of-time AUC {auc:.3f}" + ("" if missing(rule) else f" (recency rule {rule:.3f})")))

    hyb, pop = row.get("basket_hit_hybrid"), row.get("basket_hit_popularity")
    checks.append(check(
        "recommendations", None if missing(hyb, pop) else hyb > pop,
        "" if missing(hyb, pop) else f"product-page hit@5 {hyb:.1%} vs popularity {pop:.1%}"))
    return checks


def main() -> int:
    row = snapshot()
    history = pd.read_csv(HISTORY_PATH) if HISTORY_PATH.exists() else pd.DataFrame()
    previous = history.iloc[-1].to_dict() if len(history) else None
    checks = health_checks(row, previous)

    MONITOR_DIR.mkdir(parents=True, exist_ok=True)
    pd.concat([history, pd.DataFrame([row])], ignore_index=True).to_csv(HISTORY_PATH, index=False)
    HEALTH_PATH.write_text(json.dumps({"run_at": row["run_at"], "checks": checks}, indent=2))

    for c in checks:
        mark = {"ok": "OK  ", "warning": "WARN", "n/a": "--  "}[c["status"]]
        print(f"[{mark}] {c['check']:26s} {c['detail']}")
    warnings = sum(c["status"] == "warning" for c in checks)
    print(f"{warnings} warning(s). History: {HISTORY_PATH.relative_to(OUTPUT_DIR.parent)} ({len(history) + 1} runs)")
    return warnings


if __name__ == "__main__":
    main()
