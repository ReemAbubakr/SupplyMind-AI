"""Decision impact: every recommendation counted once, and nothing old presented as current."""

import pandas as pd
import pytest

from dashboard.impact import reorder_impact

NOW, EARLIER = pd.Timestamp("2026-12-20 10:00"), pd.Timestamp("2026-12-01 10:00")


@pytest.fixture
def queue():
    return pd.DataFrame({"id": [1, 2, 3, 4], "quantity": [10, 20, 30, 40], "value": [100.0, 400.0, 900.0, 1600.0],
                         "priority": ["High", "High", "Medium", "High"]})


def log(*rows):
    """(item, action, quantity, results time), one standing decision per item as database.decisions.current returns them."""
    return pd.DataFrame([dict(itemid=i, action=a, quantity=q, resultsat=t, decidedby="Reem") for i, a, q, t in rows],
                        columns=["itemid", "action", "quantity", "resultsat", "decidedby"])


def test_without_decisions_everything_is_open(queue):
    result = reorder_impact(queue, log(), NOW)
    assert result.count["open"] == 4 and result.value["open"] == result.recommended == 3000
    assert (result.approved_spend, result.high_open_count, result.high_open_value) == (0, 3, 2100)


def test_each_state_is_counted_once_and_adds_up(queue):
    result = reorder_impact(queue, log((1, "approved", 10, NOW), (2, "deferred", 20, NOW), (3, "rejected", 30, NOW)), NOW)
    assert result.count == {"approved": 1, "deferred": 1, "rejected": 1, "confirm": 0, "open": 1}
    assert sum(result.count.values()) == len(queue) and sum(result.value.values()) == result.recommended
    assert result.high_open_value == 2000                       # deferring does not remove the exposure


def test_approved_spend_uses_the_approved_quantity(queue):
    result = reorder_impact(queue, log((1, "approved", 4, NOW), (2, "approved", None, NOW)), NOW)
    assert result.approved_spend == 40 + 400 and result.value["approved"] == 500


@pytest.mark.parametrize("decided_on", [EARLIER, None, pd.NaT])
def test_decisions_on_other_or_unknown_results_are_kept_apart(queue, decided_on):
    result = reorder_impact(queue, log((1, "approved", 10, decided_on)), NOW)
    assert result.approved_spend == 0 and result.count["approved"] == 0
    assert result.count["confirm"] == 1 and result.value["confirm"] == 100
    assert result.high_open_count == 3                          # still exposed until it is confirmed


def test_nothing_is_current_when_the_run_time_is_unknown(queue):
    assert reorder_impact(queue, log((1, "approved", 10, NOW)), None).count["confirm"] == 1


def test_products_no_longer_recommended_have_no_value(queue):
    result = reorder_impact(queue, log((99, "approved", 5, NOW)), NOW)
    assert result.no_longer_recommended == 1 and result.approved_spend == 0 and result.count["approved"] == 0


def test_no_recommendations_at_all(queue):
    result = reorder_impact(queue.iloc[:0], log((1, "approved", 1, NOW)), NOW)
    assert result.recommended == 0 and result.approved_spend == 0 and result.high_open_value == 0
