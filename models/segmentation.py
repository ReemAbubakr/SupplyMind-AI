"""
Phase 8 — Customer Segmentation

Cluster customers by purchasing behaviour with K-Means, compare against
hierarchical (Ward) clustering, and give every segment a business name.

Pipeline
    log-transformed RFM features -> StandardScaler -> KMeans

Choosing k
    Silhouette is computed for every k in SEGMENT_K_RANGE and reported.
    SEGMENT_K (default 5) fixes k for interpretability; set it to None
    in config.py to use the k with the best silhouette instead.

Segment names come from the cluster profile, not from cluster ids, so
they stay meaningful when the data or k changes:
    Reseller Accounts       mostly Store customers
    Loyal High-Value        above-median spend, 2+ orders on average
    Lapsed Big Spenders     above-median spend, long time since last order
    One-Time Big Spenders   above-median spend, ~1 order
    New Low-Value           below-median spend, ordered recently
    Occasional Low-Value    below-median spend, not recent

Churn risk (0-1): probability that the customer places NO order in the
next CHURN_HORIZON_DAYS (default 180). One logistic regression per
customer type (Store / Individual) on log RFM-style features, trained on
what actually happened in the most recent completed window.

    Evaluated out of time: trained at (end - 2 x horizon), scored at
    (end - horizon), compared with who really ordered afterwards (AUC).
    On AdventureWorks this replaced a recency rule (days since last order
    vs. the usual gap) that scored AUC 0.29 for individual customers,
    i.e. worse than random: many 2022-23 bike buyers came back for
    accessories, while recent one-time buyers did not.
    The rule (`churn_risk`) is kept as a fallback when a customer type has
    too little history to learn from, and is reported for comparison.

Outputs
    outputs/segmentation/customer_segments.csv
    outputs/segmentation/segment_profiles.csv
    outputs/segmentation/k_selection.csv
    outputs/segmentation/metrics.json
    reports/segmentation_results.md
    artifacts/customer_segmentation.pkl

    python -m models.segmentation
"""

import numpy as np
import pandas as pd
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    adjusted_rand_score, average_precision_score, brier_score_loss, davies_bouldin_score, roc_auc_score,
    silhouette_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from config.config import (
    CHURN_HORIZON_DAYS,
    DEMAND_REBUCKET_RESELLER_DAY1,
    FEATURE_DIR,
    RANDOM_STATE,
    SEGMENT_K,
    SEGMENT_K_RANGE,
    SILHOUETTE_SAMPLE,
)
from models.utils import df_to_markdown, save_metrics, save_model, save_output, write_report
from scripts.feature_engineering.build_segmentation_dataset import SEGMENTATION_FEATURES

SEGMENTATION_PATH = FEATURE_DIR / "customers" / "segmentation_dataset.csv"
CUSTOMER_PATH = FEATURE_DIR / "customers" / "customer_features.csv"
SALES_PATH = FEATURE_DIR / "shared" / "sales_features.csv"

CHURN_FEATURES = [
    "recency_days", "tenure_days", "frequency", "monetary", "avg_order_value",
    "online_ratio", "distinct_products", "categories", "is_store",
]


def make_model(k: int):
    return make_pipeline(StandardScaler(), KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE))


