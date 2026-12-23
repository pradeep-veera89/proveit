"""Tests for match.py. call_llm is always a fake here: no key, no database, no cost."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from proveit import llm, match


@pytest.fixture
def claude(monkeypatch):
    """Replace call_llm. It records its arguments and returns `answer`."""
    fake = {"answer": match.Match(skills=[])}

    def call_llm(**arguments):
        fake["arguments"] = arguments
        return fake["answer"]

    monkeypatch.setattr(llm, "call_llm", call_llm)
    return fake


def test_cv_and_ad_are_in_the_prompt_inside_their_tags(claude):
    match.match_skills("my cv text", "my ad text")

    # Without the indentation, the test does not depend on how the prompt is laid out.
    lines = [line.strip() for line in claude["arguments"]["prompt"].splitlines()]
    prompt = "\n".join(lines)

    assert "<cv>\nmy cv text\n</cv>" in prompt
    assert "<ad>\nmy ad text\n</ad>" in prompt


def test_arguments_are_passed_on_and_the_result_comes_back(claude):
    session_id = UUID("12345678-1234-5678-1234-567812345678")
    match_skills_return = match.match_skills("cv text", "ad text", session_id=session_id)

    assert claude["arguments"]["step_name"] == "match"
    assert claude["arguments"]["output_type"] == match.Match
    assert claude["arguments"]["session_id"] == session_id
    assert claude["answer"] is match_skills_return


def test_unknown_importance_is_rejected():
    with pytest.raises(ValidationError, match="importance"):
        match.Skill(name="Docker", importance="optional", status="shown", quote="")


def test_unknown_status_is_rejected():
    with pytest.raises(ValidationError, match="status"):
        match.Skill(name="Docker", importance="must_have", status="maybe", quote="")


CV = """- Built REST APIs in Python with FastAPI.
- Packaged the services with Docker and ran them
  on two Linux servers."""


@pytest.mark.parametrize(
    ("quote", "found"),
    [
        ("in Python with FastAPI", True),
        ("ran them on two Linux servers", True),  # line break in the CV
        ("IN PYTHON WITH FASTAPI", True),
        ("Deployed services with Kubernetes", False),
        ("Packaged services with Docker", False),  # one word left out
        ("", False),
        ("   ", False),
    ],
)
def test_quote_check(quote, found):
    assert match.quote_check(quote, CV) is found


@pytest.mark.parametrize(
    ("status", "quote", "new_status", "new_quote"),
    [
        ("shown", "with FastAPI", "shown", "with FastAPI"),
        ("partly", "with Docker", "partly", "with Docker"),
        ("shown", "with Kubernetes", "missing", ""),
        ("partly", "", "missing", ""),
        ("missing", "with Docker", "missing", ""),
    ],
)
def test_match_skills_returns_checked_skills(claude, status, quote, new_status, new_quote):
    skill = match.Skill(name="Docker", importance="must_have", status=status, quote=quote)
    claude["answer"] = match.Match(skills=[skill])

    checked = match.match_skills(CV, "ad text").skills[0]

    assert (checked.status, checked.quote) == (new_status, new_quote)
