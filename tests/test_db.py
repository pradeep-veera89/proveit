import psycopg
import pytest

from proveit import db


def add_session(connection):
    row = connection.execute(
        "INSERT INTO sessions (cv_text, ad_text, status) VALUES ('CV', 'Ad', 'new') RETURNING id"
    ).fetchone()
    return row[0]


def count(connection, table):
    return connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_schema_can_run_twice_and_creates_all_tables(connection):
    db.create_tables(connection)  # the fixture already ran it once

    rows = connection.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'proveit_test'")
    assert {row[0] for row in rows} == {"sessions", "questions", "tutorials", "llm_calls"}


def test_deleting_a_session_deletes_its_questions_and_llm_calls(connection):
    session_id = add_session(connection)
    connection.execute(
        "INSERT INTO questions (session_id, skill, type, question) "
        "VALUES (%s, 'Docker', 'knowledge', 'What is an image?')",
        [session_id],
    )
    connection.execute(
        "INSERT INTO llm_calls (session_id, step, model, status) "
        "VALUES (%s, 'match', 'fake-model', 'ok')",
        [session_id],
    )
    assert count(connection, "questions") == 1
    assert count(connection, "llm_calls") == 1

    connection.execute("DELETE FROM sessions WHERE id = %s", [session_id])

    assert count(connection, "questions") == 0
    assert count(connection, "llm_calls") == 0


def test_vector_search_finds_the_nearest_tutorial(connection):
    # Invented embeddings that point in two different directions.
    docker = str([1.0, 0.0] + [0.0] * 382)
    python = str([0.0, 1.0] + [0.0] * 382)
    for title, embedding in [("Docker images", docker), ("Python lists", python)]:
        connection.execute(
            "INSERT INTO tutorials (skill, title, link, position, text, embedding) "
            "VALUES ('any', %s, %s, 0, 'text', %s)",
            [title, f"https://example.com/{title}", embedding],
        )

    almost_docker = str([0.9, 0.1] + [0.0] * 382)
    row = connection.execute(
        "SELECT title FROM tutorials ORDER BY embedding <=> %s::vector LIMIT 1", [almost_docker]
    ).fetchone()

    assert row[0] == "Docker images"


def test_a_skill_cannot_have_the_same_section_twice(connection):
    def add_tutorial(skill, link, position):
        connection.execute(
            "INSERT INTO tutorials (skill, title, link, position, text, embedding) "
            "VALUES (%s, 'title', %s, %s, 'text', %s)",
            [skill, link, position, str([1.0] * 384)],
        )

    add_tutorial("Docker", "https://example.com/a", 0)
    add_tutorial("Docker", "https://example.com/a", 1)  # same page, next section
    add_tutorial("Docker", "https://example.com/b", 0)  # same skill, other link
    add_tutorial("Python", "https://example.com/a", 0)  # same link, other skill

    with pytest.raises(psycopg.errors.UniqueViolation):
        add_tutorial("Docker", "https://example.com/a", 0)
