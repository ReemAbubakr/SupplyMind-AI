"""
SupplyMind-AI dashboard.

    streamlit run dashboard/app.py

Reads the CSV/JSON files written by run_pipeline.py; no database connection is needed.
Pages: views.py, workflows.py · roles: profiles.py · data access: data.py · shared components: components.py · charts: theme.py
"""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard import data, profiles, views, workflows  # noqa: E402

st.set_page_config(page_title="SupplyMind-AI", page_icon=":material/inventory_2:", layout="wide")
st.html(f"<style>{(Path(__file__).parent / 'style.css').read_text(encoding='utf-8')}</style>")

PAGES = {
    "overview": st.Page(views.overview, title="Overview", icon=":material/space_dashboard:", default=True),
    "demand": st.Page(views.demand, title="Demand forecast", icon=":material/trending_up:", url_path="demand"),
    "inventory": st.Page(views.inventory, title="Inventory", icon=":material/inventory_2:", url_path="inventory"),
    "product": st.Page(views.product, title="Product lookup", icon=":material/search:", url_path="product"),
    "decisions": st.Page(workflows.decisions, title="Decisions", icon=":material/fact_check:", url_path="decisions"),
    "what-if": st.Page(workflows.what_if, title="What-if", icon=":material/tune:", url_path="what-if"),
    "ask": st.Page(workflows.ask, title="Ask the data", icon=":material/question_answer:", url_path="ask"),
    "customers": st.Page(views.customers, title="Customers", icon=":material/groups:", url_path="customers"),
    "recommendations": st.Page(views.recommendations, title="Recommendations", icon=":material/sell:",
                               url_path="recommendations"),
    "model-health": st.Page(views.model_health, title="Model health", icon=":material/monitor_heart:",
                            url_path="model-health"),
}
st.session_state["_pages"] = PAGES      # lets a view link to another page


@st.fragment(run_every="30s")
def reload_when_results_change():
    """Check every 30 s; when a pipeline run has finished since this page loaded, reload it."""
    version = data.results_version()
    if st.session_state.setdefault("results_version", version) != version:
        st.session_state.results_version = version
        st.rerun()
    finished = data.results_finished_at()
    st.caption(f"Results from {finished}" if finished else "No finished pipeline run yet")


page = st.navigation(list(PAGES.values()), position="hidden")
with st.sidebar:
    st.markdown('<div class="sm-brand">SupplyMind-AI<span>Supply chain intelligence</span></div>',
                unsafe_allow_html=True)
    profiles.switcher()
    main = profiles.PROFILES[profiles.current()].pages
    for name in main:
        st.page_link(PAGES[name])
    more = [name for name in PAGES if name not in main]
    if more:
        with st.expander("More pages", expanded=page in [PAGES[name] for name in more]):
            for name in more:
                st.page_link(PAGES[name])
    st.divider()
    reload_when_results_change()
    st.caption("Source: AdventureWorks sample database")

page.run()
