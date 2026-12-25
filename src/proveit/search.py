"""
Finds the tutorial sections closest to a text, such as a wrong answer.

Try it with: uv run --env-file .env python -m proveit.search "your wrong answer"
"""

import sys

import psycopg
from psycopg.rows import dict_row

from proveit import db
from proveit.tutorials import embed


def search(connection: psycopg.Connection, text: str) -> list[dict]:
    """Returns up to 3 reviewed tutorial sections, closest to the text first."""
    vector = embed([text])[0]
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT skill, title, link, text, 1 - (embedding <=> %s) AS similarity
            FROM tutorials
            WHERE reviewed
            ORDER BY similarity DESC
            LIMIT 3
            """,
            (vector,),
        )
        return cursor.fetchall()


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit('Give one text in quotes: python -m proveit.search "your wrong answer"')

    with db.connect() as connection:
        results = search(connection, sys.argv[1])

    if not results:
        print("Nothing found. Load the tutorials first, see README.md.")
    for result in results:
        print(f"{result['similarity']:.2f}  {result['skill']}  {result['title']}")
        print(f"      {result['link']}")


if __name__ == "__main__":
    main()
