"""
Stage 7: cadence-aware churn for individuals.

Question: does a model of *when* people buy again predict "no order in the next 180 days" better than the
production estimator for individuals (a calibrated recency rule)?

Candidates (NumPy / SciPy only)
    production      models.segmentation.ChurnModel, trained on labels from an earlier cutoff
    km              Kaplan-Meier repeat-purchase curve S(t), first and later orders separately, open gaps
                    censored at the cutoff: P(no order in h days | r days since the last) = S(r + h) / S(r)
    bgnbd           BG/NBD (Fader, Hardie & Lee 2005) fitted by maximum likelihood on orders up to the cutoff:
                    P(no order in h days) = P(inactive) + P(active) * P(zero orders in h)

km and bgnbd learn from purchase times before the cutoff only, so they need no label window.

Protocol
    choice   three cutoffs whose 180-day label windows end before the test cutoff
    test     cutoff = data end - 180 days, reported once for production and the choice
    rule     replace production only if the choice has a higher mean validation AUC, and on test a
             95% bootstrap CI of the AUC difference above zero and a Brier score that is not worse.

    python -m experiments.run_stage7_churn
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import gammaln
from sklearn.metrics import brier_score_loss, roc_auc_score

from config.config import CHURN_HORIZON_DAYS
from experiments.backtest import RESULTS_DIR
from models.segmentation import SALES_PATH, ChurnModel, churn_data, churn_snapshot

HORIZON = CHURN_HORIZON_DAYS


def orders_until(sales: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    past = sales[(sales["orderdate"] <= cutoff) & (sales["customer_type"] == "Individual")]
    return past.drop_duplicates(["customerid", "orderdate"])[["customerid", "orderdate"]].sort_values(["customerid", "orderdate"])


# --- Kaplan-Meier -----------------------------------------------------------------------------

def kaplan_meier(duration: np.ndarray, observed: np.ndarray) -> np.ndarray:
    """S(t) for t = 0..max(duration), daily."""
    size = int(duration.max()) + 1
    events = np.bincount(duration[observed], minlength=size)
    leaving = np.bincount(duration, minlength=size)
    at_risk = leaving[::-1].cumsum()[::-1]
    return np.cumprod(1 - events / np.maximum(at_risk, 1))


def km_no_order(orders: pd.DataFrame, cutoff: pd.Timestamp, horizon: int = HORIZON) -> pd.Series:
    o = orders.copy()
    o["next"] = o.groupby("customerid")["orderdate"].shift(-1)
    o["first"] = ~o.duplicated("customerid")
    o["observed"] = o["next"].notna()
    o["days"] = (o["next"].fillna(cutoff) - o["orderdate"]).dt.days
    last = o[~o["observed"]].set_index("customerid")
    out = pd.Series(index=last.index, dtype=float)
    for first, group in o.groupby("first"):
        curve = kaplan_meier(group["days"].to_numpy(), group["observed"].to_numpy())
        rows = last["first"] == first
        r = last.loc[rows, "days"].to_numpy()
        now, later = curve[np.minimum(r, len(curve) - 1)], curve[np.minimum(r + horizon, len(curve) - 1)]
        out[rows] = np.where(now > 0, later / np.maximum(now, 1e-9), 1.0)
    return out


# --- BG/NBD -----------------------------------------------------------------------------------

def rfm(orders: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    g = orders.groupby("customerid")["orderdate"].agg(["min", "max", "size"])
    return pd.DataFrame({"x": g["size"] - 1, "t_x": (g["max"] - g["min"]).dt.days / 30.4,
                         "T": (cutoff - g["min"]).dt.days / 30.4 + 1e-3})


def _log_terms(params, x, t_x, T):
    r, alpha, a, b = np.exp(params)
    common = (gammaln(r + x) - gammaln(r) + r * np.log(alpha)
              + gammaln(a + b) + gammaln(b + x) - gammaln(b) - gammaln(a + b + x))
    active = -(r + x) * np.log(alpha + T)
    inactive = np.where(x > 0, np.log(a) - np.log(b + np.maximum(x, 1) - 1) - (r + x) * np.log(alpha + t_x), -np.inf)
    return common, active, inactive


def fit_bgnbd(data: pd.DataFrame) -> np.ndarray:
    x, t_x, T = (data[c].to_numpy(float) for c in ["x", "t_x", "T"])

    def loss(params):
        common, active, inactive = _log_terms(params, x, t_x, T)
        return -(common + np.logaddexp(active, inactive)).mean() + 1e-3 * np.square(params).sum()
    best = min((minimize(loss, start, method="Nelder-Mead", options={"maxiter": 4000, "xatol": 1e-5, "fatol": 1e-8})
                for start in ([0, 2, 0, 0], [-1, 1, -1, 1])), key=lambda m: m.fun)
    return best.x


def bgnbd_no_order(orders: pd.DataFrame, cutoff: pd.Timestamp, horizon: int = HORIZON) -> pd.Series:
    data = rfm(orders, cutoff)
    params = fit_bgnbd(data)
    r, alpha = np.exp(params[:2])
    x, t_x, T = (data[c].to_numpy(float) for c in ["x", "t_x", "T"])
    _, active, inactive = _log_terms(params, x, t_x, T)
    p_active = 1 / (1 + np.exp(inactive - active))
    none = ((alpha + T) / (alpha + T + horizon / 30.4)) ** (r + x)
    return pd.Series(1 - p_active * (1 - none), index=data.index)


# --- evaluation ----------------------------------------------------------------------------------

def scores(sales: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """Label and every candidate's probability of no order for individuals known at `cutoff`."""
    day = pd.Timedelta(days=HORIZON)
    snap = churn_snapshot(sales, cutoff, HORIZON)
    production = ChurnModel({"Individual": "rule", "Store": "gbm"}).fit(churn_snapshot(sales, cutoff - day, HORIZON))
    orders = orders_until(sales, cutoff)
    table = pd.DataFrame({"churned": snap["churned"], "production": production.predict(snap),
                          "km": km_no_order(orders, cutoff), "bgnbd": bgnbd_no_order(orders, cutoff)})
    return table[snap["customer_type"].reindex(table.index) == "Individual"].dropna()


