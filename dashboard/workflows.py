"""Pages where the user does something: try a scenario, record a decision, ask a question."""

from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.roles import ROLES
from dashboard import data, impact, profiles
from dashboard.assistant import get_assistant
from dashboard.components import chart, guarded, kpis, markdown_text, money, number, page_header, section, table
from dashboard.theme import NEUTRAL, PRIMARY, finish_bars, horizontal_bars
from dashboard.views import AT_RISK, SNAPSHOT_NOTE, Number, decision_impact

ACTION_LABEL = {"approved": "● Approved", "deferred": "◆ Deferred", "rejected": "▲ Rejected",
                "flagged": "● Flagged", "withdrawn": "– Undone"}
BULK = 10                   # more items than this need an extra confirmation
CURRENT_LEVEL = 95.0        # the slider position that stands for the pipeline's own setting


# =============================================================================================
# What-if
# =============================================================================================

@guarded
def what_if():
    page_header("What-if", "Try another service level or a vendor delay. Nothing is saved or ordered.")
    left, right = st.columns(2)
    level = left.slider("Service level target", 80.0, 99.5, CURRENT_LEVEL, 0.5, format="%.1f%%", key="whatif_level",
                        help="Share of replenishment cycles that should pass without a stockout. The pipeline uses 95%.")
    delay = right.slider("Vendor delay (days)", 0, 90, 0, 5, key="whatif_delay",
                         help="Extra days for purchased products. Products made in-house are not affected.")
    plan = data.what_if(None if level == CURRENT_LEVEL else level / 100, delay)
    plan = plan[plan["status"] != "Component"]
    changed = plan[plan["order_change"] != 0].sort_values("new_order_value", ascending=False)

    def compare(column, fmt):
        now, then = plan[column].sum(), plan[f"new_{column}"].sum()
        change = then - now
        return {"value": fmt(then), "note": "No change" if round(change, 2) == 0 else
                f"{'+' if change > 0 else '-'}{fmt(abs(change))} from {fmt(now)}"}
    count_now, count_new = int((plan["recommended_order"] > 0).sum()), int((plan["new_recommended_order"] > 0).sum())
    kpis([
        {"label": "Order spend", **compare("order_value", money)},
        {"label": "Products to order", "value": number(count_new), "note": f"{count_now} today"},
        {"label": "Safety stock (units)", **compare("safety_stock", number)},
        {"label": "Orders that change", "value": number(len(changed)), "note": "New, larger or smaller orders"},
    ])
    st.caption(SNAPSHOT_NOTE + " The buffer is calibrated on past errors at the current level; other levels are scaled from it.")

    by_category = plan.groupby("category")[["order_value", "new_order_value"]].sum()
    by_category = by_category[by_category.sum(axis=1) > 0].sort_values("new_order_value", ascending=False)
    fig = go.Figure([
        horizontal_bars(by_category.index, by_category["order_value"], by_category["order_value"].map(money), NEUTRAL, name="Today"),
        horizontal_bars(by_category.index, by_category["new_order_value"], by_category["new_order_value"].map(money), PRIMARY, name="Scenario"),
    ])
    finish_bars(fig, len(by_category), series=2).update_layout(barmode="group", bargap=0.3, legend_traceorder="normal")
    chart(fig, "Order spend by category")

    section("Orders that change")
    if changed.empty:
        st.info("This is the current plan. Move a slider to see what changes.", icon=":material/tune:")
        return
    table(changed, {
        "name": "Product", "status": "Status today", "new_status": "Status in scenario",
        "recommended_order": Number("Order today", format="%d"), "new_recommended_order": Number("Order in scenario", format="%d"),
        "order_change": Number("Change", format="%+d"), "new_order_value": Number("Order value in scenario", format="$%,.0f"),
        "new_reorder_point": Number("Reorder point in scenario", format="%.0f"),
    }, key="whatif_table", download="what_if.csv", height=420)