def score_k(X: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for k in SEGMENT_K_RANGE:
        model = make_model(k).fit(X)
        scaled = model[:-1].transform(X)
        rows.append({
            "k": k,
            "silhouette": silhouette_score(scaled, model[-1].labels_, sample_size=min(SILHOUETTE_SAMPLE, len(X)),
                                           random_state=RANDOM_STATE),
            "inertia": model[-1].inertia_,
        })
        print(f"  k={k}: silhouette {rows[-1]['silhouette']:.3f}")
    return pd.DataFrame(rows)


def compare_hierarchical(X: pd.DataFrame, kmeans_labels: np.ndarray, k: int) -> dict:
    """Ward clustering on a sample (it is O(n^2) in memory) vs K-Means."""
    rng = np.random.default_rng(RANDOM_STATE)
    idx = rng.choice(len(X), size=min(SILHOUETTE_SAMPLE, len(X)), replace=False)
    scaled = StandardScaler().fit_transform(X)[idx]
    ward = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(scaled)
    return {
        "sample_size": int(len(idx)),
        "silhouette_kmeans": float(silhouette_score(scaled, kmeans_labels[idx])),
        "silhouette_hierarchical": float(silhouette_score(scaled, ward)),
        "adjusted_rand_index": float(adjusted_rand_score(kmeans_labels[idx], ward)),
    }


def profile_segments(customers: pd.DataFrame) -> pd.DataFrame:
    return customers.groupby("cluster").agg(
        customers=("customerid", "size"),
        median_recency_days=("recency_days", "median"),
        avg_frequency=("frequency", "mean"),
        median_monetary=("monetary", "median"),
        total_revenue=("monetary", "sum"),
        median_order_value=("avg_order_value", "median"),
        avg_categories=("distinct_categories", "mean"),
        store_share=("customer_type", lambda s: (s == "Store").mean()),
        online_share=("online_ratio", "mean"),
        avg_churn_risk=("churn_risk", "mean"),
    ).reset_index()


def name_segments(profiles: pd.DataFrame, customers: pd.DataFrame) -> dict:
    individuals = customers[customers["customer_type"] != "Store"]
    spend_median = individuals["monetary"].median()
    recency_median = individuals["recency_days"].median()

    names = {}
    for _, p in profiles.iterrows():
        high_value = p["median_monetary"] > spend_median
        repeat = p["avg_frequency"] >= 2
        recent = p["median_recency_days"] < 0.5 * recency_median
        lapsed = p["median_recency_days"] > 1.5 * recency_median

        if p["store_share"] > 0.5:
            name = "Reseller Accounts"
        elif high_value and repeat:
            name = "Loyal High-Value"
        elif high_value and lapsed:
            name = "Lapsed Big Spenders"
        elif high_value:
            name = "One-Time Big Spenders"
        elif recent:
            name = "New Low-Value"
        else:
            name = "Occasional Low-Value"

        # keep names unique if two clusters share a profile
        base, n = name, 2
        while name in names.values():
            name, n = f"{base} {n}", n + 1
        names[p["cluster"]] = name
    return names


ACTIONS = {
    "Reseller Accounts": "Account management, volume pricing, reorder reminders.",
    "Loyal High-Value": "VIP programme, early access to new bikes, accessory bundles.",
    "Lapsed Big Spenders": "Win-back campaign: service check-up offer, trade-in deal.",
    "One-Time Big Spenders": "Cross-sell accessories and clothing that match their bike.",
    "New Low-Value": "Onboarding emails; nudge towards a second, larger purchase.",
    "Occasional Low-Value": "Low-cost automated promotions only.",
}


def churn_risk(customers: pd.DataFrame) -> pd.Series:
    """Recency rule: days since last order vs. twice the usual gap (fallback / comparison)."""
    repeat = customers[customers["frequency"] > 1]
    typical_gap = repeat.groupby("customer_type")["avg_days_between_orders"].median()
    expected_gap = customers["avg_days_between_orders"].fillna(customers["customer_type"].map(typical_gap))
    # no repeat customers at all (young data): fall back to the churn horizon as the usual gap
    expected_gap = expected_gap.fillna(repeat["avg_days_between_orders"].median()).fillna(CHURN_HORIZON_DAYS).clip(lower=30)
    return (customers["recency_days"] / (2 * expected_gap)).clip(0, 1).round(3)


def churn_snapshot(sales: pd.DataFrame, cutoff: pd.Timestamp, horizon: int | None = None) -> pd.DataFrame:
    """
    One row per customer (index = customerid) with features from orders up to
    `cutoff`. With `horizon`, adds `churned` = 1 if no order in the next `horizon` days.
    """
    past = sales[sales["orderdate"] <= cutoff]
    reference = cutoff + pd.Timedelta(days=1)
    orders = past.groupby(["customerid", "salesorderid"]).agg(
        date=("orderdate", "first"), value=("revenue", "sum"), online=("onlineorderflag", "max"),
    ).reset_index()
    snap = orders.groupby("customerid").agg(
        first=("date", "min"), last=("date", "max"), frequency=("salesorderid", "nunique"),
        monetary=("value", "sum"), online_ratio=("online", "mean"),
    ).join(past.groupby("customerid").agg(
        distinct_products=("productid", "nunique"), categories=("category", "nunique"),
        customer_type=("customer_type", "first"),
    ))
    snap["recency_days"] = (reference - snap["last"]).dt.days
    snap["tenure_days"] = (reference - snap["first"]).dt.days
    snap["avg_days_between_orders"] = np.where(
        snap["frequency"] > 1, (snap["last"] - snap["first"]).dt.days / (snap["frequency"] - 1), np.nan)
    snap["avg_order_value"] = snap["monetary"] / snap["frequency"]
    snap["is_store"] = (snap["customer_type"] == "Store").astype(int)
    if horizon:
        later = sales[(sales["orderdate"] > cutoff) & (sales["orderdate"] <= cutoff + pd.Timedelta(days=horizon))]
        snap["churned"] = (~snap.index.isin(later["customerid"])).astype(int)
    return snap


ESTIMATORS = ["rule", "logistic", "gbm"]   # simplest first: ties go to the simpler estimator


class ChurnModel:
    """
    One classifier per customer type (Store / Individual). `estimator` is one name for every type
    or a {customer_type: name} mapping:

        logistic   logistic regression on log RFM-style features
        gbm        gradient boosting on the same features
        rule       logistic regression on the recency-rule score alone: keeps the rule's ranking,
                   learns its direction (it is inverted for individuals) and calibrates it

    Types that cannot be learned (too few customers or one class) keep the raw recency rule.
    """

    MIN_CUSTOMERS = 50

    def __init__(self, estimator: str | dict = "logistic"):
        self.estimator = estimator

    def _name(self, ctype: str) -> str:
        return self.estimator.get(ctype, "logistic") if isinstance(self.estimator, dict) else self.estimator

    @staticmethod
    def _new(name: str):
        if name == "gbm":
            return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
                                                  min_samples_leaf=50, random_state=RANDOM_STATE)
        if name == "rule":
            return LogisticRegression()
        return make_pipeline(FunctionTransformer(np.log1p), StandardScaler(), LogisticRegression(max_iter=1000))

    def _x(self, name: str, snap: pd.DataFrame):
        return snap[["rule_score"]] if name == "rule" else snap[CHURN_FEATURES]

    def fit(self, snap: pd.DataFrame):
        # the rule's typical gap is estimated on the whole snapshot, not within one customer type
        snap = snap.assign(rule_score=churn_risk(snap))
        self.models_ = {}
        for ctype, group in snap.groupby("customer_type"):
            if len(group) >= self.MIN_CUSTOMERS and group["churned"].nunique() == 2:
                name = self._name(ctype)
                self.models_[ctype] = (name, self._new(name).fit(self._x(name, group), group["churned"]))
        return self

    def predict(self, snap: pd.DataFrame) -> pd.Series:
        snap = snap.assign(rule_score=churn_risk(snap))
        risk = snap["rule_score"].astype(float)
        for ctype, (name, model) in self.models_.items():
            rows = snap["customer_type"] == ctype
            if rows.any():
                risk[rows] = model.predict_proba(self._x(name, snap.loc[rows]))[:, 1]
        return risk.round(3)


