"""Tests for POST /checks. Claude is always a fake: no key and no cost."""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from proveit import db, llm, match
from proveit.main import app

client = TestClient(app)


@pytest.fixture
def events(connection, monkeypatch):
    """Let the app use the test's tables, and record when each block of changes ends."""
    log = []

    @contextmanager
    def connect():
        # Like a real connection block: an exception inside it undoes its changes.
        with connection.transaction():
            yield connection
        log.append("saved")

    monkeypatch.setattr(db, "connect", connect)
    return log


@pytest.fixture
def claude(events, monkeypatch):
    """Replace call_llm. It returns `answer`, or raises `error` if one is set."""
    skill = match.Skill(name="Python", importance="must_have", status="shown", quote="Python")
    fake = {"answer": match.Match(skills=[skill]), "error": None}

    def call_llm(**arguments):
        events.append("claude")
        fake["arguments"] = arguments
        if fake["error"]:
            raise fake["error"]
        return fake["answer"]

    monkeypatch.setattr(llm, "call_llm", call_llm)
    return fake


def post(cv_text="I write Python.", ad_text="We need Python."):
    return client.post("/checks", json={"cv_text": cv_text, "ad_text": ad_text})


def rows(connection):
    return connection.execute("SELECT id, status, match FROM sessions").fetchall()


def test_a_check_is_saved_and_returned(connection, claude):
    response = post()

    assert response.status_code == 201
    [(session_id, status, saved)] = rows(connection)
    body = response.json()
    assert body["id"] == str(session_id)
    assert body["skills"] == body["picked"] == saved["skills"]
    assert status == "matched"
    assert claude["arguments"]["session_id"] == session_id


def test_the_row_is_saved_before_claude_is_called(events, claude):
    post()

    assert events == ["saved", "claude", "saved"]


@pytest.mark.parametrize("field", ["cv_text", "ad_text"])
@pytest.mark.parametrize("text", ["", "  \n\t ", "a" * 15_001, None])
def test_a_bad_text_is_refused_and_nothing_happens(connection, events, claude, field, text):
    body = {"cv_text": "CV", "ad_text": "Ad", field: text}
    if text is None:
        del body[field]

    response = client.post("/checks", json=body)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    assert "input" not in response.json()["detail"][0]
    assert events == []
    assert rows(connection) == []


def test_broken_json_is_refused_without_repeating_it(events):
    response = client.post(
        "/checks",
        content='{"cv_text": "secret\nline"}',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert "secret" not in response.text
    assert events == []


@pytest.mark.parametrize("text", ["a" * 15_000, "  " + "a" * 15_000 + "\n"])
def test_the_longest_text_is_accepted(claude, text):
    assert post(cv_text=text, ad_text=text).status_code == 201


def test_when_claude_fails_the_row_says_so(connection, claude):
    claude["error"] = llm.LLMError("Claude took too long to answer.")

    response = post()

    assert response.status_code == 502
    assert response.json() == {"detail": "Claude took too long to answer."}
    assert [status for _id, status, _match in rows(connection)] == ["failed"]


def test_an_ad_without_skills_gives_empty_lists(claude):
    claude["answer"] = match.Match(skills=[])

    response = post()

    assert response.status_code == 201
    assert response.json()["skills"] == response.json()["picked"] == []
