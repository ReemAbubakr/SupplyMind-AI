"""
Stage 3: global gradient boosting — feature-group ablation and training choices.

All runs on VALIDATION origins of the rebucketed representation, compared with the best
baseline (Naive) and the legacy production model on the same rows.

    python -m experiments.run_stage3
"""

from __future__ import annotations

import logging

import pandas as pd

from experiments.backtest import RESULTS_DIR, Folds, Run, bootstrap_wape_diff, evaluate
from experiments.baselines import legacy_forecaster, naive
from experiments.features import build_features, feature_list
from experiments.gbm import add_channel_targets, gbm_forecaster
from experiments.panel import REBUCKETED, build_panel

log = logging.getLogger("stage3")

ABLATION = [
    ("own", ["own"]),
    ("own+lifecycle", ["own", "lifecycle"]),
    ("own+lifecycle+product", ["own", "lifecycle", "product"]),
    ("+channel", ["own", "lifecycle", "product", "channel"]),
    ("+cycle", ["own", "lifecycle", "product", "channel", "cycle"]),
    ("+hierarchy", ["own", "lifecycle", "product", "channel", "cycle", "hierarchy"]),
    ("all (+calendar)", ["own", "lifecycle", "product", "channel", "cycle", "hierarchy", "calendar"]),
]


def main():
    df = add_channel_targets(build_features(build_panel(REBUCKETED)))
    folds = Folds.for_panel(df)
    rep, split = REBUCKETED.name, "validation"

    _, ref_naive = evaluate(df, naive, Run("Naive", rep, split), folds)
    _, ref_legacy = evaluate(df, legacy_forecaster("HGB-Poisson"), Run("Legacy HGB-Poisson", rep, split), folds)

    rows, preds = [], {}
    for label, groups in ABLATION:
        feats = feature_list(groups)
        name = f"LGB-poisson [{label}]"
        result, pred = evaluate(df, gbm_forecaster(feats), Run(name, rep, split, {"objective": "poisson", "half_life": 12}, feats), folds)
        rows.append({"experiment": "ablation", "name": name, **result})
        preds[name] = pred

    best_feats = feature_list(ABLATION[-1][1])
    variants = {
        "objective=tweedie": dict(objective="tweedie"),
        "objective=l2": dict(objective="l2"),
        "objective=l1": dict(objective="l1"),
        "no recency weight": dict(half_life=None),
        "half_life=6": dict(half_life=6),
        "half_life=24": dict(half_life=24),
        "scaled target": dict(scaled=True),
        "channel split": dict(channel_split=True),
    }
    for label, kwargs in variants.items():
        name = f"LGB [all] {label}"
        result, pred = evaluate(df, gbm_forecaster(best_feats, **kwargs),
                                Run(name, rep, split, {k: v for k, v in kwargs.items()}, best_feats), folds)
        rows.append({"experiment": "variant", "name": name, **result})
        preds[name] = pred

    table = pd.DataFrame(rows)
    for name, pred in preds.items():
        for ref_name, ref in [("naive", ref_naive), ("legacy", ref_legacy)]:
            b = bootstrap_wape_diff(pred, ref)
            table.loc[table["name"] == name, f"vs_{ref_name}"] = f"{b['diff']:+.3f} [{b['ci_low']:+.3f}, {b['ci_high']:+.3f}]"
    table.to_csv(RESULTS_DIR / "stage3_validation.csv", index=False)
    print(table[["name", "WAPE", "MAE", "bias", "vs_naive", "vs_legacy"]].to_string(index=False, float_format=lambda v: f"{v:.3f}"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
