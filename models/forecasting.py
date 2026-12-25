"""
Phase 6 — Demand Forecasting, version 2

Predict next month's units for every product, with an 80% interval.

What changed from version 1 (models/forecasting_legacy.py) and why: docs/Model_Audit.md and
experiments/README.md. In short:

    demand representation   reseller batches dated the 1st count in the cycle they close;
                            completeness is checked per channel (the end-of-May 2014 reseller
                            batch is missing, so May 2014 is incomplete)
    rows                    every product from its first sale (no 6-month minimum), and until
                            its SellEndDate including the months without sales
    model                   ChannelSplitGBM: global LightGBM for reseller units (own, lifecycle,
                            product, channel and reseller-cycle features) + last month's online
                            units per day; zero-shot foundation models were tested and not adopted
    protocol                rolling origins, retrained each month; validation origins choose the
                            model, test origins only report
    intervals               rolling split-conformal, scaled by volume (models/intervals.py)
    comparison              against the BEST simple baseline, not only Naive, plus the v1 models

Outputs (same files and columns as v1, plus new columns)
    outputs/forecasting/model_comparison.csv, test_predictions.csv, demand_forecast.csv,
    feature_importance.csv, segment_errors.csv, metrics.json
    reports/forecasting_results.md
    artifacts/demand_forecaster.pkl (+ .json metadata)

    python -m models.forecasting
"""

from __future__ import annotations

import logging
import time

import numpy as np
import pandas as pd

from config.config import (
    DEMAND_REBUCKET_RESELLER_DAY1,
    FORECAST_INTERVAL,
    FORECAST_INTERVAL_ORIGINS,
    FORECAST_LGB_PARAMS,
    FORECAST_RECENCY_HALF_LIFE,
)
from models.backtesting import Folds, bootstrap_wape_diff, metrics, run_backtest, segment_table, segments
from models.demand_models import FEATURES, BASELINES, ChannelSplitGBM, add_channel_targets, channel_split_forecaster
from models.forecasting_legacy import backtest_forecaster
from models.intervals import apply_scaled_interval, fit_safety_sigma, fit_scaled_interval, rolling_intervals
from models.utils import df_to_markdown, save_metrics, save_model, save_output, write_report
from scripts.forecasting.demand_features import TARGET, build_features
from scripts.forecasting.demand_panel import PanelConfig, build_panel, load_products

log = logging.getLogger(__name__)

MODEL_NAME = "LightGBM reseller + last-month online"
LEGACY_MODELS = ["HGB-Poisson", "HGB-Poisson-Scaled"]          # v1 candidates (v1 selected HGB-Poisson-Scaled)
SEGMENT_COLUMNS = ["history", "channel", "demand_class", "volume", "category"]


def candidates() -> dict[str, tuple[str, object]]:
    """name -> (type, forecaster). Types: baseline | legacy | ml."""
    out = {name: ("baseline", f) for name, f in BASELINES.items()}
    out.update({f"v1 {m}": ("legacy", backtest_forecaster(m)) for m in LEGACY_MODELS})
    out[MODEL_NAME] = ("ml", channel_split_forecaster())
    return out


def r2(actual, predicted) -> float:
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    ss = ((a - a.mean()) ** 2).sum()
    return float(1 - ((a - p) ** 2).sum() / ss) if ss else float("nan")


def confidence_score(rows: pd.DataFrame) -> np.ndarray:
    """1 / (1 + coefficient of variation of the last 6 months); 0.5 when there is too little history."""
    cv = rows["std6"] / (rows["mean6"] + 1)
    return np.clip(1 / (1 + cv), 0, 1).fillna(0.5).round(3).to_numpy()


def load_panel() -> pd.DataFrame:
    config = PanelConfig(rebucket_reseller_day1=DEMAND_REBUCKET_RESELLER_DAY1)
    panel = build_panel(config)
    df = add_channel_targets(build_features(panel))
    df.attrs.update(panel.attrs)
    return df


