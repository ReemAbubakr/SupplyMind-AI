"""The dashboard pages. Each answers one question, with the decision first and the evidence below it."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.config import HOLDING_COST_RATE
from dashboard import data, profiles
from dashboard.components import (
    chart, guarded, kpis, markdown_text, money, next_actions, number, page_header, percent, section, table,
)
from dashboard.theme import (
    FORECAST, INK_2, INVENTORY_STATUS_COLOR, NEUTRAL, PRIMARY, finish_bars, horizontal_bars,
)

Number = st.column_config.NumberColumn
SNAPSHOT_NOTE = ("Stock levels are a fixed snapshot in the AdventureWorks sample data: past sales do not reduce them. "
                 "Read stock quantities and values as illustrative.")


def month(ts) -> str:
    return f"{pd.Timestamp(ts):%B %Y}"


def forecast_change(fc: pd.DataFrame) -> str:
    last, following = fc["last_month_demand"].sum(), fc["forecast_quantity"].sum()
    return percent(following / last - 1, signed=True) if last else "no comparison"


def category_filter(df: pd.DataFrame, key: str, container=st) -> pd.DataFrame:
    """The same category filter on every page that has one; empty means all."""
    chosen = container.multiselect("Category", sorted(df["category"].dropna().unique()), key=key,
                                   placeholder="All categories")
    return df[df["category"].isin(chosen)] if chosen else df


def demand_figure(history: pd.DataFrame, fc: pd.DataFrame, interval: bool) -> go.Figure:
    """Monthly units with the forecast as the next point. `history` has month and units."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=history["month"], y=history["units"], name="Actual", mode="lines+markers",
                             line=dict(color=PRIMARY, width=2), marker=dict(size=6),
                             hovertemplate="%{x|%B %Y}<br>%{y:,.0f} units sold<extra></extra>"))
    when, value = fc["forecast_month"].iloc[0], fc["forecast_quantity"].sum()
    if len(history):
        fig.add_trace(go.Scatter(x=[history["month"].iloc[-1], when], y=[history["units"].iloc[-1], value],
                                 mode="lines", line=dict(color=FORECAST, width=2, dash="dot"), hoverinfo="skip",
                                 showlegend=False))
    error, detail = None, ""
    if interval:      # only for one product: product intervals must not be added up
        row = fc.iloc[0]
        error = dict(type="data", symmetric=False, array=[row["upper_bound"] - value],
                     arrayminus=[value - row["lower_bound"]], color=FORECAST, thickness=2, width=6)
        detail = f"<br>range {row['lower_bound']:,.0f} to {row['upper_bound']:,.0f}"
    fig.add_trace(go.Scatter(x=[when], y=[value], name="Forecast", mode="markers",
                             marker=dict(color=FORECAST, size=11, line=dict(color="#ffffff", width=2)), error_y=error,
                             hovertemplate=f"%{{x|%B %Y}}<br>%{{y:,.0f}} units forecast{detail}<extra></extra>"))
    fig.update_layout(height=320)
    fig.update_yaxes(title_text="Units", tickformat=",", rangemode="tozero")
    return fig


# =============================================================================================
# Overview
# =============================================================================================

@guarded
def overview():
    """The home page of the selected profile."""
    {"buyer": buyer_home, "warehouse": warehouse_home, "finance": finance_home,
     "sales": sales_home}.get(profiles.current(), operations_home)()