AT_RISK_THRESHOLD = 0.8          # the dashboard's "at-risk valuable customers" list


def churn_data(sales: pd.DataFrame) -> tuple[pd.DataFrame, pd.Timestamp]:
    """
    Sales with an effective order date, cut at the last date of complete data.
    Reseller batches dated the 1st belong to the previous month (same rule as forecasting), and
    the data ends at the last month complete in both channels: in AdventureWorks the last two
    months are truncated, so customers who would have ordered then would look churned.
    """
    from scripts.forecasting.demand_panel import PanelConfig, assign_months, complete_window

    sales = sales.copy()
    sales["channel"] = np.where(sales["onlineorderflag"] == 1, "online", "reseller")
    config = PanelConfig(rebucket_reseller_day1=DEMAND_REBUCKET_RESELLER_DAY1)
    sales["month"] = assign_months(sales, config)
    moved = sales["month"] < sales["orderdate"].dt.to_period("M").dt.to_timestamp()
    sales.loc[moved, "orderdate"] = sales.loc[moved, "orderdate"] - pd.Timedelta(days=1)
    _, last_month = complete_window(sales, config)
    end = last_month + pd.offsets.MonthEnd(0)
    return sales[sales["orderdate"] <= end].drop(columns=["month"]), end


def churn_metrics(y, score) -> dict:
    y, score = np.asarray(y), np.asarray(score, float)
    flagged = score >= AT_RISK_THRESHOLD
    return {
        "auc": float(roc_auc_score(y, score)),
        "pr_auc": float(average_precision_score(y, score)),
        "brier": float(brier_score_loss(y, np.clip(score, 0, 1))),
        "brier_constant": float(brier_score_loss(y, np.full(len(y), y.mean()))),
        "base_rate": float(y.mean()),
        "precision_at_0.8": float(y[flagged].mean()) if flagged.any() else float("nan"),
        "recall_at_0.8": float(flagged[y == 1].mean()) if (y == 1).any() else float("nan"),
        "flagged_share": float(flagged.mean()),
    }


