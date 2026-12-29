"""Tests for evals.py. No database, no model, no Claude."""

import json
from datetime import UTC, datetime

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