def operations_home():
    page_header("Operations overview", "What needs attention now, and where demand is heading")
    inv, alerts, fc = data.inventory(), data.alerts(), data.forecast()
    s = data.inventory_summary(inv, alerts)
    fc_metrics = data.metrics("forecasting")
    last_month, next_month = fc["as_of_month"].max(), fc["forecast_month"].max()

    kpis([
        {"label": "Critical stock alerts", "value": number(s["critical"]),
         "note": f"{s['out_of_stock']} products are out of stock" if s["out_of_stock"] else "None are out of stock",
         "state": "critical" if s["critical"] else "good"},
        {"label": "Products to order", "value": f"{s['to_order']} of {s['active']}",
         "note": f"{money(s['order_value'])} at standard cost"},
        {"label": "Excess stock", "value": money(s["excess_value"]),
         "note": f"{percent(s['excess_share'])} of stock value"},
        {"label": f"Forecast for {month(next_month)}", "value": f"{fc['forecast_quantity'].sum():,.0f} units",
         "note": f"{forecast_change(fc)} vs {month(last_month)}"},
        {"label": "Forecast error (WAPE)", "value": percent(fc_metrics["test"]["WAPE"], 1),
         "note": f"{percent(fc_metrics['wape_improvement_vs_naive'])} lower than repeating last month", "state": "good"}
        if fc_metrics["wape_improvement_vs_naive"] > 0 else
        {"label": "Forecast error (WAPE)", "value": percent(fc_metrics["test"]["WAPE"], 1),
         "note": "No better than repeating last month", "state": "warning"},
    ])
    st.caption(SNAPSHOT_NOTE)
    health_banner()

    section("Order first", "Critical alerts with the highest order value. The full list is on the Inventory page.")
    urgent = alerts[alerts["severity"] == "Critical"][["productid"]].merge(inv, on="productid").head(8)
    if urgent.empty:
        st.success("No critical stock alerts.", icon=":material/check_circle:")
    else:
        table(urgent, {
            "name": "Product", "status": "Status", "current_stock": Number("In stock", format="%.0f"),
            "forecast_demand": Number("Forecast per month", format="%.0f"),
            "reorder_point": Number("Reorder point", format="%.0f"),
            "recommended_order": Number("Order quantity", format="%d"),
            "order_value": Number("Order value", format="$%,.0f"),
        }, key="overview_urgent")

    left, right = st.columns([3, 2])
    with left:
        history = data.demand_history().groupby("month", as_index=False)["quantity_sold"].sum().rename(
            columns={"quantity_sold": "units"})
        chart(demand_figure(history, fc, interval=False), "Total demand and next-month forecast",
              f"Complete months only, up to {month(last_month)}")
    with right:
        chart(status_figure(inv, 320), "Stock position", f"{s['active']} products currently sold, by status")

    left, right = st.columns([3, 2])
    with left:
        revenue = data.monthly_revenue(last_month)
        fig = go.Figure()
        for complete, name, color in ((True, "Complete month", PRIMARY), (False, "Partial month", NEUTRAL)):
            part = revenue[revenue["complete"] == complete]
            fig.add_trace(go.Bar(x=part["month"], y=part["sales"], name=name, marker_color=color,
                                 customdata=part["orders"],
                                 hovertemplate="%{x|%B %Y}<br>$%{y:,.0f}<br>%{customdata:,} orders<extra></extra>"))
        fig.update_layout(height=320, bargap=0.25)
        fig.update_yaxes(title_text="Revenue", tickprefix="$", tickformat="~s")
        chart(fig, "Revenue by month",
              "By order date. Reseller orders arrive in month-end batches, so single months swing.")
    with right:
        terr = data.territories()
        growth = [f"{r.name_}: ${r.revenue:,.0f}<br>{r.customers:,} customers, {r.orders:,} orders"
                  for r in terr.rename(columns={"name": "name_"}).itertuples()]
        fig = go.Figure(horizontal_bars(terr["name"], terr["revenue"], terr["revenue"].map(money), hover=growth))
        chart(finish_bars(fig, len(terr), height=320), "Revenue by territory", "All periods in the data")


def status_figure(inv: pd.DataFrame, height: int) -> go.Figure:
    counts = inv["status"].value_counts()
    order = [s for s in data.ACTIVE_STATUSES if s in counts.index]
    values = [int(counts[s]) for s in order]
    hover = [f"{s}: {v} products<br>{money(inv.loc[inv['status'] == s, 'stock_value'].sum())} in stock"
             for s, v in zip(order, values)]
    fig = go.Figure(horizontal_bars(order, values, values, [INVENTORY_STATUS_COLOR[s] for s in order], hover))
    return finish_bars(fig, len(order), height=height)


def value_bars(values: pd.Series, fmt=money, height: int = 260) -> go.Figure:
    """One bar per index entry, largest first."""
    values = values[values > 0].sort_values(ascending=False).head(8)
    return finish_bars(go.Figure(horizontal_bars(values.index, values, values.map(fmt))), len(values), height=height)


def actions(*items) -> None:
    """(count, singular, plural, page): zero counts are left out."""
    next_actions([(f"{n:,}", one if n == 1 else many, page) for n, one, many, page in items if n])


def buyer_home():
    page_header("Purchasing", "What to order next, and how long it takes to arrive")
    df = data.product_details()
    todo = df[df["recommended_order"] > 0]
    out = todo[todo["current_stock"] <= 0]
    slow = todo[todo["lead_time_days"] >= 30]
    kpis([
        {"label": "Products to order", "value": number(len(todo)), "note": f"{len(out)} are out of stock",
         "state": "critical" if len(out) else "good"},
        {"label": "Order value", "value": money(todo["order_value"].sum()), "note": "At standard cost"},
        {"label": "Typical lead time", "value": f"{number(todo['lead_time_days'].median())} days" if len(todo) else "–",
         "note": "Median of the products to order"},
        {"label": "Lead time of 30 days or more", "value": number(len(slow)), "note": "Order these early"},
    ])
    st.caption(SNAPSHOT_NOTE)
    actions((len(out), "product is out of stock and still selling: order it first.",
             "products are out of stock and still selling: order these first.", "inventory"),
            (len(slow), "order needs 30 days or more to arrive.", "orders need 30 days or more to arrive.", "inventory"))
    section("Order list", "High priority first, then by order value.")
    table(todo, {
        "name": "Product", "source": "Source", "priority": "Priority",
        "recommended_order": Number("Order quantity", format="%d"), "order_value": Number("Order value", format="$%,.0f"),
        "lead_time_days": Number("Lead time (days)", format="%.0f"), "current_stock": Number("In stock", format="%.0f"),
        "forecast_demand": Number("Forecast per month", format="%.0f"),
    }, key="buyer_orders", download="order_list.csv", height=420)
    left, right = st.columns(2)
    with left:
        chart(value_bars(todo.groupby("category")["order_value"].sum()), "Order value by category", "Recommended orders at standard cost")
    with right:
        chart(value_bars(todo.groupby("source")["order_value"].sum()), "Order value by source",
              "In-house products need a production order, not a purchase order.")


