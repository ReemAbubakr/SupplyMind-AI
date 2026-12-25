"""
Write reports/metrics_summary.md: the headline numbers of the current results in one place.

Everything is read from the files of the latest pipeline run, so the documentation can point here instead of
repeating numbers by hand. Values that a run did not produce are shown as "not available".

    python -m scripts.build_metrics_summary
"""

from __future__ import annotations

import json
from datetime import datetime

import pandas as pd

from config.config import ARTIFACT_DIR, OUTPUT_DIR, PROCESSED_DIR
from models.utils import write_report

MISSING = "not available"
MODULES = ["forecasting", "inventory", "segmentation", "recommendation"]
MODELS = {"demand_forecaster": "Demand forecast", "customer_segmentation": "Customer segments",
          "product_recommender": "Product recommendations"}


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def pick(source, *keys):
    """Nested value, or None when any level is missing."""
    for key in keys:
        source = source.get(key) if isinstance(source, dict) else None
    return source


def pct(value, digits: int = 1) -> str:
    return MISSING if value is None or pd.isna(value) else f"{value:.{digits}%}"


def num(value, pattern: str = ",.0f") -> str:
    return MISSING if value is None or pd.isna(value) else format(value, pattern)


def headline(m: dict) -> list[tuple[str, str, str, str]]:
    """(area, measure, result, compared with)."""
    fc, inv, seg, rec = (m[name] for name in MODULES)
    n = rec.get("top_n", 5)
    hybrid, popular = (pick(rec, "evaluation", method) or {} for method in ("Hybrid", "Popularity"))
    churn = seg.get("churn") or {}
    return [
        ("Forecast", "Error on held-out months (WAPE)", pct(pick(fc, "test", "WAPE")),
         f"repeat last month: {pct(pick(fc, 'naive_test', 'WAPE'))}"),
        ("Forecast", "Share of demand inside the forecast range", pct(fc.get("interval_coverage_test")), "target: 80%"),
        ("Forecast", "Mean width of the range (units)", num(fc.get("interval_width_test"), ",.1f"), ""),
        ("Inventory", "Service level in the backtest", pct(pick(inv, "service_level_backtest", "achieved")),
         f"target: {pct(pick(inv, 'service_level_backtest', 'target'))}"),
        ("Inventory", "Recommended orders", f"${num(inv.get('total_order_value'))}" if inv else MISSING,
         f"{num(inv.get('high_priority'))} high-priority actions"),
        ("Churn", "Ranking quality (AUC, out of time)", num(churn.get("auc_model_all"), ".3f"),
         f"recency rule: {num(churn.get('auc_rule_best_all'), '.3f')}"),
        ("Churn", "Customers scored 0.8 or higher who left", pct(churn.get("precision_at_0.8_model_all")),
         f"all customers: {pct(churn.get('test_churn_rate'))}"),
        ("Recommendations", f"Product page, bought item in the top {n}", pct(hybrid.get(f"basket_hit@{n}")),
         f"bestsellers: {pct(popular.get(f'basket_hit@{n}'))}"),
        ("Recommendations", f"Next order, new products only, top {n}", pct(hybrid.get(f"next_purchase_new_hit@{n}")),
         f"bestsellers: {pct(popular.get(f'next_purchase_new_hit@{n}'))}"),
        ("Segments", "Stability (bootstrap ARI, 1 = identical)", num(pick(seg, "stability", "bootstrap_ari_mean"), ".2f"), ""),
    ]


def limitations(m: dict) -> list[str]:
    """Warnings that follow from the numbers, then the ones that always apply."""
    fc, inv, seg, rec = (m[name] for name in MODULES)
    out = []
    coverage = fc.get("interval_coverage_test")
    if coverage is not None and abs(coverage - 0.8) > 0.1:
        out.append(f"Forecast ranges are too {'wide' if coverage > 0.8 else 'narrow'}: they covered {pct(coverage)} instead of 80%.")
    achieved, target = (pick(inv, "service_level_backtest", k) for k in ("achieved", "target"))
    if achieved is not None and achieved < target:
        out.append(f"The backtested service level is below its target ({pct(achieved)} vs {pct(target)}).")
    gaps = [c for c in pick(seg, "churn", "calibration") or [] if abs(c["predicted"] - c["observed"]) > 0.15]
    if gaps:
        worst = max(gaps, key=lambda c: c["customers"])
        out.append(f"Churn scores rank customers but are not probabilities: {worst['customers']:,} customers scored around "
                   f"{worst['predicted']:.0%}, and {worst['observed']:.0%} of them left.")
    n = rec.get("top_n", 5)
    new = [pick(rec, "evaluation", k, f"next_purchase_new_hit@{n}") for k in ("Hybrid", "Popularity")]
    if None not in new and new[0] <= new[1]:
        out.append("For products a customer has not bought before, the recommender is no better than showing bestsellers.")
    return out + [
        "Stock levels are a fixed snapshot in AdventureWorks, so order and excess values are illustrative.",
        "AdventureWorks is sample data; results on a real business will differ.",
    ]


def build() -> list[str]:
    m = {name: read_json(OUTPUT_DIR / name / "metrics.json") for name in MODULES}
    health = read_json(OUTPUT_DIR / "monitoring" / "health.json")
    validation = read_json(OUTPUT_DIR / "monitoring" / "validation.json")
    sales = PROCESSED_DIR / "sales.csv"
    last_order = pd.read_csv(sales, usecols=["orderdate"])["orderdate"].max() if sales.exists() else MISSING
    versions = [(label, read_json(ARTIFACT_DIR / f"{name}.json")) for name, label in MODELS.items()]
    checks = health.get("checks", [])

    return [
        "# Metrics Summary",
        "",
        "Generated by `scripts/build_metrics_summary.py` on every pipeline run. Do not edit: changes are overwritten.",
        "",
        f"- Created: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Last order in the data: {str(last_order)[:10]}",
        f"- Forecast month: {str(m['forecasting'].get('forecast_month', MISSING))[:7]}, tested on origins "
        f"{' to '.join(str(d)[:7] for d in m['forecasting'].get('test_period', [MISSING]))}",
        f"- Churn: data up to {pick(m['segmentation'], 'churn', 'data_end') or MISSING}",
        f"- Data validation: {validation['passed']} of {validation['checks']} checks passed, {validation['errors']} errors, "
        f"{validation['warnings']} warnings" if validation else f"- Data validation: {MISSING}",
        "",
        "## Results",
        "",
        "| Area | Measure | Result | Compared with |",
        "|---|---|---:|---|",
        *(f"| {a} | {b} | {c} | {d} |" for a, b, c, d in headline(m)),
        "",
        "## Models",
        "",
        "| Model | Version | Trained |",
        "|---|---|---|",
        *(f"| {label} | {'v' + str(meta['model_version']) if meta.get('model_version') else MISSING} | "
          f"{str(meta.get('trained_at', MISSING)).replace('T', ' ')} |" for label, meta in versions),
        "",
        "## Health checks",
        "",
        *([f"- {c['status'].upper()}: {c['check'].replace('_', ' ')} ({c['detail']})" for c in checks] or [f"- {MISSING}"]),
        "",
        "## Warnings and limitations",
        "",
        *(f"- {line}" for line in limitations(m)),
    ]


def main() -> None:
    write_report("metrics_summary.md", build())


if __name__ == "__main__":
    main()
