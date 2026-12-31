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


def keyword_search(connection: psycopg.Connection, text: str) -> list[dict]:
    """Sections that share words with the text, best first."""
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            # plainto_tsquery wants every word ("&"). A whole sentence rarely matches
            # like that, so any word ("|") is enough.
            """
            WITH asked AS (
                SELECT replace(plainto_tsquery('english', %s)::text, '&', '|')::tsquery AS words
            )
            SELECT skill, title, link, text,
                ts_rank(to_tsvector('english', title || ' ' || text), words) AS score
            FROM tutorials, asked
            WHERE reviewed AND to_tsvector('english', title || ' ' || text) @@ words
            ORDER BY score DESC, id
            LIMIT 3
            """,
            (text,),
        )
        return cursor.fetchall()


def list_by_skill(connection: psycopg.Connection, skill: str) -> list[dict]:
    """The first sections of this skill's page, in page order. No search at all."""
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT skill, title, link, text
            FROM tutorials
            WHERE reviewed AND skill = %s
            ORDER BY position, id
            LIMIT 3
            """,
            (skill,),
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
