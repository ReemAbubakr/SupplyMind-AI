"""
Decisions people make on the recommendations, stored in ai.decision.

A decision is a record only: nothing is ordered and nobody is contacted. The table is an append-only log, so
an undo ("withdrawn") is a new row and the history of who decided what, when and on which numbers stays intact.
"""

from __future__ import annotations

import json
from datetime import datetime

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

from config.config import SQL_DIR
from database.connection import get_connection

SCHEMA_FILE = SQL_DIR / "ai_decisions.sql"
ACTIONS = {"reorder": ("approved", "deferred", "rejected"), "retention": ("flagged",)}
UNDO = "withdrawn"
COLUMNS = ["decisionid", "kind", "itemid", "itemname", "action", "quantity", "note", "decidedby", "decidedat",
           "resultsat", "basis"]


class DecisionsUnavailable(RuntimeError):
    """The database cannot be reached or does not accept the write."""


def _run(work):
    """Run `work(cursor)` in one transaction. Database errors never reach the caller with connection details."""
    try:
        conn = get_connection()
    except psycopg2.Error as exc:
        raise DecisionsUnavailable("PostgreSQL is not available") from exc
    try:
        with conn, conn.cursor() as cur:
            return work(cur)
    except psycopg2.Error as exc:
        raise DecisionsUnavailable("PostgreSQL rejected the request") from exc
    finally:
        conn.close()


def record(kind: str, action: str, items: list[dict], decided_by: str, note: str = "",
           results_at: datetime | None = None) -> int:
    """
    Save one decision for each item: {"id", "name", "quantity" (approved reorders only), "basis"}.
    All or nothing. Returns the number of rows written.
    """
    if kind not in ACTIONS:
        raise ValueError(f"unknown kind '{kind}'")
    if action not in (*ACTIONS[kind], UNDO):
        raise ValueError(f"'{action}' is not possible for {kind}")
    decided_by, note = decided_by.strip(), note.strip()
    if not decided_by:
        raise ValueError("a name is required")
    if len(decided_by) > 100 or len(note) > 500:
        raise ValueError("the name (100) or note (500 characters) is too long")
    if not items:
        raise ValueError("select at least one item")
    rows = []
    for item in items:
        quantity = item.get("quantity") if action == "approved" else None
        if action == "approved" and (quantity is None or int(quantity) <= 0):
            raise ValueError("an approved order needs a quantity above zero")
        rows.append((kind, int(item["id"]), str(item.get("name", ""))[:200] or None, action,
                     None if quantity is None else int(quantity), note or None, decided_by, results_at,
                     json.dumps(item.get("basis", {}), default=str)))

    def work(cur):
        cur.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        execute_values(cur, "INSERT INTO ai.decision (kind, itemid, itemname, action, quantity, note, decidedby, "
                            "resultsat, basis) VALUES %s", rows)
        return len(rows)
    return _run(work)


def history(kind: str | None = None, limit: int = 1000) -> pd.DataFrame:
    """Every decision, newest first. An empty table when nothing was decided yet."""
    def work(cur):
        cur.execute("SELECT to_regclass('ai.decision')")
        if cur.fetchone()[0] is None:
            return []
        cur.execute(f"SELECT {', '.join(COLUMNS)} FROM ai.decision WHERE %s::text IS NULL OR kind = %s "
                    "ORDER BY decisionid DESC LIMIT %s", (kind, kind, limit))
        return cur.fetchall()
    return pd.DataFrame(_run(work), columns=COLUMNS)


def current(kind: str) -> pd.DataFrame:
    """The standing decision per item: the latest row, unless it was withdrawn."""
    def work(cur):
        cur.execute("SELECT to_regclass('ai.decision')")
        if cur.fetchone()[0] is None:
            return []
        cur.execute(f"SELECT * FROM (SELECT DISTINCT ON (itemid) {', '.join(COLUMNS)} FROM ai.decision "
                    "WHERE kind = %s ORDER BY itemid, decisionid DESC) latest WHERE action <> %s", (kind, UNDO))
        return cur.fetchall()
    return pd.DataFrame(_run(work), columns=COLUMNS)