def warehouse_home():
    page_header("Warehouse", "What is running out, and what is taking up space")
    df, places = data.inventory(), data.locations()
    low = df[(df["recommended_order"] > 0) & (df["current_stock"] > 0)]
    out = df[(df["recommended_order"] > 0) & (df["current_stock"] <= 0)]
    clear = places[places["status"].isin(["Discontinued", "Dead Stock"]) & (places["quantity"] > 0)]
    kpis([
        {"label": "Low on the shelf", "value": f"{len(low)} products", "note": "Still in stock, below reorder point",
         "state": "warning" if len(low) else "good"},
        {"label": "Out of stock", "value": f"{len(out)} products", "note": "Nothing to pick",
         "state": "critical" if len(out) else "good"},
        {"label": "Units to clear", "value": number(clear["quantity"].sum()),
         "note": f"{clear['productid'].nunique()} products no longer selling"},
        {"label": "Storage areas in use", "value": number(places.loc[places["quantity"] > 0, "location_name"].nunique()),
         "note": f"{number(places['quantity'].sum())} units in total"},
    ])
    st.caption(SNAPSHOT_NOTE)
    actions((len(low), "product is running low: check the shelf count.",
             "products are running low: check the shelf counts.", "inventory"),
            (clear["productid"].nunique(), "product no longer sells and still takes up space.",
             "products no longer sell and still take up space.", "inventory"))

    section("Find it on the shelf", "Search with the magnifier at the top right of the table.")
    lists = {"Running low": places[places["productid"].isin(low["productid"])],
             "To clear": clear.sort_values("quantity", ascending=False), "Everything": places}
    choice = st.segmented_control("Show", list(lists), default="Running low", key="warehouse_list") or "Everything"
    table(lists[choice], {
        "productid": Number("ID", format="%d"), "name": "Product", "location_name": "Area", "shelf": "Shelf",
        "bin": "Bin", "quantity": Number("Units", format="%d"), "status": "Status",
    }, key="warehouse_table", download="shelf_list.csv", height=420)
    left, right = st.columns(2)
    with left:
        chart(value_bars(places.groupby("location_name")["quantity"].sum(), number), "Units by storage area", "The eight largest areas")
    with right:
        chart(value_bars(clear.groupby("location_name")["quantity"].sum(), number), "Units to clear by storage area",
              "Discontinued or no sales in 12 months")


def finance_home():
    page_header("Finance", "Cash held in stock, and cash needed for orders")
    df = data.product_details()
    s = data.inventory_summary(df, data.alerts())
    excess = df[df["excess_value"] > 0].sort_values("excess_value", ascending=False)
    ended = excess[excess["status"] == "Discontinued"]
    kpis([
        {"label": "Stock value", "value": money(s["stock_value"]), "note": "At standard cost"},
        {"label": "Excess stock", "value": money(s["excess_value"]), "note": f"{percent(s['excess_share'])} of stock value",
         "state": "warning" if s["excess_value"] else "good"},
        {"label": "Yearly cost of the excess", "value": money(excess["holding_cost"].sum()),
         "note": f"Assumes {HOLDING_COST_RATE:.0%} holding cost a year"},
        {"label": "Cash needed for orders", "value": money(s["order_value"]), "note": f"{s['to_order']} products"},
    ])
    st.caption(SNAPSHOT_NOTE)
    actions((len(ended), "discontinued product still holds stock value: consider clearance.",
             f"discontinued products still hold {money(ended['excess_value'].sum())}: consider clearance.", "inventory"),
            (s["to_order"], "order is waiting for budget.", f"recommended orders need {money(s['order_value'])}.", "inventory"))
    left, right = st.columns(2)
    with left:
        chart(value_bars(df.groupby("status")["stock_value"].sum()), "Stock value by status")
    with right:
        chart(value_bars(excess.groupby("category")["excess_value"].sum()), "Excess stock by category")
    section("Largest excess positions")
    table(excess, {
        "name": "Product", "category": "Category", "status": "Status", "excess_units": Number("Excess units", format="%.0f"),
        "excess_value": Number("Excess value", format="$%,.0f"), "holding_cost": Number("Cost per year", format="$%,.0f"),
        "standardcost": Number("Unit cost", format="$%,.2f"), "listprice": Number("List price", format="$%,.2f"),
    }, key="finance_excess", download="excess_stock.csv", height=420)


