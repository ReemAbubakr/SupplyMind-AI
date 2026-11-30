import psycopg2

from config.config import DB_CONFIG


def get_connection():
    """Open a new psycopg2 connection to the AdventureWorks database."""
    return psycopg2.connect(**DB_CONFIG)