def _groups(snap: pd.DataFrame) -> dict:
    return {"all": np.ones(len(snap), bool),
            **{t.lower(): (snap["customer_type"] == t).to_numpy() for t in snap["customer_type"].unique()}}


def evaluate_churn(sales: pd.DataFrame, horizon: int = CHURN_HORIZON_DAYS, end: pd.Timestamp | None = None) -> dict:
    """
    Out of time, two windows:
        validation  fit at end - 3h, score at end - 2h  -> choose the estimator per customer type (AUC)
        test        fit at end - 2h, score at end - h   -> report every metric once
    The recency rule is reported as-is and inverted (an AUC below 0.5 means it ranks backwards).
    """
    end = end if end is not None else sales["orderdate"].max()
    day = pd.Timedelta(days=horizon)
    result = {"horizon_days": horizon, "data_end": str(end.date())}

    v_train, v_test = churn_snapshot(sales, end - 3 * day, horizon), churn_snapshot(sales, end - 2 * day, horizon)
    choice: dict[str, dict] = {}
    if not v_train.empty and not v_test.empty:
        for est in ESTIMATORS:
            pred = ChurnModel(est).fit(v_train).predict(v_test)
            for ctype in v_test["customer_type"].unique():
                rows = (v_test["customer_type"] == ctype).to_numpy()
                if v_test.loc[rows, "churned"].nunique() == 2:
                    choice.setdefault(ctype, {})[est] = round(float(roc_auc_score(v_test.loc[rows, "churned"], pred[rows])), 4)
    result["validation_auc"] = choice
    # max() keeps the first of equal scores, i.e. the simplest estimator
    result["estimator"] = {ctype: max(scores, key=scores.get) for ctype, scores in choice.items()} or "logistic"
    result["validation_inconclusive"] = [ctype for ctype, scores in choice.items() if len(set(scores.values())) == 1]

    train, test = churn_snapshot(sales, end - 2 * day, horizon), churn_snapshot(sales, end - day, horizon)
    result["test_customers"] = int(len(test))
    if train.empty or test.empty:
        return result
    rule = churn_risk(test)
    scores = {"model": ChurnModel(result["estimator"]).fit(train).predict(test), "rule": rule,
              "rule_inverted": 1 - rule}
    result["test_churn_rate"] = float(test["churned"].mean())
    for group, rows in _groups(test).items():
        y = test.loc[rows, "churned"]
        if y.nunique() == 2:
            for name, score in scores.items():
                result[f"auc_{name}_{group}"] = float(roc_auc_score(y, score[rows]))
            for key, value in churn_metrics(y, scores["model"][rows]).items():
                result[f"{key}_model_{group}"] = value
    # the fairest simple bar: the rule in whichever direction ranks better
    result["auc_rule_best_all"] = max(result.get("auc_rule_all", 0), result.get("auc_rule_inverted_all", 0))

    bins = pd.cut(scores["model"], [0, .2, .4, .6, .8, 1.0], include_lowest=True)
    calib = test.assign(pred=scores["model"], bin=bins.astype(str)).groupby("bin").agg(
        customers=("churned", "size"), predicted=("pred", "mean"), observed=("churned", "mean"))
    result["calibration"] = calib.round(3).reset_index().to_dict(orient="records")
    return result


