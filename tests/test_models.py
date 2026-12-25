import numpy as np
import pandas as pd
import pytest

from models.inventory import optimise
from models.recommendation import Recommender
from models.segmentation import ChurnModel, churn_risk, churn_snapshot, name_segments


def inventory_row(**overrides):
    row = dict(productid=1, name="P", category="Bikes", abc_class="A", standardcost=100.0, reorderpoint=10,
               safetystocklevel=5, current_stock=100, avg_monthly_demand=30.0, std_monthly_demand=5.0,
               months_with_demand=12, lead_time_days=30, forecast_quantity=30.0, lower_bound=20.0,
               upper_bound=40.0, finishedgoodsflag=1, is_active=1)
    row.update(overrides)
    return row


def test_inventory_statuses():
    df = pd.DataFrame([
        inventory_row(productid=1, current_stock=0),                              # stockout risk
        inventory_row(productid=2, current_stock=40),                             # reorder
        inventory_row(productid=3, current_stock=1000),                           # overstock
        inventory_row(productid=4, finishedgoodsflag=0),                          # component
        inventory_row(productid=5, is_active=0, current_stock=50),                # discontinued
        inventory_row(productid=6, forecast_quantity=np.nan, avg_monthly_demand=0, std_monthly_demand=0,
                      months_with_demand=0, current_stock=20),                    # dead stock
    ])
    out = optimise(df).set_index("productid")
    assert out.loc[[1, 2, 3, 4, 5, 6], "status"].tolist() == [
        "Stockout Risk", "Reorder", "Overstock", "Component", "Discontinued", "Dead Stock"]
    assert out.loc[1, "recommended_order"] > 0 and out.loc[1, "priority"] == "High"
    assert out.loc[5, "recommended_order"] == 0           # never reorder discontinued items
    assert out.loc[3, "excess_units"] > 0


def test_service_level_backtest_counts_covered_months(tmp_path):
    from models.inventory import backtest_service_level
    path = tmp_path / "test_predictions.csv"
    pd.DataFrame({"actual": [10, 10, 30, 10], "prediction_model": [10, 10, 10, 10],
                  "lower_bound": [5, 5, 5, 5], "upper_bound": [15, 15, 15, 15]}).to_csv(path, index=False)
    result = backtest_service_level(path)       # buffer = 1.65 * 10 / 2.563 ~ 6.4 units
    assert result["achieved"] == pytest.approx(0.75)
    assert backtest_service_level(tmp_path / "missing.csv") == {}


def test_eoq_formula():
    out = optimise(pd.DataFrame([inventory_row()])).iloc[0]
    expected = np.sqrt(2 * 30 * 12 * 50 / (0.25 * 100))
    assert out["eoq"] == pytest.approx(np.ceil(expected))


def test_recommender_learns_pairs_and_excludes_context():
    baskets = pd.DataFrame({
        "salesorderid": np.repeat(range(20), 2),
        "customerid": np.repeat(range(20), 2),
        "productid": [1, 2] * 15 + [3, 4] * 5,
    })
    model = Recommender(min_pair_orders=2).fit(baskets)
    assert model.recommend([1], n=1, method="Association Rules") == [2]
    assert 1 not in model.recommend([1], n=3, method="Hybrid")


def test_recommender_respects_candidate_filter():
    baskets = pd.DataFrame({"salesorderid": [1, 1, 2, 2], "customerid": [1, 1, 2, 2], "productid": [1, 2, 1, 3]})
    model = Recommender(min_pair_orders=1).fit(baskets, candidate_products=[3])
    assert model.recommend([1], n=3) == [3]


def test_hybrid_popularity_favours_recent_orders_but_baseline_does_not():
    old = pd.DataFrame({"salesorderid": range(10), "customerid": range(10), "productid": 1,
                        "orderdate": pd.Timestamp("2024-01-01")})
    new = pd.DataFrame({"salesorderid": range(10, 13), "customerid": range(10, 13), "productid": 2,
                        "orderdate": pd.Timestamp("2024-06-01")})
    model = Recommender(popularity_half_life=30).fit(pd.concat([old, new]))
    assert model.recommend([], n=1, method="Popularity") == [1]     # all-time baseline unchanged
    assert model.recommend([], n=1, method="Hybrid") == [2]         # recent popularity


