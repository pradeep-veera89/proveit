from collections.abc import Iterator

import psycopg
import pytest

from proveit import db


@pytest.fixture
def connection() -> Iterator[psycopg.Connection]:
    """A connection with new, empty tables. Everything is undone after the test."""
    try:
        conn = db.connect()
    except (KeyError, psycopg.OperationalError) as error:
        pytest.fail(f"The tests need the database, see README.md. Reason: {error!r}")

    # A separate schema (a folder for tables) keeps the tests away from your own data.
    conn.execute("CREATE SCHEMA proveit_test")
    conn.execute("SET search_path TO proveit_test, public")
    db.create_tables(conn)
    yield conn
    conn.rollback()
    conn.close()
