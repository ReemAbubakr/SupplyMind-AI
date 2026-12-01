"""
Stage 5: a small, pre-declared set of ensembles (validation origins only).

Hypothesis from stage 4: LightGBM is strongest on reseller demand but weaker than Naive /
zero-shot models on online-dominated products. Candidates:

    LGB                          the stage 3c model
    mean(LGB, Naive)             plain averages
    mean(LGB, Chronos-Bolt-base)
    mean(LGB, TimesFM-2.5)
    LGB reseller + Naive online  channel hybrids: LightGBM for the reseller part only
    LGB reseller + Chronos-Bolt-base online
    LGB reseller + TimesFM-2.5 online

Seven candidates on 1,119 rows: the winner's margin is checked with the product bootstrap,
and a candidate is only adopted if it beats LGB with a 95% CI below zero.

    python -m experiments.run_stage5
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from experiments.backtest import RESULTS_DIR, Folds, Run, bootstrap_wape_diff, evaluate
from experiments.foundation import forecast_panel
from models.demand_models import ChannelSplitGBM, add_channel_targets
from scripts.forecasting.demand_features import build_features
from scripts.forecasting.demand_panel import REBUCKETED, build_panel


def main():
    panel = build_panel(REBUCKETED)
    df = add_channel_targets(build_features(panel))
    folds = Folds.for_panel(df)
    origins, rep = folds.origins("validation"), REBUCKETED.name

    def fm(model, column):
        return forecast_panel(panel, model, origins, column).set_index(["month", "productid"])["q50"]

    zero_shot = {m: {"total": fm(m, "units"), "online": fm(m, "units_online")}
                 for m in ["Chronos-Bolt-base", "TimesFM-2.5"]}

    def lookup(series, rows):
        return series.reindex(pd.MultiIndex.from_arrays([rows["month"], rows["productid"]])).to_numpy()

    def make(kind, partner=None):
        def forecast(train, rows):
            parts = ChannelSplitGBM().fit(train).predict_channels(rows)
            if kind == "lgb":
                return parts["total"].to_numpy()
            if kind == "mean":
                other = rows["lag0"].to_numpy(float) if partner == "Naive" else lookup(zero_shot[partner]["total"], rows)
                return (parts["total"].to_numpy() + other) / 2
            online = rows["o_lag0"].to_numpy(float) if partner == "Naive" else lookup(zero_shot[partner]["online"], rows)
            return parts["reseller"].to_numpy() + np.clip(online, 0, None)
        return forecast

    candidates = {
        "LGB": make("lgb"),
        "mean(LGB, Naive)": make("mean", "Naive"),
        "mean(LGB, Chronos-Bolt-base)": make("mean", "Chronos-Bolt-base"),
        "mean(LGB, TimesFM-2.5)": make("mean", "TimesFM-2.5"),
        "LGB reseller + Naive online": make("hybrid", "Naive"),
        "LGB reseller + Chronos-Bolt-base online": make("hybrid", "Chronos-Bolt-base"),
        "LGB reseller + TimesFM-2.5 online": make("hybrid", "TimesFM-2.5"),
    }
    preds, rows = {}, []
    for name, fc in candidates.items():
        result, pred = evaluate(df, fc, Run(name, rep, "validation", {"stage": 5}), folds)
        preds[name] = pred
        rows.append({"name": name, **result})
    table = pd.DataFrame(rows)
    for name, pred in preds.items():
        b = bootstrap_wape_diff(pred, preds["LGB"])
        table.loc[table["name"] == name, "vs LGB"] = f"{b['diff']:+.3f} [{b['ci_low']:+.3f}, {b['ci_high']:+.3f}]"
    table.to_csv(RESULTS_DIR / "stage5_validation.csv", index=False)
    print(table[["name", "WAPE", "MAE", "bias", "vs LGB"]].to_string(index=False, float_format=lambda v: f"{v:.3f}"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    main()
