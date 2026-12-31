"""Tests for evals.py. No model, no Claude."""

import json
from contextlib import nullcontext
from datetime import UTC, datetime

import pytest

from proveit import evals, llm, tutorials

WHEN = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def test_the_record_has_the_five_keys():
    assert evals.run_record(WHEN, "abc123", {}) == {
        "date": "2026-01-02T03:04:05+00:00",
        "version": "abc123",
        "claude_model": llm.MODEL,
        "embedding_model": tutorials.MODEL,
        "results": {},
    }


def test_the_file_is_made_in_a_missing_folder_and_reads_back(tmp_path):
    record = evals.run_record(WHEN, "abc123", {})

    path = evals.save_record(record, tmp_path / "evals" / "results")

    assert path == tmp_path / "evals" / "results" / "2026-01-02T03-04-05+00-00.json"
    assert json.loads(path.read_text()) == record


def test_the_count_of_an_eval_is_saved(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(evals, "EVALS", {"search": lambda: (16, 20)})
    monkeypatch.setattr(evals, "RESULTS_FOLDER", tmp_path)
    monkeypatch.setattr(evals, "git_version", lambda: "abc123")

    evals.main()

    [path] = tmp_path.iterdir()
    record = json.loads(path.read_text())
    assert record["version"] == "abc123"
    assert record["results"] == {"search": {"right": 16, "total": 20}}
    assert "search: 16 of 20" in capsys.readouterr().out


def mistake(right: str) -> dict:
    return {"text": "Something wrong.", "skill": "Docker", "right": right}


def add_section(connection, title: str) -> None:
    connection.execute(
        "INSERT INTO tutorials (skill, link, position, title, text, embedding, reviewed) "
        "VALUES ('Docker', %s, 0, %s, 'Some text.', %s, true)",
        (f"https://example.com/{title}", title, str([0.0] * 384)),
    )


def use(monkeypatch, connection, mistakes: list[dict]) -> None:
    # nullcontext: the eval's `with` must not close the test connection.
    monkeypatch.setattr(evals.db, "connect", lambda: nullcontext(connection))
    monkeypatch.setattr(evals, "load_mistakes", lambda: mistakes)


def test_only_mistakes_with_the_right_section_among_the_found_ones_count(connection, monkeypatch):
    add_section(connection, "Layers")
    add_section(connection, "Volumes")
    use(monkeypatch, connection, [mistake("Layers"), mistake("Volumes")])

    def find(connection, mistake):
        return [{"skill": "Docker", "title": "Layers"}]

    assert evals.count_right(find) == (1, 2)


def test_a_right_title_that_is_not_in_the_database_stops_the_eval(connection, monkeypatch):
    use(monkeypatch, connection, [mistake("Gone")])

    with pytest.raises(SystemExit, match="Not in the database: Gone"):
        evals.count_right(lambda connection, mistake: [])


def test_there_are_20_mistakes_for_10_skills():
    mistakes = evals.load_mistakes()

    assert len(mistakes) == 20
    assert len({m["skill"] for m in mistakes}) == 10
