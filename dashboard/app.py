"""
SupplyMind-AI dashboard (Phase 10).

    streamlit run dashboard/app.py

Reads the CSV/JSON outputs written by run_pipeline.py — no database needed.
"""

import html
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.config import FEATURE_DIR, OUTPUT_DIR  # noqa: E402
from dashboard.theme import (  # noqa: E402
    INVENTORY_STATUS_COLOR, NEUTRAL, SERIES, finish, style_bars, style_lines,
)

st.set_page_config(page_title="SupplyMind-AI", page_icon="📦", layout="wide")
st.markdown(f"<style>{(Path(__file__).parent / 'style.css').read_text(encoding='utf-8')}</style>",
            unsafe_allow_html=True)


# ============================================================
# Data loading
# ============================================================

# Files are cached by (path, modification time): a pipeline run that rewrites
# a file is picked up on the next rerun, without restarting the dashboard.

@st.cache_data(max_entries=64)
def _read_csv(path: Path, dates: tuple, modified: float) -> pd.DataFrame:
    return pd.read_csv(path, parse_dates=list(dates))


@st.cache_data(max_entries=16)
def _read_json(path: Path, modified: float) -> dict:
    return json.loads(path.read_text())


def csv(path: Path, dates: tuple = ()) -> pd.DataFrame:
    return _read_csv(path, dates, path.stat().st_mtime)


def metrics(module: str) -> dict:
    path = OUTPUT_DIR / module / "metrics.json"
    return _read_json(path, path.stat().st_mtime)


STATE_FILE = OUTPUT_DIR / "pipeline_state.json"   # written by run_pipeline.py after each run


@st.fragment(run_every="30s")
def reload_when_results_change():
    """Check every 30 s; when a pipeline run has finished since this page loaded, reload it."""
    version = STATE_FILE.stat().st_mtime if STATE_FILE.exists() else None
    if "results_version" not in st.session_state:
        st.session_state.results_version = version
    elif version != st.session_state.results_version:
        st.session_state.results_version = version
        st.rerun()
    if version:
        finished = json.loads(STATE_FILE.read_text()).get("finished_at", "").replace("T", " ")
        st.caption(f"Results updated: {finished}")


def require(*paths: Path) -> bool:
    missing = [p for p in paths if not p.exists()]
    if missing:
        st.info("Results for this page aren't available yet. They will appear here after the next "
                "model run.", icon=":material/hourglass_empty:")
        return False
    return True


def product_names() -> pd.Series:
    return csv(FEATURE_DIR / "products" / "product_features.csv").set_index("productid")["name"]


def page_header(title: str, subtitle: str, eyebrow: str):
    st.markdown(
        f'<div class="sm-hero"><span class="sm-eyebrow">{html.escape(eyebrow)}</span>'
        f'<div class="sm-title">{html.escape(title)}</div>'
        f'<p class="sm-subtitle">{html.escape(subtitle)}</p></div>',
        unsafe_allow_html=True,
    )


def show(fig):
    st.plotly_chart(finish(fig), width="stretch")


def show_table(df: pd.DataFrame, label: str = "Show data"):
    with st.expander(label):
        st.dataframe(df, width="stretch", hide_index=True)


# ============================================================
# Pages
# ============================================================

def model_health():
    """Warnings from models/monitoring.py (written on every pipeline run)."""
    path = OUTPUT_DIR / "monitoring" / "health.json"
    if not path.exists():
        return
    checks = pd.DataFrame(_read_json(path, path.stat().st_mtime)["checks"])
    for _, c in checks[checks["status"] == "warning"].iterrows():
        st.warning(f"**Model health: {c['check'].replace('_', ' ')}**: {c['detail']}")
    ok = int((checks["status"] == "ok").sum())
    history = OUTPUT_DIR / "monitoring" / "metrics_history.csv"
    runs = len(csv(history)) if history.exists() else 0
    with st.expander(f"Model health: {ok} of {len(checks)} checks OK · {runs} run(s) in history"):
        st.dataframe(checks.assign(check=checks["check"].str.replace("_", " ")),
                     width="stretch", hide_index=True)