# =============================================================================================
# Decisions
# =============================================================================================

def _queue(kind: str) -> pd.DataFrame:
    """Open recommendations: id, name, quantity, value and the facts to store with a decision."""
    if kind == "reorder":
        return data.reorder_queue()
    df = data.output("segmentation", "customer_segments.csv")
    df = df[df["churn_risk"] >= AT_RISK].sort_values("lifetime_value", ascending=False)
    return pd.DataFrame({"id": df["customerid"], "name": "Customer " + df["customerid"].astype(str), "value": df["lifetime_value"],
                         "customer_type": df["customer_type"].replace("Store", "Reseller"), "segment": df["segment"],
                         "churn_risk": df["churn_risk"], "recency_days": df["recency_days"]}).reset_index(drop=True)


def _save(kind: str, action: str, rows: list[dict], who: str, note: str) -> None:
    from database import decisions as log
    finished = data.results_time()
    try:
        count = log.record(kind, action, rows, who, note, finished.to_pydatetime() if finished is not None else None)
    except ValueError as exc:
        st.error(f"Not saved: {exc}.", icon=":material/error:")
        return
    except log.DecisionsUnavailable:
        st.error("Not saved: the database could not be reached. Check that PostgreSQL is running and try again.",
                 icon=":material/cloud_off:")
        return
    data.decisions.clear()
    st.session_state["_saved"] = f"{count} decision(s) saved." if action != "withdrawn" else f"{count} decision(s) undone."
    st.rerun()


def _basis(row: pd.Series) -> dict:
    """The recommendation as shown, stored with the decision for later review."""
    return {k: (v.item() if hasattr(v, "item") else v) for k, v in row.drop(["id", "name"]).items() if pd.notna(v)}


@guarded
def decisions():
    kind = profiles.PROFILES[profiles.current()].decides
    if kind is None:
        page_header("Decisions", "Every decision recorded in the dashboard")
        found = data.decisions(None)
        if found is None:
            _database_missing()
        else:
            _history(found[1])
        return
    reorder = kind == "reorder"
    page_header("Reorder decisions" if reorder else "Customer follow-up",
                "Approve, defer or reject each recommended order" if reorder else "Flag customers at risk for a retention follow-up")
    st.caption("A decision is a record for your team. " + ("It does not place an order." if reorder else "It does not contact the customer."))
    if "_saved" in st.session_state:
        # a toast, not a message in the page: it must not shift the panels below while they are in use
        st.toast(st.session_state.pop("_saved"), icon=":material/check_circle:")

    found = data.decisions(kind)
    standing = found[0] if found else pd.DataFrame(columns=["itemid", "action", "decidedby", "decidedat", "resultsat", "quantity", "itemname"])
    queue = impact.with_state(_queue(kind), standing, data.results_time())
    waiting, confirm = queue[queue["state"] == impact.OPEN], queue[queue["state"] == impact.CONFIRM]

    if found is None:
        _database_missing()
    else:
        if reorder:
            decision_impact("finance")
        else:
            kpis([{"label": "Waiting", "value": number(len(waiting)), "note": f"{money(waiting['value'].sum())} past revenue",
                   "state": "warning" if len(waiting) else "good"},
                  {"label": "Flagged", "value": number((queue["state"] == "flagged").sum()), "note": "For follow-up"},
                  {"label": "To confirm", "value": number(len(confirm)), "note": "Flagged on earlier results",
                   **({"state": "warning"} if len(confirm) else {})}])
        _decision_form(kind, queue, waiting)

    section("Recommended orders" if reorder else "Customers at risk")
    show = st.radio("Show", ["Waiting", "To confirm", "Decided", "All"], horizontal=True, key=f"{kind}_show",
                    help="To confirm: decided on the results of another pipeline run. Decide again to confirm or change it.")
    view = {"Waiting": waiting, "To confirm": confirm, "All": queue,
            "Decided": queue[~queue["state"].isin([impact.OPEN, impact.CONFIRM])]}[show]
    columns = ({"name": "Product", "priority": "Priority", "status": "Status", "quantity": Number("Order quantity", format="%d"),
                "value": Number("Order value", format="$%,.0f"), "current_stock": Number("In stock", format="%.0f"),
                "lead_time_days": Number("Lead time (days)", format="%.0f")} if reorder else
               {"id": Number("Customer ID", format="%d"), "customer_type": "Type", "value": Number("Past revenue", format="$%,.0f"),
                "churn_risk": Number("Risk score", format="%.3f"), "recency_days": Number("Days since last order", format="%d"),
                "segment": "Segment"})
    if view.empty:
        st.info("Nothing here right now." if show != "Waiting" else "Everything has a decision.", icon=":material/task_alt:")
    else:
        label = view["decision"].map(ACTION_LABEL).fillna("Waiting") + (view["state"] == impact.CONFIRM).map({True: ", earlier results", False: ""})
        table(view.assign(decision=label, decided_by=view["decided_by"].astype(object).fillna("–")),
              {**columns, "decision": "Decision", "decided_by": "By"}, key=f"{kind}_queue", download=f"{kind}_queue.csv", height=380)
    if found is not None:
        _undo(kind, standing)
        _history(found[1])


