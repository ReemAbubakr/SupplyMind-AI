"""The smoke test must fail loudly and must never write to a normal database."""

import json

from scripts import smoke_test


def answers(monkeypatch, health="ok", broken=""):
    def get(url):
        if broken and broken in url:
            return 500, "broken"
        if "_stcore" in url:
            return 200, "ok"
        if url.endswith("/health"):
            return 200, json.dumps({"status": health, "results_updated": "2026-01-01T00:00:00"})
        return (404, "{}") if "999999999" in url else (200, json.dumps({"alerts": []}))
    monkeypatch.setattr(smoke_test, "get", get)


def test_passes_only_when_everything_answers(monkeypatch):
    answers(monkeypatch)
    assert smoke_test.check_services("http://api", "http://dashboard")
    for broken in ("_stcore", "/health", "alerts", "roles/finance"):
        answers(monkeypatch, broken=broken)
        assert not smoke_test.check_services("http://api", "http://dashboard"), broken
    answers(monkeypatch, health="no results yet")
    assert not smoke_test.check_services("http://api", "http://dashboard")


def test_decision_write_is_refused_outside_the_disposable_stack(monkeypatch):
    from database import decisions
    monkeypatch.delenv(smoke_test.GUARD, raising=False)
    monkeypatch.setattr(decisions, "record", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not write")))
    assert not smoke_test.decision_round_trip()