def sales_home():
    page_header("Sales", "What you cannot sell right now, and who to call")
    df, fc = data.product_details(), data.forecast()
    people = data.output("segmentation", "customer_segments.csv")
    at_risk = people[people["churn_risk"] >= AT_RISK]
    missing = df[df["exposed_revenue"] > 0].sort_values("exposed_revenue", ascending=False)
    growing = fc[fc["change"] > 0]
    kpis([
        {"label": "Sales at risk next month", "value": money(missing["exposed_revenue"].sum()),
         "note": f"{len(missing)} products out of stock", "state": "critical" if len(missing) else "good"},
        {"label": f"Forecast for {month(fc['forecast_month'].max())}", "value": f"{fc['forecast_quantity'].sum():,.0f} units",
         "note": f"{forecast_change(fc)} vs {month(fc['as_of_month'].max())}"},
        {"label": "Products expected to grow", "value": f"{len(growing)} of {len(fc)}", "note": "Compared with last month"},
        {"label": "Customers at risk", "value": number(len(at_risk)),
         "note": f"{money(at_risk['lifetime_value'].sum())} past revenue", "state": "warning" if len(at_risk) else "good"},
    ])
    st.caption(SNAPSHOT_NOTE + " Sales at risk = forecast demand × average past price of products with no stock.")
    actions((len(at_risk), "valuable customer may stop ordering: call first.",
             "customers may stop ordering: call the largest first.", "customers"),
            (len(missing), "product is out of stock: offer something else.",
             "products are out of stock: check suggestions before you quote.", "recommendations"))
    section("Out of stock and in demand")
    table(missing, {
        "name": "Product", "category": "Category", "forecast_demand": Number("Forecast per month", format="%.0f"),
        "avg_unit_price": Number("Average price", format="$%,.2f"),
        "exposed_revenue": Number("Sales at risk", format="$%,.0f"),
        "lead_time_days": Number("Lead time (days)", format="%.0f"),
    }, key="sales_missing", download="out_of_stock.csv", height=420)
    left, right = st.columns(2)
    with left:
        chart(value_bars(missing.groupby("category")["exposed_revenue"].sum()), "Sales at risk by category", "Next month")
    with right:
        chart(value_bars(data.territories().set_index("name")["revenue"]), "Revenue by territory", "The eight largest, all periods")


def health_banner() -> None:
    try:
        checks = data.health()["checks"]
    except data.MissingResults:
        return
    warnings = [c for c in checks if c["status"] == "warning"]
    if warnings:
        lines = "\n".join(f"- {CHECK_NAMES.get(c['check'], c['check'])}: {c['detail']}" for c in warnings)
        st.warning(f"**{len(warnings)} model check(s) need a look**\n\n{lines}", icon=":material/warning:")


# =============================================================================================
# Demand forecast
# =============================================================================================