def main():
    print("=" * 70)
    print("SUPPLYMIND-AI — CUSTOMER SEGMENTATION")
    print("=" * 70)

    data = pd.read_csv(SEGMENTATION_PATH)
    customers = pd.read_csv(CUSTOMER_PATH)
    customers = customers.merge(data[["customerid"]], on="customerid")  # same order/rows
    X = data[SEGMENTATION_FEATURES]

    print("Scoring k...")
    k_scores = score_k(X)
    best_k = int(k_scores.sort_values("silhouette", ascending=False).iloc[0]["k"])
    k = SEGMENT_K or best_k
    print(f"Best silhouette k={best_k}; using k={k}")

    model = make_model(k).fit(X)
    customers["cluster"] = model[-1].labels_

    print("Churn risk...")
    sales, end = churn_data(pd.read_csv(SALES_PATH, parse_dates=["orderdate"]))
    churn_eval = evaluate_churn(sales, end=end)
    churn_model = ChurnModel(churn_eval["estimator"]).fit(
        churn_snapshot(sales, end - pd.Timedelta(days=CHURN_HORIZON_DAYS), CHURN_HORIZON_DAYS))
    learned = churn_model.predict(churn_snapshot(sales, end))
    customers["churn_risk"] = customers["customerid"].map(learned).fillna(churn_risk(customers))
    print(f"  estimator per type {churn_eval['estimator']} (validation AUC {churn_eval['validation_auc']}); "
          f"out-of-time AUC: model {churn_eval.get('auc_model_all', float('nan')):.3f} "
          f"vs recency rule {churn_eval.get('auc_rule_all', float('nan')):.3f} "
          f"(inverted {churn_eval.get('auc_rule_inverted_all', float('nan')):.3f})")

    profiles = profile_segments(customers)
    names = name_segments(profiles, customers)
    profiles["segment"] = profiles["cluster"].map(names)
    profiles["recommended_action"] = profiles["segment"].str.replace(r" \d+$", "", regex=True).map(ACTIONS)
    profiles["revenue_share"] = profiles["total_revenue"] / profiles["total_revenue"].sum()
    profiles = profiles.sort_values("total_revenue", ascending=False)
    customers["segment"] = customers["cluster"].map(names)

    comparison = compare_hierarchical(X, model[-1].labels_, k)
    stability = cluster_stability(X, model[-1].labels_, k)
    davies_bouldin = float(davies_bouldin_score(model[:-1].transform(X), model[-1].labels_))
    print(f"Bootstrap stability ARI {stability['bootstrap_ari_mean']:.2f} (min {stability['bootstrap_ari_min']:.2f}); "
          f"Davies-Bouldin {davies_bouldin:.2f}")
    print(f"Hierarchical vs K-Means ARI: {comparison['adjusted_rand_index']:.2f}")

    segments = customers[[
        "customerid", "customer_type", "territoryid", "segment", "cluster", "recency_days", "frequency",
        "monetary", "avg_order_value", "distinct_categories", "favourite_category", "rfm_score", "churn_risk",
    ]].rename(columns={"monetary": "lifetime_value"})
    save_output(segments, "segmentation", "customer_segments.csv")
    save_output(profiles, "segmentation", "segment_profiles.csv")
    save_output(k_scores, "segmentation", "k_selection.csv")
    save_model(model, "customer_segmentation", {"k": k, "features": SEGMENTATION_FEATURES, "segments": names})

    metrics = {
        "k": k,
        "best_silhouette_k": best_k,
        "silhouette": float(k_scores.set_index("k").loc[k, "silhouette"]),
        "hierarchical_comparison": comparison,
        "stability": stability,
        "davies_bouldin": davies_bouldin,
        "segments": {names[c]: int(n) for c, n in customers["cluster"].value_counts().items()},
        "customers": int(len(customers)),
        "churn": churn_eval,
    }
    save_metrics("segmentation", metrics)

    view = profiles[["segment", "customers", "median_recency_days", "avg_frequency", "median_monetary",
                     "revenue_share", "store_share", "avg_churn_risk", "recommended_action"]].copy()
    for col in ["revenue_share", "store_share"]:
        view[col] = (view[col] * 100).map("{:.1f}%".format)
    write_report("segmentation_results.md", [
        "# Customer Segmentation Results",
        "",
        f"K-Means on {len(SEGMENTATION_FEATURES)} behavioural features "
        f"({', '.join(SEGMENTATION_FEATURES)}), {len(customers):,} customers.",
        "",
        f"- k = **{k}** (silhouette {metrics['silhouette']:.3f}; best silhouette was k={best_k}). "
        "k is fixed in config for interpretability: fewer clusters merge one-time and repeat bike buyers.",
        f"- Hierarchical (Ward) on a {comparison['sample_size']:,}-customer sample: silhouette "
        f"{comparison['silhouette_hierarchical']:.3f} vs K-Means {comparison['silhouette_kmeans']:.3f}; "
        f"agreement (ARI) {comparison['adjusted_rand_index']:.2f}. K-Means is kept: it scales to all customers "
        "and assigns new customers directly.",
        f"- Stability: refitting on 10 random 80% samples reproduces the segments with ARI "
        f"{stability['bootstrap_ari_mean']:.2f} on average (min {stability['bootstrap_ari_min']:.2f}); "
        f"Davies-Bouldin index {davies_bouldin:.2f} (lower = more separated).",
        "",
        "## Segments",
        "",
        df_to_markdown(view, floatfmt=",.2f"),
        "",
        "## Choosing k",
        "",
        k_scores.assign(k=k_scores["k"].astype(int).astype(str)).to_markdown(index=False, floatfmt=(".3f", ".3f", ",.0f")),
        "",
        "## Churn risk",
        "",
        f"Probability of no order in the next {CHURN_HORIZON_DAYS} days (one model per customer type, chosen on a validation window). "
        f"Out-of-time check: trained {2 * CHURN_HORIZON_DAYS} days before the last order, scored "
        f"{CHURN_HORIZON_DAYS} days before it, compared with who really ordered afterwards "
        f"({churn_eval['test_customers']:,} customers). AUC: 0.5 = random, 1.0 = perfect ranking.",
        "",
        f"Data cut at {churn_eval.get('data_end')} (last month complete in both channels). Estimator chosen on an "
        f"earlier window (fit {3 * CHURN_HORIZON_DAYS} days before the end, scored {2 * CHURN_HORIZON_DAYS} days "
        f"before): **{churn_eval.get('estimator')}** (validation AUC {churn_eval.get('validation_auc')}).",
        "",
        churn_table(churn_eval),
        "",
        "The recency rule ranks individuals backwards (AUC < 0.5): recent one-time buyers churn more than older "
        "repeat buyers. The fair simple bar is the inverted rule.",
        "",
        (f"Validation could not separate the estimators for: {', '.join(churn_eval['validation_inconclusive'])} "
         "(no learnable model in the earlier window, so every candidate fell back to the raw rule). The tie goes to the "
         "simplest estimator; that tie-break was set after the test window had been seen, so the test score for "
         "these customers is not a clean holdout estimate."
         if churn_eval.get("validation_inconclusive") else ""),
        "",
        "Calibration (test window, all customers):",
        "",
        pd.DataFrame(churn_eval.get("calibration", [])).to_markdown(index=False, floatfmt=".3f"),
        "",
        f"> Horizon {CHURN_HORIZON_DAYS} days for both types. Individuals' median gap to a second order is about "
        "a year, so for them the label mostly means 'no purchase in the next 6 months', not lost for good.",
    ])
    return metrics


