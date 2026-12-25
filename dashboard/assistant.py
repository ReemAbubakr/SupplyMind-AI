"""
Questions about the current results, answered in plain sentences.

`Assistant` is the interface the page uses. The only implementation is `LocalAssistant`: it matches the question to a
fixed list of topics (`matching.py`), answers from the pipeline's files and names the file. It is read-only, offline and
not a language model. A question that fits no topic, or fits two equally well, gets a request to rephrase instead of an
answer. A model-backed provider could implement the same interface and be returned by `get_assistant()`; it would need
its own key handling, a check of its answers against the data, and the same limit to the role's topics.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass, replace
from typing import Callable, Protocol

import pandas as pd

from config.roles import ROLES
from dashboard import data
from dashboard.components import money, percent
from dashboard.matching import Matcher

AT_RISK = 0.8
MAX_QUESTION = 300
MIN_SCORE = 0.40                    # below this the question is not recognised
MARGIN = 0.05                       # topics closer together than this are treated as equally likely


@dataclass(frozen=True)
class Answer:
    text: str
    source: str | None = None       # file the answer was read from
    understood: bool = True
    topic: str | None = None        # the example question it was matched to, so a wrong match is visible


class Assistant(Protocol):
    def answer(self, question: str, role: str) -> Answer: ...

    def examples(self, role: str) -> list[str]: ...


@dataclass(frozen=True)
class Topic:
    key: str
    roles: tuple[str, ...]
    reply: Callable[["Question"], Answer]
    phrasings: tuple[str, ...]      # the first one is the example shown on the page
    narrows_to: tuple[str, ...] = ()    # which of product, customer and category the reply can be limited to

    @property
    def example(self) -> str:
        return self.phrasings[0]


@dataclass(frozen=True)
class Question:
    text: str
    product: pd.Series | None
    customer: int | None
    category: str | None = None


def _names(df: pd.DataFrame, n: int = 3) -> str:
    return "; ".join(df["name"].head(n))      # names contain commas


def _plural(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def _stock_file(q: Question) -> tuple[pd.DataFrame, str]:
    """Inventory results, limited to the category in the question, and words that say so."""
    df = data.inventory()
    if q.category is None:
        return df, ""
    return df[df["category"] == q.category], f" in {q.category}"


# --- answers ----------------------------------------------------------------------------------------

def orders(q: Question) -> Answer:
    df, where = _stock_file(q)
    source = "inventory_recommendations.csv"
    if q.product is not None:
        r = q.product
        if r["recommended_order"] > 0:
            return Answer(f"Order {r['recommended_order']:,.0f} units of {r['name']} ({r['priority'].lower()} priority, "
                          f"{money(r['order_value'])}). {r['reason']}", source)
        return Answer(f"No order is recommended for {r['name']}. {r['reason']}", source)
    todo = df[df["recommended_order"] > 0]
    if todo.empty:
        return Answer(f"No product{where} needs an order right now.", source)
    high = int((todo["priority"] == "High").sum())
    need = "needs" if len(todo) == 1 else "need"
    return Answer(f"{_plural(len(todo), 'product', 'products')}{where} {need} an order, {high} with high priority, for "
                  f"{money(todo['order_value'].sum())} in total. Start with {_names(todo)}.", source)


def stock(q: Question) -> Answer:
    source = "inventory_recommendations.csv"
    if q.product is not None:
        r = q.product
        return Answer(f"{r['name']}: {r['current_stock']:,.0f} units in stock, reorder point {r['reorder_point']:,.0f}, "
                      f"safety stock {r['safety_stock']:,.0f}. Status: {r['status']}.", source)
    df, where = _stock_file(q)
    out = df[(df["recommended_order"] > 0) & (df["current_stock"] <= 0)]
    return Answer(f"{_plural(len(out), 'product', 'products')}{where} {'is' if len(out) == 1 else 'are'} out of stock and still in demand"
                  + (f", for example {_names(out)}." if len(out) else "."), source)


def lead_time(q: Question) -> Answer:
    source = "inventory_recommendations.csv"
    if q.product is not None:
        r = q.product
        return Answer(f"{r['name']} takes about {r['lead_time_days']:,.0f} days to arrive (based on: {r['lead_time_source']}).", source)
    df, where = _stock_file(q)
    todo = df[df["recommended_order"] > 0].sort_values("lead_time_days", ascending=False)
    slow = todo[todo["lead_time_days"] >= 30]
    if todo.empty:
        return Answer(f"No product{where} needs an order right now.", source)
    return Answer(f"The products to order{where} take {todo['lead_time_days'].median():,.0f} days in the middle case. "
                  f"{_plural(len(slow), 'takes', 'take')} 30 days or more"
                  + (f"; the slowest are {_names(slow)}." if len(slow) else "."), source)


def stock_value(q: Question) -> Answer:
    df, where = _stock_file(q)
    total, held = df["stock_value"].sum(), df["excess_value"].sum()
    share = f", of which {money(held)} ({percent(held / total)}) is more than needed" if total else ""
    return Answer(f"The stock{where} is worth {money(total)} at standard cost{share}. Quantities are a fixed snapshot in "
                  "AdventureWorks.", "inventory_recommendations.csv")


def excess(q: Question) -> Answer:
    source = "inventory_recommendations.csv"
    if q.product is not None:
        r = q.product
        return Answer(f"{r['name']} has {r['excess_units']:,.0f} units more than needed, worth {money(r['excess_value'])}."
                      if r["excess_value"] > 0 else f"{r['name']} has no excess stock.", source)
    df, where = _stock_file(q)
    held = df[df["excess_value"] > 0].sort_values("excess_value", ascending=False)
    return Answer(f"{money(held['excess_value'].sum())} is tied up in {_plural(len(held), 'product', 'products')}{where} with more "
                  f"stock than needed" + (f". The largest are {_names(held)}." if len(held) else "."),
                  source)


def forecast(q: Question) -> Answer:
    fc, source = data.forecast(), "demand_forecast.csv"
    when = f"{fc['forecast_month'].max():%B %Y}"
    if q.product is not None:
        row = fc[fc["productid"] == q.product["productid"]]
        if row.empty:
            return Answer(f"There is no forecast for {q.product['name']}: it is not currently selling.", source)
        r = row.iloc[0]
        return Answer(f"{r['forecast_quantity']:,.0f} units of {q.product['name']} are expected in {when}, likely between "
                      f"{r['lower_bound']:,.0f} and {r['upper_bound']:,.0f}. The month before it was {r['last_month_demand']:,.0f}.", source)
    where = ""
    if q.category is not None:
        fc, where = fc[fc["category"] == q.category], f" in {q.category}"
        if fc.empty:
            return Answer(f"There is no forecast for products{where}.", source)
    total, last = fc["forecast_quantity"].sum(), fc["last_month_demand"].sum()
    change = f", {percent(total / last - 1, signed=True)} against the month before" if last else ""
    return Answer(f"{total:,.0f} units{where} are expected in {when}{change}. The forecast covers one month ahead only.", source)


def accuracy(q: Question) -> Answer:
    m = data.metrics("forecasting")
    return Answer(f"On held-out months the forecast was off by {percent(m['test']['WAPE'], 1)} of demand, against "
                  f"{percent(m['naive_test']['WAPE'], 1)} when simply repeating last month. Its ranges contained "
                  f"{percent(m['interval_coverage_test'])} of actual demand (target 80%).", "forecasting/metrics.json")


def at_risk(q: Question) -> Answer:
    people, source = data.output("segmentation", "customer_segments.csv"), "customer_segments.csv"
    if q.customer is not None:
        row = people[people["customerid"] == q.customer]
        if row.empty:
            return Answer(f"Customer {q.customer} has no orders in the data.", source)
        r = row.iloc[0]
        level = "at risk of leaving" if r["churn_risk"] >= AT_RISK else "not flagged as at risk"
        return Answer(f"Customer {q.customer} is {level} (risk score {r['churn_risk']:.2f}). Segment: {r['segment']}, "
                      f"{r['frequency']:,.0f} orders, {money(r['lifetime_value'])} past revenue, last order "
                      f"{r['recency_days']:,.0f} days before the data ends.", source)
    risky = people[people["churn_risk"] >= AT_RISK].sort_values("lifetime_value", ascending=False)
    top = ", ".join(str(c) for c in risky["customerid"].head(3))
    return Answer(f"{_plural(len(risky), 'customer is', 'customers are')} at risk of leaving, with "
                  f"{money(risky['lifetime_value'].sum())} past revenue" + (f". Largest first: customers {top}." if top else "."), source)


def segments(q: Question) -> Answer:
    p = data.output("segmentation", "segment_profiles.csv").sort_values("revenue_share", ascending=False)
    parts = "; ".join(f"{r.segment}: {r.customers:,} customers, {r.revenue_share:.0%} of revenue" for r in p.itertuples())
    return Answer(f"{p['customers'].sum():,} customers with orders fall into {_plural(len(p), 'segment', 'segments')}. {parts}.", "segment_profiles.csv")


def offers(q: Question) -> Answer:
    if q.customer is not None:
        recs = data.output("recommendation", "customer_recommendations.csv")
        recs, source = recs[recs["customerid"] == q.customer], "customer_recommendations.csv"
        subject = f"customer {q.customer}"
    elif q.product is not None:
        recs = data.output("recommendation", "product_recommendations.csv")
        recs, source = recs[recs["productid"] == q.product["productid"]], "product_recommendations.csv"
        subject = f"buyers of {q.product['name']}"
    else:
        return Answer("Name a product or a customer number, for example: what should I offer customer 29562?", understood=False)
    if recs.empty:
        return Answer(f"There are no suggestions for {subject}: too few orders to base them on.", source)
    return Answer(f"Offer {subject}: {'; '.join(recs.sort_values('rank')['recommended_name'])}.", source)


def health(q: Question) -> Answer:
    checks = data.health()["checks"]
    warnings = [c for c in checks if c["status"] == "warning"]
    text = f"{sum(c['status'] == 'ok' for c in checks)} of {len(checks)} model checks passed."
    if warnings:
        text += " Needs a look: " + "; ".join(f"{c['check'].replace('_', ' ')} ({c['detail']})" for c in warnings) + "."
    return Answer(text, "monitoring/health.json")


def validation(q: Question) -> Answer:
    v = data.validation()
    failed = "; ".join(f"{f['table']}: {f['check']} ({f['detail']})" for f in v["failed"])
    return Answer(f"{v['passed']} of {v['checks']} data checks passed, with errors: {v['errors']}, warnings: "
                  f"{v['warnings']}." + (f" Not passed: {failed}." if failed else ""), "monitoring/validation.json")


def quality(q: Question) -> Answer:
    """Measured results of the models other than the forecast, as the pipeline wrote them into the metrics summary."""
    df = data.metrics_summary()
    mentioned = {"Churn": r"churn|auc|leav|risk", "Recommendations": r"recommend|hit|suggest|offer", "Segments": r"segment|cluster",
                 "Inventory": r"service level|inventory|safety", "Forecast": r"forecast|wape|demand"}
    areas = [area for area, pattern in mentioned.items() if re.search(pattern, q.text)]
    chosen = df[df["area"].isin(areas)] if areas else df
    if chosen.empty:
        return Answer("The metrics summary has no result for that.", understood=False)
    return Answer("; ".join(f"{r.measure}: {r.result}" + (f" ({r.compared_with})" if r.compared_with else "")
                            for r in chosen.itertuples()) + ".", "reports/metrics_summary.md")


def decided(q: Question) -> Answer:
    result = data.reorder_impact()
    if result is None:
        return Answer("Decisions are stored in PostgreSQL, which is not reachable right now, so I can't say what was decided.",
                      understood=False)
    n, v = result.count, result.value
    text = (f"On the current results: {n['approved']} approved ({money(result.approved_spend)}), {n['deferred']} deferred "
            f"({money(v['deferred'])}), {n['rejected']} rejected ({money(v['rejected'])}) and {n['open']} without a decision "
            f"({money(v['open'])}).")
    if n["confirm"]:
        text += f" {n['confirm']} more ({money(v['confirm'])}) were decided on earlier results and need to be confirmed."
    return Answer(text + " A decision is a record only: nothing has been ordered.", "ai.decision (PostgreSQL), inventory_recommendations.csv")


def versions(q: Question) -> Answer:
    v = data.model_versions()
    listed = "; ".join(f"{r.model} {r.version}" for r in v.itertuples())
    return Answer(f"Models in use: {listed}. The last pipeline run finished on {data.results_finished_at() or 'an unknown date'}.",
                  "artifacts/")


EVERYONE_BUT_MLOPS = ("planner", "finance", "growth")
TOPICS = [
    Topic("orders", ("planner", "finance"), orders, (
        "What should I order first?", "should we order more of product", "what will the orders cost",
        "order bill", "order list", "which products need an order", "what do I need to order",
        "recommended orders", "how much will we spend on orders", "total value of orders",
        "order budget needed", "urgent orders", "how many orders", "should I order product"), ("product", "category")),
    Topic("stock", EVERYONE_BUT_MLOPS, stock, (
        "Which products are out of stock?", "what have we run out of", "zero stock", "available",
        "short of stock", "sold out products", "available stock", "units of product left",
        "is product in stock", "how many units in stock", "safety stock", "reorder point level", "stockout",
        "out of stock", "is product still on hand", "stockouts", "stock level"), ("product", "category")),
    Topic("stock_value", ("finance", "planner"), stock_value, (
        "How much is our stock worth?", "value tied up in total stock", "stock valuation", "total stock value",
        "value of the stock we hold", "stock in dollars", "money in the warehouse", "book value of stock"), ("category",)),
    Topic("excess", ("finance", "planner"), excess, (
        "How much money is tied up in excess stock?", "how much stock is not needed",
        "stop ordering, we have plenty", "where do we have excess", "excess stock value", "slow moving stock",
        "stock that moves slowly", "dead stock", "too much stock", "too much product", "too many units",
        "stock on the shelf not selling", "cash locked in stock", "more stock than needed"), ("product", "category")),
    Topic("lead_time", ("planner", "finance"), lead_time, (
        "Which orders have a long lead time?", "which vendor orders will be late", "how long does product take",
        "arrival times", "how long to come in", "lead time", "how long until orders arrive",
        "how many days to arrive", "slowest vendors", "vendor arrival time", "what takes the longest to arrive",
        "late vendors"), ("product", "category")),
    Topic("forecast", ("planner", "growth", "mlops"), forecast, (
        "What is the forecast for next month?", "forecast sales of product", "what will sales look like",
        "sales forecast", "expected demand", "how much will we sell next month", "forecast units",
        "units sold next month", "sales forecast for the coming month", "demand for product"), ("product", "category")),
    Topic("accuracy", ("mlops", "planner"), accuracy, (
        "How accurate is the forecast?", "how accurate is the forecast for next month",
        "is the forecast model better than repeating last month", "how wrong are the forecasts",
        "forecast range coverage", "forecast error", "can I trust the forecast", "how good is the forecast",
        "how sure are we about the forecast", "how far off is the forecast model",
        "forecast compared with naive baseline", "does the forecast beat the baseline", "interval coverage",
        "does the interval hold", "forecast accuracy against naive", "accuracy")),
    Topic("churn", ("growth",), at_risk, (
        "Which customers are at risk?", "is customer at risk", "who will churn", "customers likely to churn",
        "which customers might we lose", "churn risk", "customers to call before they leave",
        "risk score of customer", "which customers are leaving", "how risky is the customer",
        "tell me about customer named"), ("customer",)),
    Topic("segments", ("growth",), segments, (
        "What are the customer segments?", "how are customers grouped", "how many customers are there",
        "number of customers", "which segment brings the most revenue", "types of customers", "largest segment",
        "best customers", "customers by type", "count customers", "describe the customer segments")),
    Topic("offers", ("growth",), offers, (
        "What should I offer customer 29562?", "recommendations for customer",
        "what else do buyers of product buy", "customers also bought", "what is bought together with product",
        "cross-sell", "bought together with product", "bundle with product", "suggest a product for customer",
        "what goes well with product", "what else could the customer buy", "next best offer",
        "what would the customer like to buy"), ("product", "customer")),
    Topic("decisions", ("planner", "finance"), decided, (
        "What has been decided so far?", "orders waiting for a decision", "decisions", "approved orders",
        "what did we approve", "what did the team decide", "approved spend", "deferred orders",
        "how much spend did we defer", "rejected orders", "what was rejected", "undecided orders",
        "which orders are waiting")),
    Topic("validation", ("mlops",), validation, (
        "Did the data validation pass?", "is the data valid", "problem with the input data",
        "how many data checks passed", "data quality issues", "which data checks failed", "validation warning",
        "warnings", "validation errors", "data checks", "show the validation warnings",
        "is something wrong with the data")),
    Topic("health", ("mlops",), health, (
        "Are there any model warnings?", "are the models healthy", "are all models ok",
        "did all model checks pass", "is a model degrading", "model health", "warnings", "model monitoring",
        "which model checks failed", "do any models need attention")),
    Topic("quality", ("mlops",), quality, (
        "How good are the churn and recommendation models?", "how good is the churn model", "churn AUC",
        "how accurate is the churn forecast", "how often is the recommendation right", "AUC",
        "recommendation hit rate", "recommendation accuracy", "churn model accuracy", "segment stability",
        "service level backtest", "model metrics", "recommendation performance",
        "how well does the recommendation model work", "churn AUC compared with the recency rule")),
    Topic("versions", ("mlops",), versions, (
        "Which model versions are in use?", "when were the models trained", "when did the pipeline last run",
        "last pipeline run", "what model is deployed", "how old are the results", "how fresh are the results",
        "last training date", "current model version")),
]
BY_KEY = {t.key: t for t in TOPICS}

# "Place an order": this page only reads, and must not answer as if it had acted
COMMAND = re.compile(r"^(?:(?:please|can you|could you|would you|i want you to|i want to|i need to|go ahead and)\s+)*"
                     r"(?:place|send|submit|email|e-mail|contact|message|approve|reject|defer|undo|cancel|delete|remove|drop|"
                     r"update|change|edit|insert|set|run|start|retrain|train|execute)\b")
# The files hold the latest run only
PERIOD = re.compile(r"\b(?:19|20)\d\d\b|\b(?:last|past|previous|this|next) (?:week|quarter|year)\b|\blast month\b|\byesterday\b|"
                    r"\btomorrow\b|\b(?:january|february|april|june|july|august|september|october|november|december)\b")
ITEM = r"\b(?:product|item|sku|article)s?\s*(?:id|number|no\.?|#)?\s*#?(\d+)"
CUSTOMER = r"\b(?:customer|client|account|store|buyer)s?\s*(?:id|number|no\.?|#)?\s*#?(\d+)"


class LocalAssistant:
    """Topics over the pipeline's files. The same question on the same results gives the same answer."""

    def __init__(self):
        self.matcher = Matcher({t.key: t.phrasings for t in TOPICS})

    def examples(self, role: str) -> list[str]:
        return [t.example for t in TOPICS if role in t.roles]

    def match(self, question: str, customer: bool = False) -> list[Topic]:
        """
        The topics that fit best: none when nothing fits, more than one when they fit equally well.
        `customer`: a customer is named, so only topics that can answer for one customer are considered.
        """
        scores = {k: v for k, v in self.matcher.scores(question).items() if not customer or "customer" in BY_KEY[k].narrows_to}
        best = max(scores.values())
        if best < MIN_SCORE:
            return []
        return [BY_KEY[key] for key, score in sorted(scores.items(), key=lambda s: -s[1]) if score >= best - MARGIN]

    def _nearest(self, question: str, role: str) -> Topic | None:
        """A topic of this role that is close, but not close enough to answer from."""
        scores = {k: v for k, v in self.matcher.scores(question).items() if role in BY_KEY[k].roles}
        best = max(scores, key=scores.get)
        return BY_KEY[best] if scores[best] >= MIN_SCORE / 2 else None

    def answer(self, question: str, role: str) -> Answer:
        text = " ".join(question.lower().split())[:MAX_QUESTION]
        if COMMAND.match(text):
            return Answer("I can only read the results: I can't place orders, contact anyone, record decisions or start a run. "
                          "Decisions are recorded on the Decisions page.", understood=False)
        product, customer, category, rest = self._entities(text)
        found = self.match(rest, customer is not None)
        if not found and product is not None:
            return Answer(f"I'm not sure what you want to know about {product['name']}. Ask about its stock, orders, lead time or "
                          "forecast, or open Product lookup.", understood=False)
        if not found:
            near = self._nearest(rest, role)
            return Answer("I can't answer that from the current results. Please rephrase it, "
                          + (f'for example: "{near.example}"' if near else "or choose one of the examples."), understood=False)
        allowed = [t for t in found if role in t.roles]
        if not allowed:
            names = " or ".join(ROLES[r] for r in found[0].roles)
            return Answer(f"That is not part of the {ROLES[role]} view. Switch to {names} to ask it.", understood=False)
        if len(found) > 1:
            options = " or ".join(f'"{t.example}"' for t in allowed[:3])
            return Answer(f"I'm not sure what you mean. Please rephrase it, for example: {options}", understood=False)
        number = re.search(ITEM, text)
        if number and product is None:
            return Answer(f"There is no product {number.group(1)} in the inventory results.", understood=False)
        topic = found[0]
        answer = topic.reply(Question(text, product, customer, category))
        if not answer.understood:
            return answer
        notes = [f" This covers everything, not only {name}." for kind, name in
                 (("product", None if product is None else product["name"]), ("customer", customer and f"customer {customer}"),
                  ("category", None if product is not None else category)) if name and kind not in topic.narrows_to]
        if PERIOD.search(text):
            notes.append(" It is based on the latest pipeline run: other periods are not available here.")
        return replace(answer, text=answer.text + "".join(notes), topic=topic.example)

    @staticmethod
    def _entities(text: str) -> tuple[pd.Series | None, int | None, str | None, str]:
        """Product, customer and category named in the question, and the question with the names replaced by their kind."""
        df, product, category = data.inventory(), None, None
        number, person = re.search(ITEM, text), re.search(CUSTOMER, text)
        rest = re.sub(CUSTOMER, " customer named ", re.sub(ITEM, " product ", text.replace("how many", "count")))
        if number:
            rows = df[df["productid"] == int(number.group(1))]
            product = rows.iloc[0] if len(rows) else None
        else:           # by full name; the longest one mentioned
            for name in sorted(df["name"].astype(str), key=len, reverse=True):
                pattern = rf"(?<!\w){re.escape(name.lower())}(?!\w)"
                if re.search(pattern, text):
                    product, rest = df[df["name"] == name].iloc[0], re.sub(pattern, " product ", rest)
                    break
        for name in df["category"].dropna().unique():
            pattern = rf"\b{re.escape(name.lower().rstrip('s'))}(?:s|es)?\b"
            if re.search(pattern, rest):
                category, rest = name, re.sub(pattern, " ", rest)
                break
        return product, int(person.group(1)) if person else None, category, rest


@functools.lru_cache(maxsize=1)
def get_assistant() -> Assistant:
    return LocalAssistant()
