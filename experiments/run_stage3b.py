"""
Stage 3b: training choices on the best feature set from stage 3 (own+lifecycle+product+channel+cycle),
and which hierarchy features (if any) help. Validation origins only.

    python -m experiments.run_stage3b
"""

from __future__ import annotations

import logging

import pandas as pd

from experiments.backtest import RESULTS_DIR, Folds, Run, bootstrap_wape_diff, evaluate
from experiments.baselines import naive
from experiments.features import build_features, feature_list
from experiments.gbm import add_channel_targets, gbm_forecaster
from experiments.panel import REBUCKETED, build_panel

BEST = feature_list(["own", "lifecycle", "product", "channel", "cycle"])


def main():
    df = add_channel_targets(build_features(build_panel(REBUCKETED)))
    folds = Folds.for_panel(df)
    rep, split = REBUCKETED.name, "validation"
    _, ref = evaluate(df, naive, Run("Naive", rep, split), folds)

    configs = {
        "base (poisson, hl=12)": (BEST, {}),
        "objective=l2": (BEST, dict(objective="l2")),
        "objective=tweedie": (BEST, dict(objective="tweedie")),
        "no recency weight": (BEST, dict(half_life=None)),
        "half_life=6": (BEST, dict(half_life=6)),
        "half_life=24": (BEST, dict(half_life=24)),
        "channel split": (BEST, dict(channel_split=True)),
        "+ sub/model reseller due": (BEST + ["sub_r_due", "mdl_r_due"], {}),
        "+ sub/model units": (BEST + ["sub_units", "mdl_units", "share_sub"], {}),
        "+ company level": (BEST + ["co_online", "co_reseller_due"], {}),
        "+ target month-of-year": (BEST + ["t_moy"], {}),
    }
    rows = []
    for label, (feats, kwargs) in configs.items():
        name = f"LGB [best] {label}"
        result, pred = evaluate(df, gbm_forecaster(feats, **kwargs), Run(name, rep, split, kwargs, feats), folds)
        b = bootstrap_wape_diff(pred, ref)
        rows.append({"name": name, **result, "vs_naive": f"{b['diff']:+.3f} [{b['ci_low']:+.3f}, {b['ci_high']:+.3f}]"})
    table = pd.DataFrame(rows)
    table.to_csv(RESULTS_DIR / "stage3b_validation.csv", index=False)
    print(table[["name", "WAPE", "MAE", "bias", "vs_naive"]].to_string(index=False, float_format=lambda v: f"{v:.3f}"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    main()