def page_overview():
    page_header("Supply chain overview", "AI-powered supply chain analytics on AdventureWorks", "Overview")

    totals_path = FEATURE_DIR / "demand" / "monthly_total_demand.csv"
    if not require(totals_path, OUTPUT_DIR / "forecasting" / "metrics.json", OUTPUT_DIR / "inventory" / "metrics.json"):
        return

    totals = csv(totals_path, ("month",))
    products = csv(FEATURE_DIR / "products" / "product_features.csv")
    fc, inv = metrics("forecasting"), metrics("inventory")
    forecast = csv(OUTPUT_DIR / "forecasting" / "demand_forecast.csv")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Revenue (all time)", f"${totals['sales'].sum() / 1e6:,.1f}M")
    c2.metric("Orders", f"{totals['orders'].sum():,}")
    c3.metric(f"Forecast units · {fc['forecast_month'][:7]}", f"{forecast['forecast_quantity'].sum():,.0f}")
    c4.metric("Forecast error (WAPE)", f"{fc['test']['WAPE']:.1%}",
              f"{-fc['wape_improvement_vs_naive']:.1%} vs naive", delta_color="inverse")
    c5.metric("Critical stock alerts", inv["status_counts"].get("Stockout Risk", 0))

    model_health()

    left, right = st.columns([3, 2])
    with left:
        totals["Month"] = totals["is_complete"].map({1: "Complete month", 0: "Incomplete (excluded)"})
        fig = px.bar(totals, x="month", y="sales", color="Month", title="Monthly revenue",
                     color_discrete_map={"Complete month": SERIES[0], "Incomplete (excluded)": NEUTRAL},
                     labels={"month": "", "sales": "Revenue ($)"})
        show(style_bars(fig))
    with right:
        by_cat = (products.groupby("category", as_index=False)["total_revenue"].sum()
                  .query("total_revenue > 0").sort_values("total_revenue"))
        fig = px.bar(by_cat, x="total_revenue", y="category", orientation="h", title="Revenue by category",
                     labels={"total_revenue": "Revenue ($)", "category": ""}, text_auto=".3s",
                     color_discrete_sequence=[SERIES[0]])
        show(style_bars(fig))

    territories = FEATURE_DIR / "shared" / "territory_features.csv"
    if territories.exists():
        terr = csv(territories).sort_values("revenue")
        fig = px.bar(terr, x="revenue", y="name", orientation="h", title="Revenue by sales territory",
                     labels={"revenue": "Revenue ($)", "name": ""}, text_auto=".3s",
                     color_discrete_sequence=[SERIES[0]], hover_data=["customers", "orders", "yoy_growth"])
        show(style_bars(fig))
        show_table(terr[["name", "region_group", "revenue", "orders", "customers", "avg_order_value", "yoy_growth"]])


