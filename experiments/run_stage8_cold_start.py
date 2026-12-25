"""
Stage 8: recommendations for products without sales history (cold start).

The production recommender knows only products with orders, so on the page of a just-launched product it can
offer nothing but recent bestsellers. Can catalogue metadata (known at launch) do better?

    popularity          recent bestsellers: what production can do today
    subcategory         mean similarity profile of the known products in the same subcategory
    metadata            the same, weighted by likeness: same model, same subcategory, same category, close price
    metadata + pop      metadata blended with recent popularity, weight chosen on the first wave

Protocol
    AdventureWorks launched products in two large waves. A model is fitted on orders before the launch month
    and tested on baskets of the following 90 days that contain at least one product unseen in training.
        choice   wave of May 2012
        test     wave of May 2013, reported once for popularity and the choice
    task A   new product on the page -> is another (known) product of the basket in the top 5?
    task B   known products in the basket -> is the new product in the top 5? New products get the mean score of
             their metadata neighbours. Production scores 0 by construction.
    rule     adopt only if task A beats popularity on both waves and the 95% bootstrap CI on test is above zero.

    python -m experiments.run_stage8_cold_start
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from config.config import TOP_N_RECOMMENDATIONS as TOP_N
from experiments.backtest import RESULTS_DIR
from models.recommendation import BASKETS_PATH, PRODUCTS_PATH, Recommender

WAVES = {"choice": pd.Timestamp("2012-05-01"), "test": pd.Timestamp("2013-05-01")}
WINDOW = pd.Timedelta(days=90)
WEIGHTS = [0.3, 0.5, 0.7, 0.9]


def likeness(product: int, known: np.ndarray, catalogue: pd.DataFrame, mode: str) -> np.ndarray:
    """Non-negative weight of every known product as a stand-in for `product`; sums to 1 (or 0)."""
    p, k = catalogue.loc[product], catalogue.loc[known]
    same_sub = (k["subcategory"] == p["subcategory"]).to_numpy(float)
    if mode == "subcategory":
        weight = same_sub
    else:
        same_model = (k["productmodelid"] == p["productmodelid"]).to_numpy(float)
        same_cat = (k["category"] == p["category"]).to_numpy(float)
        price = np.exp(-np.abs(np.log1p(k["listprice"].to_numpy(float)) - np.log1p(p["listprice"])))
        weight = (4 * same_model + 2 * same_sub + 0.25 * same_cat) * price
    return weight / weight.sum() if weight.sum() else weight


def tasks(orders: pd.DataFrame, known: set, seed: int = 42) -> tuple[list, list]:
    rng = np.random.default_rng(seed)
    page, basket = [], []
    for _, items in orders.groupby("salesorderid")["productid"]:
        new, old = [p for p in items if p not in known], [p for p in items if p in known]
        if new and old:
            chosen = new[rng.integers(len(new))]
            page.append((chosen, set(old)))
            basket.append((old, set(new)))
    return page, basket


def top(score: np.ndarray, ids: np.ndarray, n: int = TOP_N) -> set:
    return set(ids[np.argsort(-score, kind="stable")[:n]])


def normalise(v: np.ndarray) -> np.ndarray:
    return v / v.max() if v.max() > 0 else v


def page_hits(model: Recommender, page: list, catalogue: pd.DataFrame, method: str, weight: float) -> np.ndarray:
    popularity, cache = model.recent_popularity_[None], {}
    for product in {p for p, _ in page}:
        if method == "popularity":
            score = popularity
        else:
            profile = normalise(likeness(product, model.products_, catalogue, method) @ model.similarity_)
            score = weight * profile + (1 - weight) * popularity
        cache[product] = top(score, model.products_)
    return np.array([bool(cache[p] & old) for p, old in page], float)


def basket_hits(model: Recommender, basket: list, new: list, catalogue: pd.DataFrame, method: str, weight: float) -> np.ndarray:
    """New products inherit the score their neighbours get for the same basket."""
    like = np.vstack([likeness(p, model.products_, catalogue, method) for p in new])
    ids = np.concatenate([model.products_, np.array(new)])
    hits = []
    for old, bought in basket:
        idx = [model.index_[p] for p in old]
        known = weight * normalise(model.similarity_[idx].sum(axis=0)) + (1 - weight) * model.recent_popularity_[None]
        score = np.concatenate([known, like @ known])
        score[idx] = -np.inf
        hits.append(bool(top(score, ids) & bought))
    return np.array(hits, float)


def main() -> pd.DataFrame:
    baskets = pd.read_csv(BASKETS_PATH, parse_dates=["orderdate"]).sort_values("orderdate")
    catalogue = pd.read_csv(PRODUCTS_PATH).set_index("productid")
    rows, choice = [], None
    for split, launch in WAVES.items():
        train = baskets[baskets["orderdate"] < launch]
        test = baskets[(baskets["orderdate"] >= launch) & (baskets["orderdate"] < launch + WINDOW)]
        model = Recommender().fit(train)
        page, basket = tasks(test, set(model.products_))
        new = sorted(set(test["productid"]) - set(model.products_))
        candidates = [("popularity", 0.0)] + [(m, w) for m in ("subcategory", "metadata") for w in [1.0, *WEIGHTS]]
        if split == "test":
            candidates = [("popularity", 0.0), choice]
        base = page_hits(model, page, catalogue, "popularity", 0.0)
        for method, weight in candidates:
            hit = page_hits(model, page, catalogue, method, weight)
            into = np.zeros(len(basket)) if method == "popularity" else \
                basket_hits(model, basket, new, catalogue, method, weight)
            idx = np.random.default_rng(42).integers(0, len(page), size=(1000, len(page)))
            low, high = np.percentile((hit - base)[idx].mean(axis=1), [2.5, 97.5])
            rows.append({"split": split, "launch": str(launch.date()), "method": method, "weight": weight,
                         "new_products": len(new), "orders": len(page), f"new_product_page_hit@{TOP_N}": hit.mean(),
                         "diff": (hit - base).mean(), "ci_low": low, "ci_high": high,
                         f"new_product_offered_hit@{TOP_N}": into.mean()})
        if split == "choice":
            best = max((r for r in rows if r["method"] != "popularity"), key=lambda r: r[f"new_product_page_hit@{TOP_N}"])
            choice = (best["method"], best["weight"])
            print("Choice on the 2012 wave:", choice)
    table = pd.DataFrame(rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(RESULTS_DIR / "stage8_cold_start.csv", index=False)
    print(table.round(3).to_string(index=False))
    return table


if __name__ == "__main__":
    main()