def main() -> dict:
    print("=" * 70)
    print("SUPPLYMIND-AI — DEMAND FORECASTING (v2)")
    print("=" * 70)

    df = load_panel()
    folds = Folds.for_panel(df)
    representation = df.attrs.get("representation")
    print(f"Representation: {representation} | rows {len(df):,} | products {df['productid'].nunique()} | "
          f"months {df['month'].min().date()} -> {df['month'].max().date()}")
    print(f"Validation origins {folds.validation[0].date()} -> {folds.validation[-1].date()}; "
          f"test origins {folds.test[0].date()} -> {folds.test[-1].date()}")

    # --- rolling-origin backtest of every candidate --------------------------------------------
    rows, predictions, seconds = [], {"validation": {}, "test": {}}, {}
    for name, (kind, forecaster) in candidates().items():
        started = time.time()
        for split in ["validation", "test"]:
            pred = run_backtest(df, forecaster, folds, split)
            predictions[split][name] = pred
            rows.append({"model": name, "type": kind, "split": split, **metrics(pred), "R2": r2(pred["actual"], pred["prediction"])})
        seconds[name] = round(time.time() - started, 1)
        print(f"  {name:28s} validation WAPE {rows[-2]['WAPE']:.3f} | test WAPE {rows[-1]['WAPE']:.3f} ({seconds[name]}s)")
    comparison = pd.DataFrame(rows)
    save_output(comparison, "forecasting", "model_comparison.csv")

    # --- choices on VALIDATION only ------------------------------------------------------------
    val = comparison[comparison["split"] == "validation"].set_index("model")
    best_name = val[val["type"].isin(["ml", "legacy"])]["WAPE"].idxmin()
    best_baseline = val[val["type"] == "baseline"]["WAPE"].idxmin()
    print(f"\nSelected on validation WAPE: {best_name} | best baseline on validation: {best_baseline}")

    test_scores = comparison[comparison["split"] == "test"].set_index("model")
    model_wape, baseline_wape = test_scores.loc[best_name, "WAPE"], test_scores.loc[best_baseline, "WAPE"]
    naive_wape = test_scores.loc["Naive", "WAPE"]
    v1_name = "v1 HGB-Poisson-Scaled"
    ci_baseline = bootstrap_wape_diff(predictions["test"][best_name], predictions["test"][best_baseline])
    ci_v1 = bootstrap_wape_diff(predictions["test"][best_name], predictions["test"][v1_name])

    # --- intervals: every test origin is calibrated on the six origins before it --------------------
    backtest = pd.concat([predictions["validation"][best_name], predictions["test"][best_name]], ignore_index=True)
    test_pred = rolling_intervals(backtest, folds.test).merge(
        df[["month", "productid", "mean6", "lag0"]], on=["month", "productid"])
    coverage = float(((test_pred["actual"] >= test_pred["lower_bound"]) & (test_pred["actual"] <= test_pred["upper_bound"])).mean())
    width = float((test_pred["upper_bound"] - test_pred["lower_bound"]).mean())
    # the real forecast uses the latest origins with known actuals
    latest = backtest[backtest["month"].isin(sorted(backtest["month"].unique())[-FORECAST_INTERVAL_ORIGINS:])]
    calibration = {"method": "rolling conformal, scaled by sqrt(volume)", "origins": FORECAST_INTERVAL_ORIGINS,
                   **fit_scaled_interval(latest["actual"], latest["prediction"]),
                   "safety_sigma": fit_safety_sigma(latest["actual"], latest["prediction"])}
    low, high = FORECAST_INTERVAL

    test_out = test_pred.rename(columns={"prediction": "prediction_model"})
    test_out["forecast_month"] = test_out["month"] + pd.offsets.MonthBegin(1)
    test_out["prediction_naive"] = predictions["test"]["Naive"]["prediction"].to_numpy()
    test_out["prediction_best_baseline"] = predictions["test"][best_baseline]["prediction"].to_numpy()
    test_out["prediction_v1"] = predictions["test"][v1_name]["prediction"].to_numpy()
    save_output(test_out[["month", "productid", "actual", "prediction_naive", "prediction_best_baseline", "prediction_v1",
                          "forecast_month", "prediction_model", "lower_bound", "upper_bound", "safety_sigma"]],
                "forecasting", "test_predictions.csv")

    # --- error analysis on test (reporting only) ----------------------------------------------------
    seg = segments(df)
    seg_rows = []
    for column in SEGMENT_COLUMNS:
        for model in [best_name, best_baseline, v1_name]:
            t = segment_table(predictions["test"][model], seg, column)
            seg_rows.append(t.rename(columns={column: "value"}).assign(segment=column, model=model))
    segment_errors = pd.concat(seg_rows, ignore_index=True)
    save_output(segment_errors, "forecasting", "segment_errors.csv")

    # --- final model on all labelled rows -> real next-month forecast ---------------------------------
    final = ChannelSplitGBM().fit(df[df[TARGET].notna()])
    last_month = df["month"].max()
    products = load_products().set_index("productid")
    sell_end = products["sellenddate"].dt.to_period("M").dt.to_timestamp()
    current = df[(df["month"] == last_month) & ~(df["productid"].map(sell_end) <= last_month)]
    channels = final.predict_channels(current)

    forecast = pd.DataFrame({
        "productid": current["productid"].to_numpy(),
        "as_of_month": last_month,
        "last_month_demand": current["units"].to_numpy(),
        "forecast_month": last_month + pd.offsets.MonthBegin(1),
        "forecast_quantity": channels["total"].to_numpy(),
        "forecast_reseller": channels["reseller"].to_numpy(),
        "forecast_online": channels["online"].to_numpy(),
        "history_months": current["age"].to_numpy() + 1,
    })
    forecast["lower_bound"], forecast["upper_bound"] = apply_scaled_interval(
        forecast["forecast_quantity"], calibration)
    forecast["safety_sigma"] = (calibration["safety_sigma"] * np.sqrt(forecast["forecast_quantity"] + 1)).round(3)
    forecast["confidence_score"] = confidence_score(current)
    forecast["model"] = best_name
    forecast = forecast.round({c: 1 for c in ["forecast_quantity", "forecast_reseller", "forecast_online",
                                              "lower_bound", "upper_bound"]})
    save_output(forecast, "forecasting", "demand_forecast.csv")
    save_output(df[["month", "productid", "units", "units_reseller", "units_online"]].rename(
        columns={"units": "quantity_sold"}), "forecasting", "demand_history.csv")

    importance = final.feature_importance().rename(columns={"mean": "importance_mae"})
    save_output(importance, "forecasting", "feature_importance.csv")

    metadata = {
        "model": best_name, "algorithm_version": 2, "features": FEATURES, "params": FORECAST_LGB_PARAMS,
        "recency_half_life_months": FORECAST_RECENCY_HALF_LIFE, "representation": representation,
        "trained_until_target_month": str(final.trained_until_.date()), "interval_calibration": calibration,
        "validation_wape": float(val.loc[best_name, "WAPE"]), "test_wape": float(model_wape),
    }
    if best_name == MODEL_NAME:
        save_model(final, "demand_forecaster", metadata)

    metrics_out = {
        "selected_model": best_name,
        "version": 2,
        "selection": "lowest validation WAPE (rolling origins)",
        "representation": representation,
        "recency_half_life_months": FORECAST_RECENCY_HALF_LIFE,
        "test": test_scores.loc[best_name, ["MAE", "RMSE", "R2", "WAPE", "bias"]].to_dict(),
        "naive_test": test_scores.loc["Naive", ["MAE", "RMSE", "R2", "WAPE", "bias"]].to_dict(),
        "best_baseline": best_baseline,
        "best_baseline_test": test_scores.loc[best_baseline, ["MAE", "RMSE", "R2", "WAPE", "bias"]].to_dict(),
        "v1_test": test_scores.loc[v1_name, ["MAE", "RMSE", "R2", "WAPE", "bias"]].to_dict(),
        "wape_improvement_vs_naive": (naive_wape - model_wape) / naive_wape,
        "wape_improvement_vs_best_baseline": (baseline_wape - model_wape) / baseline_wape,
        "wape_diff_vs_best_baseline_ci95": ci_baseline,
        "wape_diff_vs_v1_ci95": ci_v1,
        "interval": list(FORECAST_INTERVAL),
        "interval_coverage_test": coverage,
        "interval_width_test": width,
        "interval_calibration": calibration,
        "validation_period": [str(folds.validation[0].date()), str(folds.validation[-1].date())],
        "test_period": [str(folds.test[0].date()), str(folds.test[-1].date())],
        "forecast_month": str(forecast["forecast_month"].max().date()),
        "products_forecast": int(len(forecast)),
        "products_forecast_new": int((forecast["history_months"] < 7).sum()),
        "seconds": seconds,
    }
    save_metrics("forecasting", metrics_out)

    # --- report ---------------------------------------------------------------------------------
    table = comparison.pivot_table(index=["model", "type"], columns="split", values=["WAPE", "MAE", "bias"]).reset_index()
    table.columns = [" ".join(c).strip() if isinstance(c, tuple) else c for c in table.columns]
    table = table.sort_values("WAPE validation")[["model", "type", "WAPE validation", "WAPE test", "MAE test", "bias test"]]
    seg_view = segment_errors.pivot_table(index=["segment", "value"], columns="model", values="WAPE").reset_index()
    rows_view = segment_errors[segment_errors["model"] == best_name][["segment", "value", "rows", "units"]]
    seg_view = seg_view.merge(rows_view, on=["segment", "value"])

    write_report("forecasting_results.md", [
        "# Demand Forecasting Results (v2)",
        "",
        f"Target: next-month units per product. Representation: **{representation}** "
        "(reseller batches dated the 1st count in the month they close; see docs/Database_Analysis.md).",
        f"Rolling origins, model retrained at every origin. Validation origins {metrics_out['validation_period'][0]} → "
        f"{metrics_out['validation_period'][1]} (all choices); test origins {metrics_out['test_period'][0]} → "
        f"{metrics_out['test_period'][1]} ({len(test_out):,} product-months, reporting only).",
        "",
        f"**Selected model: {best_name}** (lowest validation WAPE). Best simple baseline on validation: **{best_baseline}**.",
        "",
        f"- Test WAPE **{model_wape:.3f}** vs best baseline ({best_baseline}) {baseline_wape:.3f} → "
        f"**{metrics_out['wape_improvement_vs_best_baseline']:.1%}** lower error "
        f"(difference {ci_baseline['diff']:+.3f}, 95% CI [{ci_baseline['ci_low']:+.3f}, {ci_baseline['ci_high']:+.3f}], "
        "product bootstrap)",
        f"- vs v1 production model ({v1_name}) {test_scores.loc[v1_name, 'WAPE']:.3f}: difference "
        f"{ci_v1['diff']:+.3f}, 95% CI [{ci_v1['ci_low']:+.3f}, {ci_v1['ci_high']:+.3f}]",
        f"- vs Naive {naive_wape:.3f}: {metrics_out['wape_improvement_vs_naive']:.1%} lower error",
        f"- Bias {test_scores.loc[best_name, 'bias']:+.1%} (positive = over-forecast)",
        f"- {int((high - low) * 100)}% interval (rolling split-conformal, scaled by volume, recalibrated on the "
        f"latest {FORECAST_INTERVAL_ORIGINS} months) covers **{coverage:.1%}** of test actuals, mean width {width:.0f} units",
        "",
        "## All models",
        "",
        df_to_markdown(table),
        "",
        "## Test error by segment (WAPE)",
        "",
        "history = months since first sale at the origin; channel = share of the product's units sold to resellers so far; "
        "demand class = Syntetos-Boylan on history so far; volume = 6-month mean units.",
        "",
        df_to_markdown(seg_view),
        "",
        "## Top 10 features of the reseller model (share of LightGBM gain)",
        "",
        df_to_markdown(importance.head(10)),
        "",
        f"## Next-month forecast ({metrics_out['forecast_month']})",
        "",
        f"{len(forecast)} products ({metrics_out['products_forecast_new']} with less than 7 months of history, which v1 "
        f"could not forecast), total **{forecast['forecast_quantity'].sum():,.0f} units** "
        f"(resellers {forecast['forecast_reseller'].sum():,.0f}, online {forecast['forecast_online'].sum():,.0f}; "
        f"last complete month actual {forecast['last_month_demand'].sum():,.0f}).",
    ])

    print(f"\nTest WAPE {best_name}: {model_wape:.3f} | best baseline {best_baseline}: {baseline_wape:.3f} | "
          f"Naive {naive_wape:.3f} | interval coverage {coverage:.1%}")
    return metrics_out


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    main()