def page_forecast():
    page_header("Demand forecasting", "Next-month demand per product, with 80% prediction intervals", "Forecast")
    paths = [OUTPUT_DIR / "forecasting" / f for f in
             ["model_comparison.csv", "test_predictions.csv", "demand_forecast.csv", "metrics.json"]]
    if not require(*paths):
        return
    m = metrics("forecasting")
    comparison = csv(paths[0])
    test = csv(paths[1], ("month", "forecast_month"))
    forecast = csv(paths[2], ("forecast_month",))
    names = product_names()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Selected model", m["selected_model"])
    vs_key, vs_label = (("wape_improvement_vs_best_baseline", f"vs {m['best_baseline']}") if "best_baseline" in m
                        else ("wape_improvement_vs_naive", "vs naive"))
    c2.metric("Test WAPE", f"{m['test']['WAPE']:.1%}", f"{-m[vs_key]:.1%} {vs_label}",
              delta_color="inverse")
    c3.metric("Test MAE (units/product)", f"{m['test']['MAE']:.1f}")
    c4.metric("80% interval coverage", f"{m['interval_coverage_test']:.0%}")

    left, right = st.columns(2)
    with left:
        test_scores = comparison[comparison["split"] == "test"].sort_values("WAPE", ascending=False)
        fig = px.bar(test_scores, x="WAPE", y="model", color="type", orientation="h",
                     title="Test error by model (lower is better)", text_auto=".1%",
                     color_discrete_map={"ml": SERIES[0], "legacy": SERIES[1], "baseline": NEUTRAL},
                     labels={"model": "", "type": "Model type"})
        fig.update_xaxes(tickformat=".0%")
        show(style_bars(fig))
    with right:
        monthly = test.groupby("forecast_month")[["actual", "prediction_model", "prediction_naive"]].sum().reset_index()
        long = monthly.melt("forecast_month", var_name="series", value_name="units")
        long["series"] = long["series"].map({"actual": "Actual", "prediction_model": m["selected_model"],
                                             "prediction_naive": "Naive"})
        fig = px.line(long, x="forecast_month", y="units", color="series", markers=True,
                      title="Total demand in the test period",
                      color_discrete_sequence=[SERIES[0], SERIES[1], NEUTRAL],
                      labels={"forecast_month": "", "units": "Units", "series": ""})
        fig.update_layout(hovermode="x unified")
        show(style_lines(fig))

    st.subheader(f"Product forecast for {m['forecast_month'][:7]}")
    # the exact monthly history the model used (reseller batches in the month they close)
    history_path = OUTPUT_DIR / "forecasting" / "demand_history.csv"
    history = csv(history_path if history_path.exists() else FEATURE_DIR / "demand" / "monthly_product_demand.csv",
                  ("month",))
    forecast["name"] = forecast["productid"].map(names)
    ranked = forecast.sort_values("forecast_quantity", ascending=False)
    choice = st.selectbox("Product", ranked["productid"], format_func=lambda p: f"{names.get(p, p)} ({p})")

    h = history[history["productid"] == choice]
    f = forecast[forecast["productid"] == choice].iloc[0]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=h["month"], y=h["quantity_sold"], name="Actual demand", mode="lines+markers",
                             line=dict(color=SERIES[0], width=2), marker=dict(size=8)))
    fig.add_trace(go.Scatter(x=[f["forecast_month"]], y=[f["forecast_quantity"]], name="Forecast (80% interval)",
                             mode="markers", marker=dict(color=SERIES[1], size=12),
                             error_y=dict(type="data", symmetric=False,
                                          array=[f["upper_bound"] - f["forecast_quantity"]],
                                          arrayminus=[f["forecast_quantity"] - f["lower_bound"]],
                                          color=SERIES[1], thickness=2)))
    fig.update_layout(title=f"{f['name']}: {f['forecast_quantity']:.0f} units forecast "
                            f"({f['lower_bound']:.0f}–{f['upper_bound']:.0f}), confidence {f['confidence_score']:.2f}",
                      yaxis_title="Units", hovermode="x unified")
    show(fig)
    show_table(ranked[["productid", "name", "last_month_demand", "forecast_quantity", "lower_bound",
                       "upper_bound", "confidence_score"]], "All product forecasts")