def test_buy_again_only_for_store_customers():
    baskets = pd.DataFrame({
        "salesorderid": [1, 2, 3, 4, 5], "customerid": [1, 2, 3, 4, 5], "productid": [7, 8, 8, 8, 9],
        "orderdate": pd.Timestamp("2024-01-01"), "customer_type": ["Store"] * 5,
    })
    model = Recommender(min_pair_orders=1).fit(baskets)
    assert model.recommend([9], n=1, customer_type="Store", history={7, 9}) == [7]
    assert model.recommend([9], n=1, customer_type="Individual", history={7, 9}) == [8]
    assert Recommender(min_pair_orders=1, rebuy_for_stores=False).fit(baskets).recommend(
        [9], n=1, customer_type="Store", history={7, 9}) == [8]


def test_segment_naming_rules():
    customers = pd.DataFrame({"customer_type": ["Individual"] * 4, "monetary": [10, 20, 1000, 2000],
                              "recency_days": [100, 100, 100, 100]})
    profiles = pd.DataFrame({
        "cluster": [0, 1, 2, 3],
        "store_share": [1.0, 0, 0, 0],
        "median_monetary": [5000, 3000, 1500, 15],
        "avg_frequency": [6, 3, 1, 1],
        "median_recency_days": [90, 90, 90, 10],
    })
    names = name_segments(profiles, customers)
    assert names == {0: "Reseller Accounts", 1: "Loyal High-Value", 2: "One-Time Big Spenders", 3: "New Low-Value"}


def _orders(rows):
    df = pd.DataFrame(rows, columns=["customerid", "orderdate", "customer_type"])
    df["orderdate"] = pd.to_datetime(df["orderdate"])
    df["salesorderid"] = range(len(df))
    return df.assign(revenue=100.0, onlineorderflag=1, productid=1, category="Bikes")


def test_churn_snapshot_labels_who_orders_again():
    sales = _orders([(1, "2024-01-10", "Individual"), (1, "2024-03-01", "Individual"),
                     (2, "2024-01-20", "Individual"), (3, "2024-03-05", "Individual")])
    snap = churn_snapshot(sales, pd.Timestamp("2024-01-31"), horizon=60)
    assert snap["churned"].to_dict() == {1: 0, 2: 1}          # customer 3 did not exist yet
    assert snap.loc[1, "recency_days"] == 22


def test_churn_model_learns_from_outcomes_and_falls_back_to_rule():
    rng = np.random.default_rng(0)
    rows = []
    for c in range(200):                       # frequent buyers return, one-off buyers do not
        frequent = c % 2 == 0
        for d in (rng.choice(150, 6, replace=False) if frequent else [int(rng.integers(150))]):
            rows.append((c, pd.Timestamp("2024-01-01") + pd.Timedelta(days=int(d)), "Individual"))
        if frequent:
            rows.append((c, pd.Timestamp("2024-07-15"), "Individual"))
    rows += [(999, "2024-03-01", "Store")]     # a type with too little history to learn
    snap = churn_snapshot(_orders(rows), pd.Timestamp("2024-06-30"), horizon=60)
    risk = ChurnModel().fit(snap).predict(snap)
    individuals = snap["customer_type"] == "Individual"
    assert risk[individuals & (snap["churned"] == 1)].mean() > risk[individuals & (snap["churned"] == 0)].mean() + 0.3
    assert risk[999] == churn_risk(snap)[999]                # rule used where nothing could be learned


def test_churn_risk_is_bounded():
    customers = pd.DataFrame({"customer_type": ["Individual"] * 3, "frequency": [1, 3, 2],
                              "avg_days_between_orders": [np.nan, 60, 30], "recency_days": [5, 60, 1000]})
    risk = churn_risk(customers)
    assert risk.between(0, 1).all()
    assert risk.iloc[2] == 1


