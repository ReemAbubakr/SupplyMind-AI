"""
Check that a running dashboard and API answer correctly.

    python -m scripts.smoke_test                  # against http://localhost:8501 and :8000; reads only
    python -m scripts.smoke_test --disposable     # builds its own Docker stack with its own database, loads the data, runs
                                                  # the pipeline, records and undoes a decision, and deletes the stack again

The first form never writes. The second uses a separate Compose project with its own volumes and ports, so it cannot touch
your database, your decisions or a stack you already started. Exit code 0 = every check passed, 1 = one failed.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import urllib.error
import urllib.request

PROJECT = "supplymind-smoke"
GUARD = "SMOKE_TEST_DISPOSABLE_DATABASE"


def get(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()
    except OSError as exc:
        return 0, f"no answer: {exc}"


def report(name: str, passed: bool, detail: str = "") -> bool:
    print(f"{'PASS' if passed else 'FAIL'}  {name}" + (f": {detail}" if detail else ""), flush=True)
    return passed


def check_services(api: str, dashboard: str) -> bool:
    ok = report("dashboard answers", get(f"{dashboard}/_stcore/health") == (200, "ok"), dashboard)
    status, body = get(f"{api}/api/v1/health")
    if not report("API answers", status == 200, api if status == 200 else body[:150]):
        return False
    health = json.loads(body)
    if not report("pipeline results are available", health["status"] == "ok", health["results_updated"] or "run the pipeline first"):
        return False
    status, body = get(f"{api}/api/v1/inventory/alerts?severity=Critical")
    alerts = json.loads(body).get("alerts", []) if status == 200 else []
    ok &= report("API lists critical alerts", status == 200, f"{len(alerts)} returned" if status == 200 else body[:150])
    for role in ("planner", "finance", "growth", "mlops"):
        status, body = get(f"{api}/api/v1/roles/{role}/summary")
        ok &= report(f"API summary for {role}", status == 200, "" if status == 200 else body[:150])
    ok &= report("API rejects an unknown product", get(f"{api}/api/v1/forecast/999999999")[0] == 404)
    return ok


def decision_round_trip() -> bool:
    """Runs inside the disposable stack only: record a decision, see its effect, undo it."""
    if os.environ.get(GUARD) != "yes":
        print("Refused: this check writes to the decision log and runs only in the disposable stack.", file=sys.stderr)
        return False
    from dashboard import data
    from database import decisions
    order = data.reorder_queue().iloc[0]
    item, finished = {"id": int(order["id"]), "name": order["name"], "quantity": int(order["quantity"])}, data.results_time()
    before = data.reorder_impact()
    ok = report("decision log starts empty", before is not None and before.count["approved"] == 0)
    decisions.record("reorder", "approved", [item], "Smoke test", results_at=finished.to_pydatetime())
    data.decisions.clear()
    after = data.reorder_impact()
    ok &= report("a decision is counted once", after.count["approved"] == 1 and abs(after.approved_spend - order["value"]) < 0.01,
                 f"{after.approved_spend:,.0f} approved")
    decisions.record("reorder", "withdrawn", [item], "Smoke test", results_at=finished.to_pydatetime())
    data.decisions.clear()
    ok &= report("an undo reopens the order and keeps the history",
                 data.reorder_impact().count["approved"] == 0 and len(decisions.history("reorder")) == 2)
    return ok


def disposable() -> bool:
    env = {**os.environ, "DB_PASSWORD": secrets.token_hex(16), "DASHBOARD_PORT": "18501", "API_PORT": "18000"}

    def compose(*args: str, quiet: bool = False) -> bool:
        print(f"\n> docker compose {' '.join(args)}", flush=True)
        out = subprocess.DEVNULL if quiet else None
        return subprocess.run(["docker", "compose", "-p", PROJECT, *args], env=env, stdout=out).returncode == 0
    try:
        for step in (["config", "--quiet"], ["down", "--volumes"], ["--profile", "setup", "build"], ["run", "--rm", "-T", "load-data"],
                     ["run", "--rm", "-T", "pipeline"], ["up", "-d", "--wait"]):
            if not compose(*step, quiet="pipeline" in step):
                return report(f"docker compose {' '.join(step)}", False)
        ok = check_services("http://localhost:18000", "http://localhost:18501")
        return compose("exec", "-T", "-e", f"{GUARD}=yes", "-e", "STREAMLIT_LOGGER_LEVEL=error", "dashboard",
                       "python", "-W", "ignore", "-m", "scripts.smoke_test", "--decision-round-trip") and ok
    finally:
        compose("down", "--volumes")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--dashboard", default="http://localhost:8501")
    parser.add_argument("--disposable", action="store_true", help="test a separate Docker stack from scratch, then delete it")
    parser.add_argument("--decision-round-trip", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.decision_round_trip:
        passed = decision_round_trip()
    elif args.disposable:
        try:
            passed = disposable()
        except FileNotFoundError:
            print("Docker is not installed or not on the PATH.", file=sys.stderr)
            return 1
    else:
        passed = check_services(args.api, args.dashboard)
    print("\nSmoke test passed." if passed else "\nSmoke test FAILED.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
