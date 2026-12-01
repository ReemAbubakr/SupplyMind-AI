"""
Stage 4: zero-shot foundation models vs the best baseline and the global GBM candidate.
Validation origins of the rebucketed representation.

    python -m experiments.run_stage4
"""

from __future__ import annotations

import json
import logging

import pandas as pd

from experiments.backtest import RESULTS_DIR, Folds, Run, bootstrap_wape_diff, evaluate, segment_table, segments
from experiments.baselines import naive
from experiments.features import build_features
from experiments.foundation import MODELS, foundation_forecaster
from experiments.gbm import add_channel_targets, gbm_forecaster
from experiments.panel import REBUCKETED, build_panel
from experiments.run_stage3c import FEATURES

log = logging.getLogger("stage4")


def main(models=tuple(MODELS)):
    panel = build_panel(REBUCKETED)
    df = add_channel_targets(build_features(panel))
    folds = Folds.for_panel(df)
    rep, split = REBUCKETED.name, "validation"
    origins = folds.origins(split)

    tuned = json.loads((RESULTS_DIR / "stage3c_optuna.json").read_text())["best_params"]
    candidates = {
        "Naive": naive,
        "LGB channel-split [optuna]": gbm_forecaster(FEATURES, channel_split=True, params=tuned),
    }
    for m in models:
        candidates[f"{m} (zero-shot)"] = foundation_forecaster(panel, m, origins)
        candidates[f"{m} channel-split (zero-shot)"] = foundation_forecaster(panel, m, origins, channel_split=True)

    preds, rows = {}, []
    for name, fc in candidates.items():
        result, pred = evaluate(df, fc, Run(name, rep, split, {"zero_shot": "zero-shot" in name}), folds)
        preds[name] = pred
        rows.append({"name": name, **result})
    table = pd.DataFrame(rows)
    for name, pred in preds.items():
        for ref in ["Naive", "LGB channel-split [optuna]"]:
            b = bootstrap_wape_diff(pred, preds[ref])
            table.loc[table["name"] == name, f"vs {ref}"] = f"{b['diff']:+.3f} [{b['ci_low']:+.3f}, {b['ci_high']:+.3f}]"
    table.to_csv(RESULTS_DIR / "stage4_validation.csv", index=False)
    print(table.drop(columns=["rows", "units"]).to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # where does each family win? (history length and channel)
    seg = segments(df)
    out = []
    for name, pred in preds.items():
        for col in ["history", "channel", "demand_class"]:
            t = segment_table(pred, seg, col)
            out.append(t.assign(model=name, segment=col).rename(columns={col: "value"}))
    seg_table = pd.concat(out)
    seg_table.to_csv(RESULTS_DIR / "stage4_segments.csv", index=False)
    pivot = seg_table.pivot_table(index=["segment", "value"], columns="model", values="WAPE")
    keep = ["Naive", "LGB channel-split [optuna]"] + [c for c in pivot.columns if "channel-split (zero" in c]
    print(pivot[keep].round(3).to_string())


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    main()
