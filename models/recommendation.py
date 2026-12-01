"""
Phase 9 — Product Recommendation

"Customers who bought this also bought..." and per-customer suggestions.

Methods (all scored from a context set of products S -> candidate j):
    Popularity          how many orders contain j (baseline)
    Association Rules   sum over i in S of confidence(i -> j), only for pairs
                        bought together in >= MIN_PAIR_ORDERS orders and lift > 1
    Item-Item CF        sum over i in S of cosine similarity between the
                        customer-purchase vectors of i and j
    Hybrid              w * normalised CF score + (1 - w) * recent popularity
                        (pure CF over-recommends niche items; popularity alone
                        ignores the context — the blend beats both)

Hybrid refinements (each kept because it improved the validation window,
then confirmed on the holdout):
    recent popularity   orders are weighted 0.5 ** (age / POPULARITY_HALF_LIFE_DAYS),
                        so the blend follows the current product range
    by customer type    customer recommendations use the popularity of
                        their own type (Store vs Individual)
    buy again           82% of resellers re-order products they bought
                        before; for Store customers those come first
                        (REBUY_FOR_STORES). Individuals rarely re-buy, so
                        they only get products they have not bought.
The Popularity method stays the plain all-time baseline.

Evaluation (time-based)
    validation          the 90 days before the holdout -> tunes the Hybrid
                        weight w, separately for each task
    holdout             the last 90 days -> final scores for every method

    Basket completion   hide one product from each multi-product order;
                        hit if it appears in the top-N for the rest of the basket
                        (used for "customers also bought" on product pages)
    Next purchase       for customers with earlier history: hit if any product
                        they bought later is in their top-N (used for
                        per-customer recommendations). Also reported for
                        NEW products only (excluding re-orders).

Only products sold in the last 90 days are recommended (no discontinued items).

Outputs
    outputs/recommendation/product_recommendations.csv   top-N per product
    outputs/recommendation/customer_recommendations.csv  top-N per customer
    outputs/recommendation/evaluation.csv
    outputs/recommendation/metrics.json
    reports/recommendation_results.md

    python -m models.recommendation
"""

import numpy as np
import pandas as pd
from scipy import sparse

from config.config import (
    FEATURE_DIR,
    MIN_PAIR_ORDERS,
    POPULARITY_HALF_LIFE_DAYS,
    RANDOM_STATE,
    REBUY_FOR_STORES,
    TOP_N_RECOMMENDATIONS,
)
from models.utils import df_to_markdown, save_metrics, save_model, save_output, write_report

BASKETS_PATH = FEATURE_DIR / "products" / "order_baskets.csv"
PRODUCTS_PATH = FEATURE_DIR / "products" / "product_features.csv"

HOLDOUT_DAYS = 90
METHODS = ["Popularity", "Association Rules", "Item-Item CF", "Hybrid"]


