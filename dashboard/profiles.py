"""
Role views: what each profile sees first. A profile changes the order of the pages, the home page and
the product details. It is a display preference, not a permission: every page stays reachable.
"""

from dataclasses import dataclass

import streamlit as st

DEFAULT = "operations"


@dataclass(frozen=True)
class Profile:
    label: str
    pages: tuple[str, ...]      # shown first in the menu; the rest go under "More pages"
    facts: tuple[str, ...]      # product detail groups shown first on the Product lookup page


PROFILES = {
    "operations": Profile("Operations lead", ("overview", "demand", "inventory", "product", "customers",
                                              "recommendations", "model-health"), ("stock", "purchasing", "storage", "finance")),
    "buyer": Profile("Buyer", ("overview", "inventory", "demand", "product"), ("purchasing", "stock")),
    "warehouse": Profile("Warehouse", ("overview", "product", "inventory"), ("storage", "stock")),
    "finance": Profile("Finance", ("overview", "inventory", "product", "customers"), ("finance", "stock")),
    "sales": Profile("Sales", ("overview", "customers", "recommendations", "product", "demand"), ("stock", "finance")),
}


def current() -> str:
    key = st.session_state.get("profile", DEFAULT)
    return key if key in PROFILES else DEFAULT


def switcher() -> None:
    """The profile menu. ?view=buyer in the address opens the dashboard as that profile."""
    if "profile" not in st.session_state:
        wanted = st.query_params.get("view", DEFAULT)
        st.session_state.profile = wanted if wanted in PROFILES else DEFAULT
    st.selectbox("View as", list(PROFILES), format_func=lambda k: PROFILES[k].label, key="profile",
                 help="Changes what you see first. It does not limit access to any page.")
