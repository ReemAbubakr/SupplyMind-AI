"""
Questions about the current results, answered in plain sentences.

`Assistant` is the interface the page uses. The only implementation is `LocalAssistant`: fixed rules over the
pipeline's files, read-only and offline. It is not a language model. It recognises a list of topics, answers from
the data and names the file, and says so when it does not understand. A model-backed provider could implement the
same interface and be returned by `get_assistant()`; it would need its own key handling, a check of its answers
against the data, and the same limit to the role's topics.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Protocol

import pandas as pd

from config.roles import ROLES
from dashboard import data
from dashboard.components import money, percent

AT_RISK = 0.8
MAX_QUESTION = 300


@dataclass(frozen=True)
class Answer:
    text: str
    source: str | None = None       # file the answer was read from
    understood: bool = True


class Assistant(Protocol):
    def answer(self, question: str, role: str) -> Answer: ...

    def examples(self, role: str) -> list[str]: ...


@dataclass(frozen=True)
class Topic:
    pattern: str                    # what the question must mention
    roles: tuple[str, ...]
    example: str
    reply: Callable[["Question"], Answer]


@dataclass(frozen=True)
class Question:
    text: str
    product: pd.Series | None
    customer: int | None


def _names(df: pd.DataFrame, n: int = 3) -> str:
    return "; ".join(df["name"].head(n))      # names contain commas


def _plural(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


# --- answers ----------------------------------------------------------------------------------------

def orders(q: Question) -> Answer:
    df = data.inventory()
    source = "inventory_recommendations.csv"
    if q.product is not None:
        r = q.product
        if r["recommended_order"] > 0:
            return Answer(f"Order {r['recommended_order']:,.0f} units of {r['name']} ({r['priority'].lower()} priority, "
                          f"{money(r['order_value'])}). {r['reason']}", source)
        return Answer(f"No order is recommended for {r['name']}. {r['reason']}", source)
    todo = df[df["recommended_order"] > 0]
    if todo.empty:
        return Answer("No product needs an order right now.", source)
    high = int((todo["priority"] == "High").sum())
    return Answer(f"{_plural(len(todo), 'product needs', 'products need')} an order, {high} with high priority, for "
                  f"{money(todo['order_value'].sum())} in total. Start with {_names(todo)}.", source)


def stock(q: Question) -> Answer:
    source = "inventory_recommendations.csv"
    if q.product is not None:
        r = q.product
        return Answer(f"{r['name']}: {r['current_stock']:,.0f} units in stock, reorder point {r['reorder_point']:,.0f}, "
                      f"safety stock {r['safety_stock']:,.0f}. Status: {r['status']}.", source)
    df = data.inventory()
    out = df[(df["recommended_order"] > 0) & (df["current_stock"] <= 0)]
    return Answer(f"{_plural(len(out), 'product is', 'products are')} out of stock and still in demand"
                  + (f", for example {_names(out)}." if len(out) else "."), source)


def lead_time(q: Question) -> Answer:
    source = "inventory_recommendations.csv"
    if q.product is not None:
        r = q.product
        return Answer(f"{r['name']} takes about {r['lead_time_days']:,.0f} days to arrive (based on: {r['lead_time_source']}).", source)
    df = data.inventory()
    todo = df[df["recommended_order"] > 0].sort_values("lead_time_days", ascending=False)
    slow = todo[todo["lead_time_days"] >= 30]
    if todo.empty:
        return Answer("No product needs an order right now.", source)
    return Answer(f"The products to order take {todo['lead_time_days'].median():,.0f} days in the middle case. "
                  f"{_plural(len(slow), 'takes', 'take')} 30 days or more"
                  + (f"; the slowest are {_names(slow)}." if len(slow) else "."), source)


def excess(q: Question) -> Answer:
    df = data.inventory()
    held = df[df["excess_value"] > 0].sort_values("excess_value", ascending=False)
    return Answer(f"{money(held['excess_value'].sum())} is tied up in {_plural(len(held), 'product', 'products')} with more "
                  f"stock than needed" + (f". The largest are {_names(held)}." if len(held) else "."),
                  "inventory_recommendations.csv")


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
    total, last = fc["forecast_quantity"].sum(), fc["last_month_demand"].sum()
    change = f", {percent(total / last - 1, signed=True)} against the month before" if last else ""
    return Answer(f"{total:,.0f} units are expected in {when}{change}. The forecast covers one month ahead only.", source)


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
    return Answer(f"There are {len(p)} segments. {parts}.", "segment_profiles.csv")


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


def versions(q: Question) -> Answer:
    v = data.model_versions()
    listed = "; ".join(f"{r.model} {r.version}" for r in v.itertuples())
    return Answer(f"Models in use: {listed}. The last pipeline run finished on {data.results_finished_at() or 'an unknown date'}.",
                  "artifacts/")


EVERYONE_BUT_MLOPS = ("planner", "finance", "growth")
# Checked from top to bottom: specific topics come before general ones
TOPICS = [
    Topic(r"valid|data quality|data check", ("mlops",), "Did the data validation pass?", validation),
    Topic(r"version|last run|pipeline|trained|retrain", ("mlops",), "Which model versions are in use?", versions),
    Topic(r"accura|error|wape|coverage|how good|reliab|trust", ("mlops", "planner"), "How accurate is the forecast?", accuracy),
    Topic(r"health|monitor|model check|warning", ("mlops",), "Are there any model warnings?", health),
    Topic(r"churn|at risk|leav|retention|\brisk\b.*customer|customer.*\brisk\b", ("growth",), "Which customers are at risk?", at_risk),
    Topic(r"segment", ("growth",), "What are the customer segments?", segments),
    Topic(r"offer|recommend.*(customer|with|buyer)|also b(uy|ought)|cross.?sell|bundle", ("growth",),
          "What should I offer customer 29562?", offers),
    Topic(r"excess|overstock|slow.?mov|dead stock|tied up|too much", ("finance", "planner"), "How much money is tied up in excess stock?", excess),
    Topic(r"lead.?time|how long|arriv|deliver", ("planner", "finance"), "Which orders have a long lead time?", lead_time),
    Topic(r"forecast|expect|next month|demand|sell next", ("planner", "growth", "mlops"), "What is the forecast for next month?", forecast),
    Topic(r"order|purchas|\bbuy\b|spend|replenish|budget", ("planner", "finance"), "What should I order first?", orders),
    Topic(r"stock|inventory|safety|available", EVERYONE_BUT_MLOPS, "Which products are out of stock?", stock),
    Topic(r"customer", ("growth",), "Is customer 29562 at risk?", at_risk),
]


class LocalAssistant:
    """Topic rules over the pipeline's files. The same question on the same results gives the same answer."""

    def examples(self, role: str) -> list[str]:
        return list(dict.fromkeys(t.example for t in TOPICS if role in t.roles))

    def answer(self, question: str, role: str) -> Answer:
        text = question.strip()[:MAX_QUESTION].lower()
        topic = next((t for t in TOPICS if re.search(t.pattern, text)), None)
        if topic is None:
            return Answer("I can't answer that. I only recognise a fixed list of questions about the current results; "
                          "the examples show what works.", understood=False)
        if role not in topic.roles:
            names = " or ".join(ROLES[r] for r in topic.roles)
            return Answer(f"That is not part of the {ROLES[role]} view. Switch to {names} to ask it.", understood=False)
        product, customer = self._product(text), self._customer(text)
        number = re.search(r"\bproduct (?:id |number |#)?(\d+)", text)
        if number and product is None:
            return Answer(f"There is no product {number.group(1)} in the inventory results.", understood=False)
        return topic.reply(Question(text, product, customer))

    @staticmethod
    def _customer(text: str) -> int | None:
        found = re.search(r"\bcustomer (?:id |number |#)?(\d+)", text)
        return int(found.group(1)) if found else None

    @staticmethod
    def _product(text: str) -> pd.Series | None:
        """By 'product 717', or by the full product name (the longest one mentioned)."""
        df = data.inventory()
        found = re.search(r"\bproduct (?:id |number |#)?(\d+)", text)
        if found:
            rows = df[df["productid"] == int(found.group(1))]
        else:
            named = df[[bool(re.search(rf"(?<!\w){re.escape(str(n).lower())}(?!\w)", text)) for n in df["name"]]]
            rows = named.loc[named["name"].str.len().sort_values(ascending=False).index]
        return rows.iloc[0] if len(rows) else None


def get_assistant() -> Assistant:
    return LocalAssistant()