class Recommender:
    """Co-occurrence based recommender fitted on (order, customer, product) rows."""

    def __init__(self, min_pair_orders: int = MIN_PAIR_ORDERS,
                 popularity_half_life=POPULARITY_HALF_LIFE_DAYS, rebuy_for_stores: bool = REBUY_FOR_STORES):
        self.min_pair_orders = min_pair_orders
        self.popularity_half_life = popularity_half_life
        self.rebuy_for_stores = rebuy_for_stores

    def fit(self, baskets: pd.DataFrame, candidate_products=None):
        self.products_ = np.sort(baskets["productid"].unique())
        self.index_ = {p: i for i, p in enumerate(self.products_)}
        n_products = len(self.products_)

        cols = baskets["productid"].map(self.index_).to_numpy()
        order_codes, _ = pd.factorize(baskets["salesorderid"])
        customer_codes, _ = pd.factorize(baskets["customerid"])
        ones = np.ones(len(baskets))

        orders = sparse.csr_matrix((ones, (order_codes, cols)), shape=(order_codes.max() + 1, n_products))
        orders.data[:] = 1
        customers = sparse.csr_matrix((ones, (customer_codes, cols)), shape=(customer_codes.max() + 1, n_products))
        customers.data[:] = 1

        # Association rules from order co-occurrence
        co = (orders.T @ orders).toarray()
        item_orders = np.diag(co).astype(float)
        self.n_orders_ = orders.shape[0]
        self.pair_orders_ = co
        np.fill_diagonal(self.pair_orders_, 0)
        self.support_ = item_orders / self.n_orders_
        self.confidence_ = self.pair_orders_ / np.maximum(item_orders[:, None], 1)
        self.lift_ = self.confidence_ / np.maximum(self.support_[None, :], 1e-12)
        valid = (self.pair_orders_ >= self.min_pair_orders) & (self.lift_ > 1)
        self.rule_score_ = np.where(valid, self.confidence_, 0.0)

        # Item-item cosine similarity from customer purchase vectors
        cu = (customers.T @ customers).toarray().astype(float)
        norms = np.sqrt(np.diag(cu))
        self.similarity_ = cu / np.maximum(np.outer(norms, norms), 1e-12)
        np.fill_diagonal(self.similarity_, 0)

        self.popularity_ = item_orders / item_orders.max()          # all-time baseline
        self.recent_popularity_ = self._recent_popularity(baskets, cols)

        allowed = np.ones(n_products, bool)
        if candidate_products is not None:
            allowed = np.isin(self.products_, list(candidate_products))
        self.allowed_ = allowed
        return self

    def _recent_popularity(self, baskets: pd.DataFrame, cols: np.ndarray) -> dict:
        """Recency-weighted order counts, overall (key None) and per customer type."""
        weights = np.ones(len(baskets))
        if self.popularity_half_life and "orderdate" in baskets:
            dates = pd.to_datetime(baskets["orderdate"])
            weights = 0.5 ** ((dates.max() - dates).dt.days.to_numpy() / self.popularity_half_life)
        groups = {None: np.ones(len(baskets), bool)}
        if "customer_type" in baskets:
            groups.update({t: (baskets["customer_type"] == t).to_numpy() for t in baskets["customer_type"].unique()})
        popularity = {}
        for key, mask in groups.items():
            counts = np.bincount(cols[mask], weights=weights[mask], minlength=len(self.products_))
            popularity[key] = counts / counts.max() if counts.max() > 0 else counts
        return popularity

    def scores(self, context, method: str, weight: float = 0.5, customer_type=None) -> np.ndarray:
        idx = [self.index_[p] for p in context if p in self.index_]
        recent = self.recent_popularity_.get(customer_type, self.recent_popularity_[None])
        if method == "Popularity":
            score = self.popularity_.copy()
        elif not idx:
            score = recent.copy()
        elif method == "Association Rules":
            score = self.rule_score_[idx].sum(axis=0)
        elif method == "Item-Item CF":
            score = self.similarity_[idx].sum(axis=0)
        elif method == "Hybrid":
            cf = self.similarity_[idx].sum(axis=0)
            cf = cf / cf.max() if cf.max() > 0 else cf
            score = weight * cf + (1 - weight) * recent
        else:
            raise ValueError(method)
        score = score.astype(float)
        score[~self.allowed_] = -np.inf
        score[idx] = -np.inf  # never recommend what is already in the context
        return score

    def recommend(self, context, n: int = TOP_N_RECOMMENDATIONS, method: str = "Hybrid",
                  weight: float = 0.5, customer_type=None, history=()) -> list:
        """
        Top-n products for a context. For a customer, pass `customer_type` and
        `history` (every product they bought): with the Hybrid method, Store
        customers then get their past products first ("Buy again").
        """
        score = self.scores(context, method, weight, customer_type)
        if method == "Hybrid" and self.rebuy_for_stores and customer_type == "Store":
            idx = [self.index_[p] for p in history if p in self.index_]
            popularity = self.recent_popularity_.get(customer_type, self.recent_popularity_[None])
            score[idx] = np.where(self.allowed_[idx], 1.0 + popularity[idx], -np.inf)
        top = np.argsort(-score)[:n]
        return [self.products_[i] for i in top if np.isfinite(score[i])]


# ============================================================
# Evaluation
# ============================================================

WEIGHT_GRID = [0.1, 0.3, 0.5, 0.7, 0.9]


def split_by_time(baskets: pd.DataFrame, end=None):
    """Split into (before cutoff, last HOLDOUT_DAYS up to `end`, cutoff)."""
    end = end if end is not None else baskets["orderdate"].max()
    cutoff = end - pd.Timedelta(days=HOLDOUT_DAYS)
    window = baskets[baskets["orderdate"] <= end]
    return window[window["orderdate"] <= cutoff], window[window["orderdate"] > cutoff], cutoff


def recent_context(products, limit: int = 10) -> list:
    """The `limit` most recently bought distinct products (input sorted by date)."""
    return list(dict.fromkeys(reversed(list(products))))[:limit]