def auc_difference(t: pd.DataFrame, a: str, b: str, n: int = 500, seed: int = 42) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    y, sa, sb, diffs = t["churned"].to_numpy(), t[a].to_numpy(), t[b].to_numpy(), []
    for _ in range(n):
        i = rng.integers(0, len(t), len(t))
        diffs.append(roc_auc_score(y[i], sa[i]) - roc_auc_score(y[i], sb[i]))
    return tuple(float(v) for v in np.percentile(diffs, [2.5, 97.5]))


def main() -> pd.DataFrame:
    sales, end = churn_data(pd.read_csv(SALES_PATH, parse_dates=["orderdate"]))
    test_cutoff = end - pd.Timedelta(days=HORIZON)
    cutoffs = [test_cutoff - pd.Timedelta(days=HORIZON + 45 * i) for i in range(3)]
    names, rows = ["production", "km", "bgnbd"], []

    def add(split, cutoff, table, columns):
        for name in columns:
            rows.append({"split": split, "cutoff": str(cutoff.date()), "method": name, "customers": len(table),
                         "churn_rate": table["churned"].mean(), "mean_score": table[name].mean(),
                         "auc": roc_auc_score(table["churned"], table[name]),
                         "brier": brier_score_loss(table["churned"], table[name].clip(0, 1))})

    for cutoff in cutoffs:
        add("validation", cutoff, scores(sales, cutoff), names)
    choice = pd.DataFrame(rows).groupby("method")["auc"].mean().loc[names].idxmax()
    print(f"Validation choice (mean AUC): {choice}")
    test = scores(sales, test_cutoff)
    add("test", test_cutoff, test, list(dict.fromkeys(["production", choice])))
    table = pd.DataFrame(rows)
    if choice != "production":
        low, high = auc_difference(test, choice, "production")
        table.loc[(table["split"] == "test") & (table["method"] == choice), ["auc_diff_low", "auc_diff_high"]] = low, high
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(RESULTS_DIR / "stage7_churn.csv", index=False)
    print(table.round(3).to_string(index=False))
    return table


if __name__ == "__main__":
    main()
