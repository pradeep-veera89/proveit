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