@guarded
def demand():
    fc, m = data.forecast(), data.metrics("forecasting")
    last_month, next_month = fc["as_of_month"].max(), fc["forecast_month"].max()
    page_header("Demand forecast", f"Expected units per product for {month(next_month)}, "
                                   f"based on sales through {month(last_month)}")
    low, high = m["interval"]
    nominal, coverage = high - low, m["interval_coverage_test"]

    kpis([
        {"label": f"Forecast for {month(next_month)}", "value": f"{fc['forecast_quantity'].sum():,.0f} units",
         "note": f"{forecast_change(fc)} vs {month(last_month)}"},
        {"label": "Products forecast", "value": number(len(fc)), "note": "Every product currently selling"},
        {"label": "Forecast error (WAPE)", "value": percent(m["test"]["WAPE"], 1),
         "note": f"{percent(m['naive_test']['WAPE'], 1)} when repeating last month"},
        {"label": "Forecast range hit rate", "value": percent(coverage),
         "note": f"Target {percent(nominal)}: ranges are "
                 + ("wider than needed" if coverage > nominal + .05 else
                    "too narrow" if coverage < nominal - .05 else "well sized")},
    ])

    section("Product outlook")
    f1, f2 = st.columns([1, 2])
    view = category_filter(fc, "demand_category", f1).sort_values("forecast_quantity", ascending=False)
    names = view.set_index("productid")["name"]
    choice = f2.selectbox("Product", names.index, format_func=lambda p: f"{names[p]} ({p})", key="demand_product")
    row = view[view["productid"] == choice]
    r = row.iloc[0]
    history = data.demand_history()
    history = history[history["productid"] == choice].rename(columns={"quantity_sold": "units"})
    chart(demand_figure(history, row, interval=True), r["name"],
          f"{r['forecast_quantity']:,.0f} units forecast, likely between {r['lower_bound']:,.0f} and "
          f"{r['upper_bound']:,.0f}. Last month: {r['last_month_demand']:,.0f}.", key="product_outlook")

    section("All products in this view", "Sort by change to find the products moving most.")
    table(view, {
        "productid": Number("ID", format="%d"), "name": "Product", "category": "Category",
        "last_month_demand": Number("Last month", format="%.0f"),
        "forecast_quantity": Number("Forecast", format="%.0f"),
        "change": Number("Change", format="%+.0f"),
        "lower_bound": Number("Low", format="%.0f"), "upper_bound": Number("High", format="%.0f"),
        "confidence_score": Number("Demand stability", format="%.2f",
                                   help="1 = steady sales over the last 6 months, 0 = very irregular. "
                                        "It is not a probability that the forecast is right."),
    }, key="demand_table", download="demand_forecast.csv", height=420)

    section("How accurate is it?", f"Six months the model had not seen, retrained each month: forecasts for "
                                   f"{month(pd.Timestamp(m['test_period'][0]) + pd.offsets.MonthBegin(1))} to "
                                   f"{month(pd.Timestamp(m['test_period'][1]) + pd.offsets.MonthBegin(1))}.")
    left, right = st.columns(2)
    with left:
        scores = data.output("forecasting", "model_comparison.csv")
        scores = scores[scores["split"] == "test"].sort_values("WAPE")
        colors = [PRIMARY if name == m["selected_model"] else NEUTRAL for name in scores["model"]]
        fig = go.Figure(horizontal_bars(scores["model"], scores["WAPE"], scores["WAPE"].map(lambda v: f"{v:.1%}"), colors))
        chart(finish_bars(fig, len(scores), height=320), "Error by method",
              f"WAPE, lower is better. In use: {m['selected_model']}.")
    with right:
        test = data.output("forecasting", "test_predictions.csv", ("month", "forecast_month"))
        monthly = test.groupby("forecast_month")[["actual", "prediction_model", "prediction_naive"]].sum()
        fig = go.Figure()
        for column, name, color, dash in (("prediction_naive", "Repeat last month", NEUTRAL, "dash"),
                                          ("prediction_model", "Model", FORECAST, "solid"),
                                          ("actual", "Actual", PRIMARY, "solid")):
            fig.add_trace(go.Scatter(x=monthly.index, y=monthly[column], name=name, mode="lines+markers",
                                     line=dict(color=color, width=2, dash=dash), marker=dict(size=7),
                                     hovertemplate=f"{name}: %{{y:,.0f}}<extra></extra>"))
        fig.update_layout(height=320, hovermode="x unified")
        fig.update_xaxes(tickformat="%b %Y", dtick="M1")
        fig.update_yaxes(title_text="Units", tickformat=",", rangemode="tozero")
        chart(fig, "Forecast vs actual, all products", "Total units per month")


# =============================================================================================
# Inventory
# =============================================================================================

@guarded
def inventory():
    page_header("Inventory", "What to order, what to hold back, and why")
    inv, m = data.inventory(), data.metrics("inventory")
    s = data.inventory_summary(inv, data.alerts())
    backtest = m.get("service_level_backtest") or {}

    kpis([
        {"label": "Products to order", "value": f"{s['to_order']} of {s['active']}",
         "note": f"{m['high_priority']} are high priority", "state": "critical" if m["high_priority"] else "good"},
        {"label": "Recommended orders", "value": money(s["order_value"]), "note": "At standard cost"},
        {"label": "Excess stock", "value": money(s["excess_value"]),
         "note": f"{percent(s['excess_share'])} of {money(s['stock_value'])} held"},
        {"label": "Service level in backtest", "value": percent(backtest.get("achieved"), 1),
         "note": f"Target {percent(backtest.get('target'))}"} if backtest else
        {"label": "Service level in backtest", "value": "Not available", "note": "Run the forecast first"},
    ])
    st.caption(SNAPSHOT_NOTE)

    left, right = st.columns(2)
    with left:
        chart(status_figure(inv, 240), "Products by status", f"{s['active']} products currently sold")
    with right:
        excess = inv.groupby("status")["excess_value"].sum().loc[lambda v: v > 0].sort_values(ascending=False)
        fig = go.Figure(horizontal_bars(excess.index, excess, excess.map(money),
                                        [INVENTORY_STATUS_COLOR[x] for x in excess.index]))
        chart(finish_bars(fig, len(excess), height=240), "Where the excess stock is",
              "Value above target level. For discontinued products, all remaining stock.")

    section("Action list")
    f1, f2, f3 = st.columns(3)
    options = [x for x in data.STATUS_ORDER if x in set(inv["status"])]
    statuses = f1.multiselect("Status", options, default=[x for x in ("Stockout Risk", "Reorder") if x in options],
                              key="inventory_status", placeholder="All statuses")
    priorities = f2.multiselect("Priority", data.PRIORITY_ORDER, key="inventory_priority", placeholder="All priorities")
    view = category_filter(inv, "inventory_category", f3)
    if statuses:
        view = view[view["status"].isin(statuses)]
    if priorities:
        view = view[view["priority"].isin(priorities)]
    st.caption(markdown_text(f"{len(view)} products · {money(view['order_value'].sum())} to order · "
                             f"{money(view['excess_value'].sum())} excess"))
    table(view, {
        "productid": Number("ID", format="%d"), "name": "Product", "status": "Status", "priority": "Priority",
        "recommended_order": Number("Order quantity", format="%d"),
        "order_value": Number("Order value", format="$%,.0f"),
        "current_stock": Number("In stock", format="%.0f"),
        "forecast_demand": Number("Forecast per month", format="%.0f"),
        "reorder_point": Number("Reorder point", format="%.0f"), "safety_stock": Number("Safety stock", format="%.0f"),
        "lead_time_days": Number("Lead time (days)", format="%.0f"),
        "excess_value": Number("Excess value", format="$%,.0f"),
        "reason": st.column_config.TextColumn("Why", width="large"),
    }, key="inventory_table", download="inventory_actions.csv", height=460)
    st.caption(f"{m['components_excluded']} manufacturing components get no recommendation: their demand comes from the "
               f"bill of materials, not from sales orders. The order decision matches AdventureWorks' own reorder "
               f"points for {percent(m['agreement_with_aw_reorder_points'])} of products.")