def build_tasks(train: pd.DataFrame, test: pd.DataFrame, known: set):
    rng = np.random.default_rng(RANDOM_STATE)
    basket_tasks = []
    for _, items in test.groupby("salesorderid")["productid"]:
        items = [p for p in items if p in known]
        if len(items) >= 2:
            held_out = items[rng.integers(len(items))]
            basket_tasks.append(([p for p in items if p != held_out], held_out))

    recent = train.groupby("customerid")["productid"].apply(recent_context)
    bought = train.groupby("customerid")["productid"].apply(set)
    types = customer_types(train)
    future = test.groupby("customerid")["productid"].apply(set)
    customers = recent.index.intersection(future.index)
    # (recent products as context, products bought later, everything bought before, customer type)
    next_tasks = [(recent[c], future[c], bought[c], types.get(c)) for c in customers]
    return basket_tasks, next_tasks


def customer_types(baskets: pd.DataFrame) -> pd.Series:
    if "customer_type" not in baskets:
        return pd.Series(dtype=object)
    return baskets.groupby("customerid")["customer_type"].first()


def basket_hit(model, tasks, n, method, weight=0.5) -> float:
    """Product-page task: the viewer is unknown, so no customer type."""
    return float(np.mean([held in model.recommend(ctx, n, method, weight) for ctx, held in tasks]))


def next_hits(model, tasks, n, method, weight=0.5) -> tuple[float, float]:
    """(hit on any later purchase, hit on later purchases of NEW products only)."""
    any_hits, new_hits = [], []
    for ctx, future, bought, ctype in tasks:
        recs = set(model.recommend(ctx, n, method, weight, customer_type=ctype, history=bought))
        any_hits.append(bool(recs & future))
        if future - bought:
            new_hits.append(bool(recs & (future - bought)))
    return float(np.mean(any_hits)), float(np.mean(new_hits))


def tune_weights(baskets: pd.DataFrame, holdout_cutoff, n: int) -> dict:
    """Pick the Hybrid weight per task on the window just before the holdout."""
    train, validation, _ = split_by_time(baskets, end=holdout_cutoff)
    model = Recommender().fit(train)
    basket_tasks, next_tasks = build_tasks(train, validation, set(model.products_))
    basket_scores = {w: basket_hit(model, basket_tasks, n, "Hybrid", w) for w in WEIGHT_GRID}
    next_scores = {w: next_hits(model, next_tasks, n, "Hybrid", w)[0] for w in WEIGHT_GRID}
    weights = {"basket": max(basket_scores, key=basket_scores.get), "customer": max(next_scores, key=next_scores.get)}
    print(f"  validation basket hit@{n} by weight: {', '.join(f'{w}: {v:.3f}' for w, v in basket_scores.items())}")
    print(f"  validation next-purchase hit@{n} by weight: {', '.join(f'{w}: {v:.3f}' for w, v in next_scores.items())}")
    print(f"  chosen weights: {weights}")
    return weights


def ndcg(recs: list, relevant: set, n: int) -> float:
    """Binary-relevance NDCG@n."""
    gain = sum(1 / np.log2(rank + 2) for rank, p in enumerate(recs[:n]) if p in relevant)
    ideal = sum(1 / np.log2(rank + 2) for rank in range(min(len(relevant), n)))
    return gain / ideal if ideal else 0.0


def ranking_metrics(model, basket_tasks, next_tasks, n, method, weights, groups: pd.Series | None = None) -> dict:
    """
    Beyond hit rate: NDCG@n on both tasks; precision / recall @n on next purchase; catalogue
    coverage (share of recommendable products that appear in any list) and intra-list diversity
    (distinct subcategories / list length) over both tasks.
    """
    shown, basket_ndcg, prec, rec, next_ndcg, diversity = set(), [], [], [], [], []
    for ctx, held in basket_tasks:
        recs = model.recommend(ctx, n, method, weights["basket"])
        shown.update(recs)
        basket_ndcg.append(ndcg(recs, {held}, n))
        if groups is not None and recs:
            diversity.append(groups.reindex(recs).nunique() / len(recs))
    for ctx, future, bought, ctype in next_tasks:
        recs = model.recommend(ctx, n, method, weights["customer"], customer_type=ctype, history=bought)
        shown.update(recs)
        hits = len(set(recs) & future)
        prec.append(hits / n)
        rec.append(hits / len(future))
        next_ndcg.append(ndcg(recs, future, n))
    return {
        f"basket_ndcg@{n}": float(np.mean(basket_ndcg)),
        f"next_precision@{n}": float(np.mean(prec)),
        f"next_recall@{n}": float(np.mean(rec)),
        f"next_ndcg@{n}": float(np.mean(next_ndcg)),
        "catalog_coverage": len(shown) / max(int(model.allowed_.sum()), 1),
        "intra_list_diversity": float(np.mean(diversity)) if diversity else float("nan"),
    }