def _database_missing() -> None:
    st.warning("**Decisions can't be saved or loaded right now.** They are stored in PostgreSQL, which is not reachable. "
               "Start the database and check `.env`; this page tries again within 30 seconds.", icon=":material/cloud_off:")


def _decision_form(kind: str, queue: pd.DataFrame, waiting: pd.DataFrame) -> None:
    from database.decisions import ACTIONS
    names = queue.set_index("id")["name"]
    options = [*waiting["id"], *queue.loc[queue["state"] == impact.CONFIRM, "id"],
               *queue.loc[~queue["state"].isin([impact.OPEN, impact.CONFIRM]), "id"]]
    reorder = kind == "reorder"
    if not options:
        return
    section("Record a decision")
    chosen = st.multiselect("Products" if reorder else "Customers", options, key=f"{kind}_items", placeholder="Choose one or more",
                            format_func=lambda i: f"{names[i]} ({i})" if reorder else names[i])
    rows = queue[queue["id"].isin(chosen)]
    unit = ("product", "products") if reorder else ("customer", "customers")
    if len(rows):
        st.markdown(markdown_text(f"**{len(rows)} {unit[len(rows) != 1]} selected**, {money(rows['value'].sum())} "
                                  + ("order value." if reorder else "past revenue.")))
    with st.form(f"{kind}_form"):
        a, b, c = st.columns([2, 1, 1])
        action = a.radio("Decision", ACTIONS[kind], format_func=str.capitalize, horizontal=True, key=f"{kind}_action")
        quantity = None
        if reorder:
            one = len(rows) == 1
            quantity = b.number_input("Quantity", min_value=1, step=1, value=int(rows["quantity"].iloc[0]) if one else None,
                                      disabled=not one, placeholder="As recommended", key=f"reorder_quantity_{chosen[0] if one else 'many'}",
                                      help="Can be changed when one product is selected. Used for approved orders only.")
        who = c.text_input("Your name", value=st.session_state.get("_who", ""), max_chars=100, key=f"{kind}_who")
        note = st.text_input("Note (optional)", max_chars=500, key=f"{kind}_note")
        sure = len(rows) <= BULK or st.checkbox(f"Yes, decide all {len(rows)} {unit[1]} at once", key=f"{kind}_bulk_{len(rows)}")
        if st.form_submit_button("Save decision", type="primary", icon=":material/save:"):
            if not sure:
                st.error(f"Not saved: confirm that you want to decide {len(rows)} {unit[1]} at once.", icon=":material/error:")
                return
            st.session_state["_who"] = who.strip()
            items = [{"id": r["id"], "name": r["name"], "basis": _basis(r.drop(["decision", "decided_by", "approved_quantity", "current_run", "state"])),
                      "quantity": quantity if quantity is not None and len(rows) == 1 else r.get("quantity")}
                     for _, r in rows.iterrows()]
            _save(kind, action, items, who, note)