# =============================================================================================
# Product lookup
# =============================================================================================

@guarded
def product():
    page_header("Product lookup", "Everything known about one product, with your profile's facts first")
    df = data.product_details()
    names = df.sort_values("name").set_index("productid")["name"]
    first = int(df.iloc[0]["productid"])        # the most urgent product
    choice = st.selectbox("Product", names.index, index=names.index.get_loc(first),
                          format_func=lambda p: f"{names[p]} ({p})", key="lookup_product")
    r = df[df["productid"] == choice].iloc[0]
    places = data.locations()
    places = places[(places["productid"] == choice) & (places["quantity"] > 0)]
    state = {"Stockout Risk": "critical", "Reorder": "warning", "Healthy": "good"}.get(r["status"], "neutral")
    purchased = r["source"] == "Purchased"

    groups = {
        "stock": ("Stock and demand", [
            {"label": "In stock", "value": number(r["current_stock"]), "note": r["status"], "state": state},
            {"label": "Forecast per month", "value": number(r["forecast_demand"]), "note": r["demand_source"]},
            {"label": "Reorder point", "value": number(r["reorder_point"]), "note": f"Safety stock {number(r['safety_stock'])}"},
            {"label": "Months of stock", "value": number(r["months_of_cover"], 1), "note": "At the forecast demand"},
        ]),
        "purchasing": ("Replenishment", [
            {"label": "Order quantity", "value": number(r["recommended_order"]),
             "note": f"{money(r['order_value'])} at standard cost" if r["recommended_order"] else "No order needed"},
            {"label": "Lead time", "value": f"{number(r['lead_time_days'])} days", "note": f"Based on: {r['lead_time_source']}"},
            {"label": "Source", "value": r["source"],
             "note": f"{number(r['vendors'])} vendor(s) on file" if purchased and pd.notna(r["vendors"]) else
             "" if purchased else "Replenished by work orders"},
            {"label": "Finished late", "value": percent(r["late_share"]), "note": "Share of past work orders"},
        ]),
        "storage": ("Storage", [
            {"label": "In stock", "value": number(r["current_stock"]), "note": r["status"], "state": state},
            {"label": "Storage places", "value": number(len(places)), "note": "With stock"},
            {"label": "Product number", "value": str(r["productnumber"]), "note": f"ID {choice}"},
        ]),
        "finance": ("Value", [
            {"label": "Stock value", "value": money(r["stock_value"]), "note": f"Unit cost ${r['standardcost']:,.2f}"},
            {"label": "Excess stock", "value": money(r["excess_value"]), "note": f"Costs {money(r['holding_cost'])} a year to hold"},
            {"label": "List price", "value": f"${r['listprice']:,.2f}",
             "note": f"Margin on list price {percent(1 - r['standardcost'] / r['listprice'])}" if r["listprice"] else ""},
            {"label": "Past revenue", "value": money(r["total_revenue"]), "note": "All periods in the data"},
        ]),
    }

    def show(name):
        title, items = groups[name]
        section(title)
        kpis(items)
        if name == "storage" and len(places):
            table(places, {"location_name": "Area", "shelf": "Shelf", "bin": "Bin",
                           "quantity": Number("Units", format="%d")}, key="lookup_places")

    st.info(markdown_text(r["reason"]), icon=":material/info:")
    first_groups = profiles.PROFILES[profiles.current()].facts
    for name in first_groups:
        show(name)
    forecast_row = data.forecast()
    forecast_row = forecast_row[forecast_row["productid"] == choice]
    if len(forecast_row):
        history = data.demand_history()
        history = history[history["productid"] == choice].rename(columns={"quantity_sold": "units"})
        chart(demand_figure(history, forecast_row, interval=True), "Monthly demand and forecast", key="lookup_demand")
    rest = [name for name in groups if name not in first_groups]
    if rest:
        with st.expander("More about this product"):
            for name in rest:
                show(name)
    st.caption(SNAPSHOT_NOTE)


# =============================================================================================
# Customers
# =============================================================================================