def evaluate(train: pd.DataFrame, test: pd.DataFrame, weights: dict, n: int = TOP_N_RECOMMENDATIONS,
             groups: pd.Series | None = None) -> pd.DataFrame:
    model = Recommender().fit(train)
    basket_tasks, next_tasks = build_tasks(train, test, set(model.products_))

    rows = []
    for method in METHODS:
        next_any, next_new = next_hits(model, next_tasks, n, method, weights["customer"])
        rows.append({
            "method": method,
            f"basket_hit@{n}": basket_hit(model, basket_tasks, n, method, weights["basket"]),
            f"next_purchase_hit@{n}": next_any,
            f"next_purchase_new_hit@{n}": next_new,
            **ranking_metrics(model, basket_tasks, next_tasks, n, method, weights, groups),
            "basket_tasks": len(basket_tasks),
            "next_purchase_customers": len(next_tasks),
        })
        print(f"  {method:18s} basket hit@{n} {rows[-1][f'basket_hit@{n}']:.3f} | "
              f"next-purchase hit@{n} {next_any:.3f} (new products only {next_new:.3f}) | "
              f"coverage {rows[-1]['catalog_coverage']:.2f}")
    return pd.DataFrame(rows)


# ============================================================
# Outputs
# ============================================================

def product_recommendations(model: Recommender, names: pd.Series, n: int, weight: float) -> pd.DataFrame:
    rows = []
    for product in model.products_[model.allowed_]:
        i = model.index_[product]
        for rank, rec in enumerate(model.recommend([product], n, "Hybrid", weight), start=1):
            j = model.index_[rec]
            together = int(model.pair_orders_[i, j])
            rule = model.rule_score_[i, j] > 0
            rows.append({
                "productid": product,
                "product_name": names.get(product),
                "rank": rank,
                "recommended_productid": rec,
                "recommended_name": names.get(rec),
                "orders_together": together,
                "confidence": round(float(model.confidence_[i, j]), 4),
                "lift": round(float(model.lift_[i, j]), 2),
                "similarity": round(float(model.similarity_[i, j]), 4),
                "source": "bought together" if rule else "similar customers / popular",
                "reason": (f"Bought together in {together:,} orders "
                           f"({model.confidence_[i, j]:.0%} of orders with this product)")
                          if rule else "Popular with customers who buy this product",
            })
    return pd.DataFrame(rows)


def customer_recommendations(model: Recommender, baskets: pd.DataFrame, names: pd.Series,
                             n: int, weight: float) -> pd.DataFrame:
    history = baskets.groupby("customerid")["productid"].apply(recent_context)
    bought = baskets.groupby("customerid")["productid"].apply(set)
    types = customer_types(baskets)
    rows = []
    for customer, recent in history.items():
        recs = model.recommend(recent, n, "Hybrid", weight, customer_type=types.get(customer),
                               history=bought[customer])
        for rank, rec in enumerate(recs, start=1):
            rows.append({"customerid": customer, "rank": rank, "recommended_productid": rec,
                         "recommended_name": names.get(rec),
                         "reason": "Buy again" if rec in bought[customer] else "New for you"})
    return pd.DataFrame(rows)


