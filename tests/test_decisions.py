"""
Decision log. The rules run everywhere; the SQL tests need a scratch PostgreSQL and are skipped without one:

    TEST_DB_HOST=localhost TEST_DB_PORT=5432 TEST_DB_NAME=scratch TEST_DB_USER=... TEST_DB_PASSWORD=... pytest

They create and drop the table ai.decision, so never point them at a database with real decisions.
"""

import os

import psycopg2
import pytest

from database import decisions

ITEM = {"id": 717, "name": "Frame", "quantity": 37, "basis": {"recommended_order": 37}}


@pytest.mark.parametrize("change, message", [
    ({"kind": "purchase"}, "unknown kind"),
    ({"action": "flagged"}, "not possible"),
    ({"decided_by": "  "}, "name is required"),
    ({"items": []}, "at least one"),
    ({"items": [{**ITEM, "quantity": 0}]}, "quantity above zero"),
    ({"note": "x" * 501}, "too long"),
])
def test_invalid_decisions_never_reach_the_database(monkeypatch, change, message):
    monkeypatch.setattr(decisions, "get_connection", lambda: pytest.fail("must not connect"))
    call = {"kind": "reorder", "action": "approved", "items": [ITEM], "decided_by": "Reem"} | change
    with pytest.raises(ValueError, match=message):
        decisions.record(**call)


def test_connection_details_stay_out_of_the_error(monkeypatch):
    def refuse():
        raise psycopg2.OperationalError("password authentication failed for user secret")
    monkeypatch.setattr(decisions, "get_connection", refuse)
    with pytest.raises(decisions.DecisionsUnavailable) as error:
        decisions.current("reorder")
    assert "secret" not in str(error.value)


@pytest.fixture
def database(monkeypatch):
    if not os.getenv("TEST_DB_NAME"):
        pytest.skip("no scratch database (TEST_DB_NAME)")
    settings = {"host": os.getenv("TEST_DB_HOST", "localhost"), "port": os.getenv("TEST_DB_PORT", "5432"),
                "dbname": os.environ["TEST_DB_NAME"], "user": os.getenv("TEST_DB_USER", "postgres"),
                "password": os.getenv("TEST_DB_PASSWORD", "")}

    def connect():
        return psycopg2.connect(**settings)

    def drop():
        conn = connect()
        with conn, conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS ai.decision")
        conn.close()
    monkeypatch.setattr(decisions, "get_connection", connect)
    drop()
    yield connect
    drop()


def test_nothing_decided_yet_is_an_empty_table(database):
    assert decisions.current("reorder").empty and decisions.history().empty


def test_the_latest_decision_counts_and_the_history_is_kept(database):
    decisions.record("reorder", "deferred", [ITEM], "Reem", "wait for budget")
    decisions.record("reorder", "approved", [ITEM, {**ITEM, "id": 718, "quantity": 5}], "Reem")
    now = decisions.current("reorder").set_index("itemid")
    assert now.loc[717, "action"] == "approved" and now.loc[718, "quantity"] == 5
    assert now.loc[717, "basis"] == {"recommended_order": 37} and now.loc[717, "decidedat"] is not None
    decisions.record("reorder", decisions.UNDO, [ITEM], "Omar")
    assert decisions.current("reorder")["itemid"].tolist() == [718]
    assert decisions.history("reorder").query("itemid == 717")["action"].tolist() == ["withdrawn", "approved", "deferred"]
    assert decisions.current("retention").empty


def test_a_failed_write_saves_nothing(database):
    with pytest.raises(decisions.DecisionsUnavailable):
        decisions.record("reorder", "approved", [ITEM, {**ITEM, "id": 2**40}], "Reem")     # id out of range
    assert decisions.history().empty


def test_a_pipeline_load_does_not_delete_decisions(database):
    """The loader truncates its own tables with CASCADE; decisions are not linked to them."""
    from config.config import SQL_DIR
    from scripts.load_ai_results import AI_TABLES
    assert "decision" not in AI_TABLES
    decisions.record("retention", "flagged", [{"id": 29562, "name": "Customer 29562"}], "Reem")
    conn = database()
    with conn, conn.cursor() as cur:
        cur.execute((SQL_DIR / "ai_schema.sql").read_text())
        cur.execute(f"TRUNCATE {', '.join('ai.' + t for t in AI_TABLES)} RESTART IDENTITY CASCADE")
    conn.close()
    assert len(decisions.current("retention")) == 1