def page_inventory():
    page_header("Inventory optimization", "Stock status, reorder points and recommended orders", "Inventory")
    path = OUTPUT_DIR / "inventory" / "inventory_recommendations.csv"
    if not require(path, OUTPUT_DIR / "inventory" / "metrics.json"):
        return
    m = metrics("inventory")
    df = csv(path)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("High-priority actions", m["high_priority"])
    c2.metric("Recommended orders", f"${m['total_order_value'] / 1e3:,.0f}K")
    c3.metric("Excess stock", f"${m['total_excess_value'] / 1e6:,.1f}M")
    c4.metric("Agrees with AW reorder points", f"{m['agreement_with_aw_reorder_points']:.0%}")

    counts = df[df["status"] != "Component"]["status"].value_counts().reset_index()
    counts.columns = ["status", "products"]
    fig = px.bar(counts, x="products", y="status", orientation="h", color="status", text="products",
                 color_discrete_map=INVENTORY_STATUS_COLOR, title="Finished goods by stock status",
                 labels={"status": "", "products": "Products"})
    fig.update_layout(showlegend=False, yaxis=dict(categoryorder="total ascending"))
    show(style_bars(fig))
    st.caption(f"{m['components_excluded']} manufacturing components are excluded: their demand comes from the "
               "bill of materials, not sales orders.")

    st.subheader("Action list")
    f1, f2, f3 = st.columns(3)
    statuses = f1.multiselect("Status", sorted(df["status"].unique()), default=["Stockout Risk", "Reorder"])
    priorities = f2.multiselect("Priority", ["High", "Medium", "Low"], default=["High", "Medium", "Low"])
    categories = f3.multiselect("Category", sorted(df["category"].dropna().unique()))
    view = df[df["status"].isin(statuses) & df["priority"].isin(priorities)]
    if categories:
        view = view[view["category"].isin(categories)]
    st.dataframe(
        view[["productid", "name", "category", "status", "priority", "current_stock", "forecast_demand",
              "safety_stock", "reorder_point", "recommended_order", "order_value", "excess_value", "reason"]]
        .sort_values(["priority", "order_value", "excess_value"], ascending=[True, False, False]),
        width="stretch", hide_index=True,
        column_config={
            "order_value": st.column_config.NumberColumn("order value", format="$%.0f"),
            "excess_value": st.column_config.NumberColumn("excess value", format="$%.0f"),
            "forecast_demand": st.column_config.NumberColumn("forecast/month", format="%.0f"),
        },
    )


def page_customers():
    page_header("Customer segmentation", "Who buys, how often, how much, and who is at risk of leaving",
                "Customers")
    paths = [OUTPUT_DIR / "segmentation" / f for f in ["segment_profiles.csv", "customer_segments.csv", "metrics.json"]]
    if not require(*paths):
        return
    m = metrics("segmentation")
    profiles = csv(paths[0])
    customers = csv(paths[1])

    c1, c2, c3 = st.columns(3)
    c1.metric("Customers", f"{m['customers']:,}")
    c2.metric("Segments (K-Means)", m["k"])
    c3.metric("Agreement with hierarchical", f"ARI {m['hierarchical_comparison']['adjusted_rand_index']:.2f}")

    order = profiles["segment"].tolist()
    colors = {s: SERIES[i] for i, s in enumerate(sorted(order))}  # colour follows the segment, not its rank

    left, right = st.columns(2)
    with left:
        fig = px.bar(profiles, x="customers", y="segment", orientation="h", color="segment", text="customers",
                     color_discrete_map=colors, title="Customers per segment", labels={"segment": "", "customers": ""})
        fig.update_layout(showlegend=False, yaxis=dict(categoryorder="array", categoryarray=order[::-1]))
        show(style_bars(fig))
    with right:
        fig = px.bar(profiles, x="revenue_share", y="segment", orientation="h", color="segment",
                     color_discrete_map=colors, title="Share of revenue", text_auto=".1%",
                     labels={"segment": "", "revenue_share": ""})
        fig.update_layout(showlegend=False, yaxis=dict(categoryorder="array", categoryarray=order[::-1]))
        fig.update_xaxes(tickformat=".0%")
        show(style_bars(fig))

    st.dataframe(
        profiles[["segment", "customers", "median_recency_days", "avg_frequency", "median_monetary",
                  "revenue_share", "avg_churn_risk", "recommended_action"]],
        width="stretch", hide_index=True,
        column_config={"revenue_share": st.column_config.NumberColumn("revenue share", format="percent"),
                       "median_monetary": st.column_config.NumberColumn("median spend", format="$%.0f")},
    )

    st.subheader("At-risk valuable customers")
    at_risk = customers[(customers["churn_risk"] >= 0.8)].sort_values("lifetime_value", ascending=False).head(50)
    st.dataframe(at_risk[["customerid", "segment", "customer_type", "lifetime_value", "frequency",
                          "recency_days", "churn_risk", "favourite_category"]],
                 width="stretch", hide_index=True)


