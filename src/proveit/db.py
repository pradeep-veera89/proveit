import os
from pathlib import Path

import psycopg

SCHEMA = Path(__file__).with_name("schema.sql")


def connect() -> psycopg.Connection:
    """Open a connection. Use it with `with`, which saves the changes and closes it."""
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=3)


def create_tables(connection: psycopg.Connection) -> None:
    connection.execute(SCHEMA.read_text())
