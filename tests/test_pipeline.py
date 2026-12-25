"""Pipeline runner: what happens when the database or an input is missing."""

import json

import psycopg2
import pytest

import run_pipeline


@pytest.fixture
def state(tmp_path, monkeypatch):
    path = tmp_path / "outputs" / "pipeline_state.json"
    monkeypatch.setattr(run_pipeline, "STATE_FILE", path)
    monkeypatch.setattr(run_pipeline, "data_fingerprint", lambda: "new")
    return path


def stages(*names):
    return [s for s in run_pipeline.STAGES if s[0] in names]


def fail_with(monkeypatch, exc):
    def run_stage(module_name):
        if module_name in ("scripts.load_ai_results", "scripts.run_etl", "scripts.process_data"):
            raise exc
    monkeypatch.setattr(run_pipeline, "run_stage", run_stage)


def test_results_are_published_when_only_the_database_write_fails(state, monkeypatch):
    fail_with(monkeypatch, psycopg2.OperationalError("refused"))
    run_pipeline.write_state("old")
    with pytest.raises(SystemExit, match="results are saved"):
        run_pipeline.run_stages(stages("monitor", "load_db"))
    saved = json.loads(state.read_text())
    assert saved["finished_at"] and saved["data_fingerprint"] == "old"     # so --watch tries again


def test_no_results_are_published_when_the_extract_fails(state, monkeypatch):
    fail_with(monkeypatch, psycopg2.OperationalError("refused"))
    with pytest.raises(SystemExit, match="--skip-etl --skip-db-load"):
        run_pipeline.run_stages(stages("etl", "process"))
    assert not state.exists()


def test_missing_input_is_explained(state, monkeypatch):
    fail_with(monkeypatch, FileNotFoundError("No raw CSVs"))
    with pytest.raises(SystemExit, match="missing an input"):
        run_pipeline.run_stages(stages("process"))


def test_a_complete_run_records_the_data_fingerprint(state, monkeypatch):
    monkeypatch.setattr(run_pipeline, "run_stage", lambda module: None)
    run_pipeline.run_stages(stages("process", "load_db"))
    assert json.loads(state.read_text())["data_fingerprint"] == "new"