def page_recommendations():
    page_header("Product recommendations", "Bought-together and next-purchase suggestions", "Recommendations")
    paths = [OUTPUT_DIR / "recommendation" / f for f in
             ["product_recommendations.csv", "customer_recommendations.csv", "evaluation.csv", "metrics.json"]]
    if not require(*paths):
        return
    by_product, by_customer, evaluation = csv(paths[0]), csv(paths[1]), csv(paths[2])
    m = metrics("recommendation")
    n = m["top_n"]

    long = evaluation.melt("method", value_vars=[f"basket_hit@{n}", f"next_purchase_hit@{n}"],
                           var_name="task", value_name="hit rate")
    long["task"] = long["task"].map({f"basket_hit@{n}": "Product page (bought together)",
                                     f"next_purchase_hit@{n}": "Customer next purchase"})
    fig = px.bar(long, x="hit rate", y="method", color="task", barmode="group", orientation="h",
                 text_auto=".0%", title=f"Hit rate @{n} on the last {m['holdout_days']} days (higher is better)",
                 color_discrete_sequence=SERIES[:2], labels={"method": "", "task": ""})
    fig.update_xaxes(tickformat=".0%")
    show(style_bars(fig))

    left, right = st.columns(2)
    with left:
        st.subheader("Customers who bought this also bought")
        products = by_product.drop_duplicates("productid").sort_values("product_name")
        pid = st.selectbox("Product", products["productid"],
                           format_func=lambda p: products.set_index("productid").loc[p, "product_name"])
        st.dataframe(by_product[by_product["productid"] == pid][["rank", "recommended_name", "reason"]],
                     width="stretch", hide_index=True)
    with right:
        st.subheader("Recommendations for a customer")
        cid = st.number_input("Customer ID", min_value=int(by_customer["customerid"].min()),
                              max_value=int(by_customer["customerid"].max()),
                              value=int(by_customer["customerid"].iloc[0]))
        recs = by_customer[by_customer["customerid"] == cid]
        if recs.empty:
            st.info("No purchase history for this customer.")
        else:
            columns = [c for c in ["rank", "recommended_name", "reason"] if c in recs]
            st.dataframe(recs[columns], width="stretch", hide_index=True)


PAGES = {
    "Overview": page_overview,
    "Demand Forecast": page_forecast,
    "Inventory": page_inventory,
    "Customers": page_customers,
    "Recommendations": page_recommendations,
}

ICONS = {
    "Overview": ":material/space_dashboard:",
    "Demand Forecast": ":material/trending_up:",
    "Inventory": ":material/inventory_2:",
    "Customers": ":material/groups:",
    "Recommendations": ":material/recommend:",
}

with st.sidebar:
    st.markdown(
        '<div class="sm-brand"><div class="sm-logo">SM</div>'
        '<div><div class="sm-brand-name">SupplyMind-AI</div>'
        '<div class="sm-brand-tag">Supply chain intelligence</div></div></div>'
        '<div class="sm-nav-label">Menu</div>',
        unsafe_allow_html=True,
    )
    page = st.radio("Page", list(PAGES), format_func=lambda p: f"{ICONS[p]}&nbsp;&nbsp;{p}",
                    label_visibility="collapsed")
    st.divider()
    st.caption("Data: AdventureWorks sample database")
    reload_when_results_change()

PAGES[page]()