def _undo(kind: str, standing: pd.DataFrame) -> None:
    if standing.empty:
        return
    with st.expander("Undo a decision"):
        labels = standing.set_index("itemid")
        chosen = st.multiselect("Decisions to undo", labels.index, key=f"{kind}_undo", placeholder="Choose one or more",
                                format_func=lambda i: f"{labels.loc[i, 'itemname']}: {labels.loc[i, 'action']} by {labels.loc[i, 'decidedby']}")
        who = st.text_input("Your name", value=st.session_state.get("_who", ""), max_chars=100, key=f"{kind}_undo_who")
        if st.button("Undo selected", key=f"{kind}_undo_button", icon=":material/undo:"):
            st.session_state["_who"] = who.strip()
            _save(kind, "withdrawn", [{"id": i, "name": labels.loc[i, "itemname"]} for i in chosen], who, "")
        st.caption("The item goes back to waiting. The original decision stays in the history.")


def _history(log: pd.DataFrame) -> None:
    section("History", "Every change, newest first. Names are as typed: the dashboard has no sign-in.")
    if log.empty:
        st.info("No decisions recorded yet.", icon=":material/history:")
        return
    finished = data.results_time()
    based_on = pd.to_datetime(log["resultsat"])
    view = log.assign(
        decidedat=pd.to_datetime(log["decidedat"], utc=True).dt.tz_convert(datetime.now().astimezone().tzinfo).dt.tz_localize(None),
        action=log["action"].map(ACTION_LABEL).fillna(log["action"]),
        kind=log["kind"].str.capitalize(),
        based=["Unknown" if pd.isna(t) else "Current results" if finished is not None and t == finished.floor("s") else "Earlier results"
               for t in based_on])
    table(view, {"decidedat": st.column_config.DatetimeColumn("When", format="D MMM YYYY, HH:mm"), "itemname": "Item", "kind": "Type",
                 "action": "Decision", "quantity": Number("Quantity", format="%d"), "decidedby": "By", "note": "Note", "based": "Based on"},
          key="decision_history", download="decision_history.csv")


# =============================================================================================
# Ask the data
# =============================================================================================

@guarded
def ask():
    role = profiles.current()
    assistant = get_assistant()
    page_header("Ask the data", f"Quick answers from the current results, for the {ROLES[role]} view")
    st.caption("Your question is matched to a fixed list of topics and answered from the pipeline's files, not by a language "
               "model. If the match is unclear, you are asked to rephrase. Nothing is saved or sent anywhere.")
    key = f"ask_{role}"
    example = st.selectbox("Examples", assistant.examples(role), index=None, key=f"{key}_example",
                           placeholder="Choose a question that works")
    with st.form(f"{key}_form"):
        typed = st.text_input("Your question", max_chars=300, key=f"{key}_text",
                              placeholder="You can name a product (product 717) or a customer (customer 29562)")
        sent = st.form_submit_button("Ask", type="primary")
    if sent:
        st.session_state[f"{key}_last"] = typed
    elif example and example != st.session_state.get(f"{key}_seen"):
        st.session_state[f"{key}_last"] = example
    st.session_state[f"{key}_seen"] = example
    question = (st.session_state.get(f"{key}_last") or "").strip()
    if not question:
        return
    answer = assistant.answer(question, role)
    with st.container(border=True):
        section(question)
        st.markdown(markdown_text(answer.text))
        if answer.topic and answer.topic != question:
            st.caption(markdown_text(f"Understood as: {answer.topic}"))
        if answer.source:
            st.caption(f"Source: {answer.source}, results from {data.results_finished_at() or 'an unknown date'}")