@guarded
def customers():
    page_header("Customers", "Who drives revenue, and who is likely to stop ordering")
    m = data.metrics("segmentation")
    profiles = data.output("segmentation", "segment_profiles.csv").sort_values("revenue_share", ascending=False)
    people = data.output("segmentation", "customer_segments.csv")
    churn = m.get("churn", {})
    at_risk = people[people["churn_risk"] >= AT_RISK].sort_values("lifetime_value", ascending=False)
    top = profiles.iloc[0]

    kpis([
        {"label": "Customers", "value": number(len(people)), "note": f"In {len(profiles)} segments"},
        {"label": "Largest revenue segment", "value": percent(top["revenue_share"]),
         "note": f"{top['segment']}: {top['customers']:,} customers"},
        {"label": "Customers at risk", "value": number(len(at_risk)),
         "note": f"{percent(AT_RISK)} or higher risk score", "state": "warning" if len(at_risk) else "good"},
        {"label": "Past revenue from them", "value": money(at_risk["lifetime_value"].sum()),
         "note": f"{percent(at_risk['lifetime_value'].sum() / people['lifetime_value'].sum(), 1)} of the total"},
    ])

    order = profiles["segment"]
    share = profiles["customers"] / profiles["customers"].sum()
    fig = go.Figure([
        horizontal_bars(order, share, share.map(lambda v: f"{v:.0%}"), NEUTRAL, name="Share of customers"),
        horizontal_bars(order, profiles["revenue_share"], profiles["revenue_share"].map(lambda v: f"{v:.1%}"),
                        PRIMARY, name="Share of revenue"),
    ])
    finish_bars(fig, len(order), series=2).update_layout(barmode="group", bargap=0.3, legend_traceorder="normal")
    chart(fig, "Segments: share of customers and revenue")

    section("What to do per segment")
    table(profiles, {
        "segment": "Segment", "customers": Number("Customers", format="%,d"),
        "median_recency_days": Number("Days since order", format="%.0f", help="Median"),
        "avg_frequency": Number("Orders each", format="%.1f", help="Average"),
        "median_monetary": Number("Median spend", format="$%,.0f"),
        "avg_churn_risk": Number("Risk score", format="%.2f", help="Average"),
        "recommended_action": st.column_config.TextColumn("Suggested action", width="large"),
    }, key="segment_table")

    section("At-risk customers worth a call", "Risk = no order expected in the next "
                                              f"{churn.get('horizon_days', 180)} days. Highest past revenue first.")
    f1, f2 = st.columns([1, 2])
    kinds = sorted(at_risk["customer_type"].unique())
    kind = f1.selectbox("Customer type", ["All", *kinds], key="risk_type",
                        format_func=lambda t: {"Store": "Resellers", "Individual": "Individuals"}.get(t, t))
    chosen = f2.multiselect("Segment", list(order), key="risk_segment", placeholder="All segments")
    view = at_risk if kind == "All" else at_risk[at_risk["customer_type"] == kind]
    if chosen:
        view = view[view["segment"].isin(chosen)]
    table(view, {
        "customerid": Number("Customer ID", format="%d"), "segment": "Segment",
        "lifetime_value": Number("Past revenue", format="$%,.0f"), "frequency": Number("Orders", format="%d"),
        "recency_days": Number("Days since last order", format="%d"),
        "churn_risk": st.column_config.ProgressColumn("Risk score", min_value=0, max_value=1, format="%.3f"),
        "favourite_category": "Buys mostly",
    }, key="risk_table", download="at_risk_customers.csv", height=420)

    if churn.get("precision_at_0.8_model_all") is not None:
        section("How far to trust the risk score")
        st.markdown(f"In the last test, **{percent(churn['precision_at_0.8_model_all'])}** of customers scoring "
                    f"{percent(AT_RISK)} or higher did stop ordering, against {percent(churn['test_churn_rate'])} "
                    "of all customers.")
        weak = [c for c in churn.get("calibration", []) if abs(c["predicted"] - c["observed"]) > 0.15]
        if weak:
            w = max(weak, key=lambda c: c["customers"])
            st.markdown(f"Below that level, use the score to rank customers, not as a probability: a group scored "
                        f"around {percent(w['predicted'])} actually stopped ordering {percent(w['observed'])} of the time.")


# =============================================================================================
# Recommendations
# =============================================================================================