def churn_table(result: dict) -> str:
    rows = []
    for group in ["all", "individual", "store"]:
        if f"auc_model_{group}" in result:
            rows.append({
                "customers": group,
                "churn rate": result.get(f"base_rate_model_{group}"),
                "AUC model": result[f"auc_model_{group}"],
                "PR-AUC model": result.get(f"pr_auc_model_{group}"),
                "Brier model": result.get(f"brier_model_{group}"),
                "Brier constant": result.get(f"brier_constant_model_{group}"),
                "precision @0.8": result.get(f"precision_at_0.8_model_{group}"),
                "recall @0.8": result.get(f"recall_at_0.8_model_{group}"),
                "AUC rule": result.get(f"auc_rule_{group}"),
                "AUC rule inverted": result.get(f"auc_rule_inverted_{group}"),
            })
    return pd.DataFrame(rows).to_markdown(index=False, floatfmt=".3f") if rows else "Not enough history to evaluate."


def cluster_stability(X: pd.DataFrame, labels: np.ndarray, k: int, n: int = 10, fraction: float = 0.8) -> dict:
    """
    Bootstrap stability: refit on random 80% subsamples, assign every customer, compare with the
    full-data labels (ARI). 1 = identical partitions; above ~0.8 is usually considered stable.
    """
    rng = np.random.default_rng(RANDOM_STATE)
    scores = []
    for i in range(n):
        idx = rng.choice(len(X), size=int(fraction * len(X)), replace=False)
        model = make_pipeline(StandardScaler(), KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE + i + 1))
        model.fit(X.iloc[idx])
        scores.append(adjusted_rand_score(labels, model.predict(X)))
    return {"bootstrap_ari_mean": float(np.mean(scores)), "bootstrap_ari_min": float(np.min(scores)), "runs": n}


if __name__ == "__main__":
    main()
