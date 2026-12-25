"""
Role views: what each role sees. A role selects the home page, the menu and the first product facts. It is a
display preference, not a permission: every page can still be opened under "More pages".
"""

from dataclasses import dataclass

import streamlit as st

from config.roles import DEFAULT_ROLE, ROLES, resolve_role


@dataclass(frozen=True)
class Profile:
    pages: tuple[str, ...]      # the role's menu; the rest is folded under "More pages"
    facts: tuple[str, ...]      # product detail groups shown first on the Product lookup page
    decides: str | None         # kind of decision the role works on (database/decisions.py)


PROFILES = {
    "planner": Profile(("overview", "decisions", "what-if", "inventory", "demand", "product", "ask"),
                       ("stock", "purchasing", "storage"), "reorder"),
    "finance": Profile(("overview", "decisions", "what-if", "inventory", "product", "ask"),
                       ("finance", "purchasing"), "reorder"),
    "growth": Profile(("overview", "decisions", "customers", "recommendations", "product", "ask"),
                      ("stock", "finance"), "retention"),
    "mlops": Profile(("overview", "demand", "ask"), ("stock",), None),
}


def current() -> str:
    return resolve_role(st.session_state.get("profile", DEFAULT_ROLE))


def switcher() -> None:
    """
    The role menu. The choice is kept in the address (?view=finance), so it survives a refresh and can be
    bookmarked or shared.
    """
    if "profile" not in st.session_state:
        st.session_state.profile = resolve_role(st.query_params.get("view", DEFAULT_ROLE))
    st.selectbox("View as", list(ROLES), format_func=ROLES.get, key="profile",
                 help="Changes what you see. It does not limit access to any page.")
    st.query_params["view"] = st.session_state.profile
