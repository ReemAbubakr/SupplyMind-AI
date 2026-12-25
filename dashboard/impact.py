"""
What the recorded decisions add up to, against the recommendations of the latest pipeline run.

Rules, the same everywhere in the dashboard:
- Every recommendation is in exactly one state. Only its latest decision counts, however often it was changed.
- An undone decision counts as no decision: the item is open again.
- A decision made on another run, or on a run that is not known, is not counted as approved, deferred or rejected.
  It is reported apart as "to confirm", because the recommendation may have changed since.
- A decision about a product that is no longer recommended is counted apart and has no value here.
- Approved spend uses the quantity that was approved. The other figures use the recommended quantity.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

OPEN = "open"
CONFIRM = "confirm"             # decided, but not on the current results
STATES = ("approved", "deferred", "rejected", CONFIRM, OPEN)


def same_run(results_at: pd.Series, finished: pd.Timestamp | None) -> pd.Series:
    """Whether each decision was made on the results shown now. Unknown times are never treated as current."""
    if finished is None:
        return pd.Series(False, index=results_at.index)
    return pd.to_datetime(results_at) == finished.floor("s")


def with_state(queue: pd.DataFrame, standing: pd.DataFrame, finished: pd.Timestamp | None) -> pd.DataFrame:
    """The queue with `decision` (latest action or None), `current_run`, `decided_by`, `approved_quantity` and `state`."""
    latest = standing.drop_duplicates("itemid").set_index("itemid")
    current = same_run(latest["resultsat"], finished)
    queue = queue.copy()
    queue["decision"] = queue["id"].map(latest["action"])
    queue["decided_by"] = queue["id"].map(latest["decidedby"])
    queue["approved_quantity"] = pd.to_numeric(queue["id"].map(latest["quantity"]), errors="coerce")
    queue["current_run"] = queue["id"].isin(current[current].index)
    queue["state"] = queue["decision"].where(queue["current_run"], CONFIRM).where(queue["decision"].notna(), OPEN)
    return queue


@dataclass(frozen=True)
class Impact:
    recommended: float                          # value of all current recommendations
    count: dict[str, int] = field(default_factory=dict)         # state -> items
    value: dict[str, float] = field(default_factory=dict)       # state -> recommended value
    approved_spend: float = 0.0                 # approved quantities at standard cost
    high_open_count: int = 0                    # high priority, neither approved nor rejected on this run
    high_open_value: float = 0.0
    no_longer_recommended: int = 0


def reorder_impact(queue: pd.DataFrame, standing: pd.DataFrame, finished: pd.Timestamp | None) -> Impact:
    """`queue`: id, quantity, value, priority per recommended order. `standing`: the latest decision per item."""
    df = with_state(queue, standing, finished)
    approved = df[df["state"] == "approved"]
    quantity = approved["approved_quantity"].fillna(approved["quantity"])
    exposed = df[(df["priority"] == "High") & ~df["state"].isin(["approved", "rejected"])]
    return Impact(
        recommended=float(df["value"].sum()),
        count={s: int((df["state"] == s).sum()) for s in STATES},
        value={s: float(df.loc[df["state"] == s, "value"].sum()) for s in STATES},
        approved_spend=float((approved["value"] / approved["quantity"] * quantity).sum()),
        high_open_count=len(exposed), high_open_value=float(exposed["value"].sum()),
        no_longer_recommended=int((~standing["itemid"].isin(queue["id"])).sum()))