def _ranked_rows(inverted: bool):
    """Customers whose recency-rule score predicts churn backwards when `inverted`."""
    rng = np.random.default_rng(1)
    rows = []
    for c in range(300):
        recent = c % 2 == 0
        day = int(rng.integers(140, 180)) if recent else int(rng.integers(0, 40))
        rows.append((c, pd.Timestamp("2024-01-01") + pd.Timedelta(days=day), "Individual"))
        returns = (not recent) if inverted else recent
        if returns:
            rows.append((c, pd.Timestamp("2024-07-15"), "Individual"))
    return churn_snapshot(_orders(rows), pd.Timestamp("2024-06-30"), horizon=60)


def test_rule_estimator_learns_the_rules_direction():
    snap = _ranked_rows(inverted=True)               # recent buyers churn more: the raw rule ranks backwards
    raw = churn_risk(snap)
    learned = ChurnModel("rule").fit(snap).predict(snap)
    from sklearn.metrics import roc_auc_score
    assert roc_auc_score(snap["churned"], raw) < 0.5
    assert roc_auc_score(snap["churned"], learned) > 0.9
    assert learned.between(0, 1).all()


def test_estimator_can_differ_by_customer_type():
    model = ChurnModel({"Individual": "rule", "Store": "gbm"})
    assert model._name("Individual") == "rule" and model._name("Store") == "gbm"
    assert ChurnModel("gbm")._name("Individual") == "gbm"


def test_churn_data_moves_day1_reseller_orders_and_cuts_incomplete_months():
    from models.segmentation import churn_data
    rows = []
    for m in pd.date_range("2023-01-01", "2023-12-01", freq="MS"):
        for i in range(30):
            rows.append(dict(salesorderid=len(rows), customerid=i, orderdate=m + pd.Timedelta(days=5),
                             onlineorderflag=1, productid=1, orderqty=1, revenue=1.0, category="A",
                             customer_type="Individual"))
        date = m + pd.offsets.MonthEnd(0)
        if m == pd.Timestamp("2023-05-01"):
            date = pd.Timestamp("2023-06-01")                 # May batch keyed on 1 June
        if m != pd.Timestamp("2023-12-01"):                  # December reseller batch missing (truncated data)
            rows.append(dict(salesorderid=len(rows), customerid=500, orderdate=date, onlineorderflag=0,
                             productid=1, orderqty=30, revenue=30.0, category="A", customer_type="Store"))
    sales, end = churn_data(pd.DataFrame(rows))
    assert end == pd.Timestamp("2023-11-30")
    assert pd.Timestamp("2023-05-31") in set(sales.loc[sales["customerid"] == 500, "orderdate"])
    assert sales["orderdate"].max() <= end


def test_model_registry_keeps_every_version(tmp_path, monkeypatch):
    import json
    from models import utils
    monkeypatch.setattr(utils, "ARTIFACT_DIR", tmp_path)
    monkeypatch.setattr(utils, "REGISTRY_DIR", tmp_path / "registry")
    utils.save_model({"weights": 1}, "demo", {"score": 0.5})
    utils.save_model({"weights": 2}, "demo", {"score": 0.4, "model_version": 99})   # metadata cannot hijack it
    index = json.loads((tmp_path / "registry" / "demo" / "versions.json").read_text())
    assert [v["model_version"] for v in index] == [1, 2]
    assert utils.load_model("demo") == {"weights": 2}               # current = newest
    assert utils.load_model("demo", version=1) == {"weights": 1}
    assert utils.model_metadata("demo")["model_version"] == 2


def test_registry_recovers_from_an_interrupted_save(tmp_path, monkeypatch):
    from models import utils
    monkeypatch.setattr(utils, "ARTIFACT_DIR", tmp_path)
    monkeypatch.setattr(utils, "REGISTRY_DIR", tmp_path / "registry")
    (tmp_path / "registry" / "m" / "v1").mkdir(parents=True)       # folder without an index entry
    utils.save_model({"a": 1}, "m")
    assert utils.model_metadata("m")["model_version"] == 2 and utils.load_model("m", version=2) == {"a": 1}
