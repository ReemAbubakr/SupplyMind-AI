"""
Check the PostgreSQL settings in .env.

    python -m scripts.test_connection      # exit code 0 = connected, 1 = failed
"""

import sys

import psycopg2

from config.config import DB_CONFIG
from database.connection import get_connection


def main() -> int:
    # Status marks are not in the default Windows console encoding when output is redirected.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    target = f"{DB_CONFIG['database']} on {DB_CONFIG['host']}:{DB_CONFIG['port']}"
    try:
        conn = get_connection()
    except psycopg2.OperationalError as exc:
        print(f"❌ Could not connect to {target}\n{exc}\nCheck the DB_* values in .env (see .env.example).")
        return 1
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT version();")
            print(f"✅ Connected to {target}\n{cursor.fetchone()[0]}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
