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

Churn risk (0-1, heuristic): days since last order relative to twice the
customer's usual gap between orders (repeat customers) or the typical
gap of repeat customers of the same type (one-time customers).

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
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from config.config import FEATURE_DIR, RANDOM_STATE, SEGMENT_K, SEGMENT_K_RANGE, SILHOUETTE_SAMPLE
from models.utils import df_to_markdown, save_metrics, save_model, save_output, write_report
from scripts.feature_engineering.build_segmentation_dataset import SEGMENTATION_FEATURES

SEGMENTATION_PATH = FEATURE_DIR / "customers" / "segmentation_dataset.csv"
CUSTOMER_PATH = FEATURE_DIR / "customers" / "customer_features.csv"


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
    repeat = customers[customers["frequency"] > 1]
    typical_gap = repeat.groupby("customer_type")["avg_days_between_orders"].median()
    expected_gap = customers["avg_days_between_orders"].fillna(customers["customer_type"].map(typical_gap))
    expected_gap = expected_gap.fillna(repeat["avg_days_between_orders"].median()).clip(lower=30)
    return (customers["recency_days"] / (2 * expected_gap)).clip(0, 1).round(3)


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
    customers["churn_risk"] = churn_risk(customers)

    profiles = profile_segments(customers)
    names = name_segments(profiles, customers)
    profiles["segment"] = profiles["cluster"].map(names)
    profiles["recommended_action"] = profiles["segment"].str.replace(r" \d+$", "", regex=True).map(ACTIONS)
    profiles["revenue_share"] = profiles["total_revenue"] / profiles["total_revenue"].sum()
    profiles = profiles.sort_values("total_revenue", ascending=False)
    customers["segment"] = customers["cluster"].map(names)

    comparison = compare_hierarchical(X, model[-1].labels_, k)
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
        "segments": {names[c]: int(n) for c, n in customers["cluster"].value_counts().items()},
        "customers": int(len(customers)),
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
        "",
        "## Segments",
        "",
        df_to_markdown(view, floatfmt=",.2f"),
        "",
        "## Choosing k",
        "",
        k_scores.assign(k=k_scores["k"].astype(int).astype(str)).to_markdown(index=False, floatfmt=(".3f", ".3f", ",.0f")),
    ])
    return metrics


if __name__ == "__main__":
    main()