@guarded
def recommendations():
    page_header("Product recommendations", "What to offer next to a product, or to a customer")
    by_product = data.output("recommendation", "product_recommendations.csv")
    by_customer = data.output("recommendation", "customer_recommendations.csv")
    m = data.metrics("recommendation")
    n = m["top_n"]

    left, right = st.columns(2)
    with left, st.container(border=True):
        section("Customers also bought")
        names = by_product.drop_duplicates("productid").set_index("productid")["product_name"].sort_values()
        pid = st.selectbox("Product", names.index, format_func=lambda p: f"{names[p]} ({p})", key="rec_product")
        table(by_product[by_product["productid"] == pid].sort_values("rank"),
              {"rank": Number("#", format="%d", width=40), "recommended_name": "Offer", "reason": "Why"},
              key="rec_product_table")
    with right, st.container(border=True):
        section("For one customer")
        cid = st.number_input("Customer ID", min_value=1, step=1, key="rec_customer",
                              value=int(by_customer["customerid"].iloc[0]),
                              help=f"IDs run from {by_customer['customerid'].min()} to {by_customer['customerid'].max()}")
        recs = by_customer[by_customer["customerid"] == cid].sort_values("rank")
        if recs.empty:
            st.info(f"Customer {cid} has no orders in the data, so there is nothing to base a suggestion on.",
                    icon=":material/person_off:")
        else:
            table(recs, {"rank": Number("#", format="%d", width=40), "recommended_name": "Offer", "reason": "Why"},
                  key="rec_customer_table")
            if (recs["reason"] == "Buy again").any():
                st.caption("“Buy again” appears for resellers, who reorder the same products.")

    evaluation = data.output("recommendation", "evaluation.csv")
    basket, following = f"basket_hit@{n}", f"next_purchase_hit@{n}"
    section("Do the suggestions work?", f"How often at least one of {n} suggestions was really bought, "
                                        f"on the last {m['holdout_days']} days of orders.")
    left, right = st.columns(2)
    for column, title, box in ((basket, "On a product page", left), (following, "For a customer's next order", right)):
        scores = evaluation.sort_values(column, ascending=False)
        colors = [PRIMARY if x == m["method"] else NEUTRAL for x in scores["method"]]
        fig = go.Figure(horizontal_bars(scores["method"], scores[column], scores[column].map(lambda v: f"{v:.1%}"), colors))
        with box:
            chart(finish_bars(fig, len(scores)), title, f"Hit rate, higher is better. In use: {m['method']}.")


# =============================================================================================
# Model health
# =============================================================================================

CHECK_NAMES = {
    "forecast_vs_baseline_recent": "Recent forecast vs simple methods",
    "forecast_degradation": "Forecast vs previous run",
    "safety_stock": "Safety stock service level",
    "churn_model": "Churn ranking",
    "recommendations": "Recommendations vs bestsellers",
}
CHECK_STATUS = {"ok": "● OK", "warning": "◆ Needs a look", "n/a": "– Not checked"}


@guarded
def model_health():
    page_header("Model health", "Automatic checks after every pipeline run")
    report = data.health()
    checks = pd.DataFrame(report["checks"])
    warnings, passed = int((checks["status"] == "warning").sum()), int((checks["status"] == "ok").sum())
    history, versions = data.metrics_history(), data.model_versions()

    kpis([
        {"label": "Checks passed", "value": f"{passed} of {len(checks)}",
         "note": f"{warnings} need a look" if warnings else "No warnings", "state": "warning" if warnings else "good"},
        {"label": "Pipeline runs recorded", "value": number(len(history)), "note": "Each run retrains every model"},
        {"label": "Last check", "value": f"{pd.Timestamp(report['run_at']):%d %b %Y}",
         "note": f"{pd.Timestamp(report['run_at']):%H:%M}"},
    ])
    section("Checks")
    table(checks.assign(check=checks["check"].map(CHECK_NAMES).fillna(checks["check"]),
                        result=checks["status"].map(CHECK_STATUS).fillna(checks["status"])),
          {"check": "Check", "result": "Result", "detail": st.column_config.TextColumn("Detail", width="large")},
          key="checks_table")

    section("Forecast error over runs")
    if len(history) < 2:
        st.info("The trend appears after the second pipeline run.", icon=":material/timeline:")
    else:
        fig = go.Figure()
        runs = list(range(1, len(history) + 1))
        when = history["run_at"].dt.strftime("%d %b %Y, %H:%M")
        for column, name, color, dash in (("naive_wape", "Repeat last month", NEUTRAL, "dash"),
                                          ("forecast_wape", "Model", PRIMARY, "solid")):
            fig.add_trace(go.Scatter(x=runs, y=history[column], name=name, mode="lines+markers", customdata=when,
                                     line=dict(color=color, width=2, dash=dash), marker=dict(size=7),
                                     hovertemplate=f"{name}: %{{y:.1%}}<br>%{{customdata}}<extra></extra>"))
        fig.update_layout(height=300)
        fig.update_xaxes(title_text="Pipeline run", dtick=1 if len(runs) <= 20 else None)
        fig.update_yaxes(title_text="WAPE", tickformat=".0%", rangemode="tozero")
        chart(fig, "Test error per run", "Lower is better. A jump can also come from new data or a changed method.")

    section("Models in use")
    if versions.empty:
        st.info("No trained models found in artifacts/.", icon=":material/deployed_code:")
    else:
        table(versions, {"model": "Model", "version": "Version",
                         "trained": st.column_config.DatetimeColumn("Trained", format="D MMM YYYY, HH:mm")},
              key="versions_table")


# The same threshold as models.segmentation.AT_RISK_THRESHOLD (a test keeps them equal); not imported
# from there because that would load scikit-learn's clustering stack for one number.
AT_RISK = 0.8