def main():
    print("=" * 70)
    print("SUPPLYMIND-AI — PRODUCT RECOMMENDATION")
    print("=" * 70)

    baskets = pd.read_csv(BASKETS_PATH, parse_dates=["orderdate"]).sort_values("orderdate")
    product_table = pd.read_csv(PRODUCTS_PATH).set_index("productid")
    names, subcategories = product_table["name"], product_table["subcategory"]
    n = TOP_N_RECOMMENDATIONS

    train, test, cutoff = split_by_time(baskets)
    print(f"Holdout: orders after {cutoff.date()} ({test['salesorderid'].nunique():,} orders)")
    print("Tuning Hybrid weights on the validation window...")
    weights = tune_weights(baskets, cutoff, n)
    print("Holdout evaluation:")
    evaluation = evaluate(train, test, weights, n, groups=subcategories)
    save_output(evaluation, "recommendation", "evaluation.csv")

    recent_products = baskets.loc[baskets["orderdate"] > cutoff, "productid"].unique()
    final = Recommender().fit(baskets, candidate_products=recent_products)

    by_product = product_recommendations(final, names, n, weights["basket"])
    save_output(by_product, "recommendation", "product_recommendations.csv")
    by_customer = customer_recommendations(final, baskets, names, n, weights["customer"])
    save_output(by_customer, "recommendation", "customer_recommendations.csv")

    rules = int(((final.rule_score_ > 0)).sum())
    eval_idx = evaluation.set_index("method")
    best = "Hybrid"
    metrics = {
        "method": best,
        "hybrid_weights": weights,
        "top_n": n,
        "holdout_days": HOLDOUT_DAYS,
        "evaluation": eval_idx.to_dict(orient="index"),
        "association_rules": rules,
        "products_with_recommendations": int(by_product["productid"].nunique()),
        "customers_with_recommendations": int(by_customer["customerid"].nunique()),
    }
    save_metrics("recommendation", metrics)
    save_model(final, "product_recommender", {
        "method": "Hybrid", "hybrid_weights": weights, "top_n": n,
        "holdout_basket_hit": float(eval_idx.loc["Hybrid", f"basket_hit@{n}"]),
        "holdout_next_purchase_hit": float(eval_idx.loc["Hybrid", f"next_purchase_hit@{n}"]),
        "recommendable_products": int(final.allowed_.sum()),
    })

    pop = eval_idx.loc["Popularity", f"basket_hit@{n}"]
    pop_next = eval_idx.loc["Popularity", f"next_purchase_hit@{n}"]
    pop_new = eval_idx.loc["Popularity", f"next_purchase_new_hit@{n}"]
    buy_again = int((by_customer["reason"] == "Buy again").sum())
    rules_view = by_product[by_product["source"] == "bought together"]
    top_rules = rules_view[rules_view["orders_together"] >= 50].sort_values("confidence", ascending=False)
    top_rules = top_rules.drop_duplicates(subset=["productid"]).head(10)

    write_report("recommendation_results.md", [
        "# Product Recommendation Results",
        "",
        f"Trained on {train['salesorderid'].nunique():,} orders, evaluated on the last {HOLDOUT_DAYS} days "
        f"({test['salesorderid'].nunique():,} orders).",
        "",
        f"**Method: Hybrid (item-item CF blended with popularity)**, weight tuned on the "
        f"{HOLDOUT_DAYS} days before the holdout (basket w={weights['basket']}, customer w={weights['customer']}). "
        f"Popularity in the blend is recency-weighted (half-life {POPULARITY_HALF_LIFE_DAYS} days) and, for "
        f"customers, by customer type; resellers get products they bought before first "
        f"({'on' if REBUY_FOR_STORES else 'off'}).",
        "",
        f"- Product page (basket completion) hit@{n}: **{eval_idx.loc[best, f'basket_hit@{n}']:.1%}** "
        f"vs popularity {pop:.1%}",
        f"- Customer next purchase hit@{n}: **{eval_idx.loc[best, f'next_purchase_hit@{n}']:.1%}** "
        f"vs popularity {pop_next:.1%}",
        f"- Customer next purchase, new products only: {eval_idx.loc[best, f'next_purchase_new_hit@{n}']:.1%} "
        f"vs popularity {pop_new:.1%} (re-orders excluded)",
        "",
        df_to_markdown(evaluation[["method", f"basket_hit@{n}", f"next_purchase_hit@{n}",
                                   f"next_purchase_new_hit@{n}", "basket_tasks", "next_purchase_customers"]]),
        "",
        "### Ranking quality, coverage and diversity",
        "",
        "NDCG@n weights hits by rank; precision / recall @n on the customer's later purchases; coverage = share of "
        "recommendable products that appear in any list; diversity = distinct subcategories per list.",
        "",
        df_to_markdown(evaluation[["method", f"basket_ndcg@{n}", f"next_precision@{n}", f"next_recall@{n}",
                                   f"next_ndcg@{n}", "catalog_coverage", "intra_list_diversity"]]),
        "",
        f"- {rules:,} association rules (pairs bought together in ≥{MIN_PAIR_ORDERS} orders with lift > 1)",
        f"- Recommendations for {metrics['products_with_recommendations']} products and "
        f"{metrics['customers_with_recommendations']:,} customers (only currently-selling products are suggested; "
        f"{buy_again:,} customer suggestions are \"Buy again\")",
        "",
        "## Strongest product associations (≥50 shared orders)",
        "",
        df_to_markdown(top_rules[["product_name", "recommended_name", "orders_together", "confidence", "lift"]],
                       floatfmt=",.2f"),
    ])
    return metrics


if __name__ == "__main__":
    main()
