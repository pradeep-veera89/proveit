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


def skills(prefix, count, status, importance="must_have"):
    return [
        match.Skill(name=f"{prefix}{n}", importance=importance, status=status, quote="")
        for n in range(1, count + 1)
    ]


def picked_names(all_skills):
    return [skill.name for skill in match.pick_skills(match.Match(skills=all_skills))]


@pytest.mark.parametrize("status", ["shown", "partly", "missing"])
def test_pick_skills_takes_five_must_haves_first_from_one_group(status):
    optional = skills("nice", 2, status, "nice_to_have")

    names = picked_names(optional + skills("must", 6, status))

    assert names == ["must1", "must2", "must3", "must4", "must5"]


def test_pick_skills_keeps_two_missing_even_when_they_are_optional():
    claimed = skills("shown", 3, "shown") + skills("partly", 2, "partly")
    missing = skills("missing", 3, "missing", "nice_to_have")

    names = picked_names(claimed + missing)

    assert names == ["shown1", "shown2", "shown3", "missing1", "missing2"]


def test_pick_skills_keeps_two_claimed_even_when_they_are_optional():
    missing = skills("missing", 5, "missing")
    claimed = skills("partly", 3, "partly", "nice_to_have")

    names = picked_names(claimed + missing)

    assert names == ["missing1", "missing2", "missing3", "partly1", "partly2"]


def test_pick_skills_takes_the_only_missing_skill():
    gap = skills("gap", 1, "missing", "nice_to_have")

    names = picked_names(skills("shown", 6, "shown") + gap)

    assert names == ["shown1", "shown2", "shown3", "shown4", "gap1"]


def test_pick_skills_takes_all_of_a_short_list_and_does_not_change_it():
    optional = skills("nice", 1, "shown", "nice_to_have")
    given = match.Match(skills=optional + skills("must", 1, "missing"))
    before = given.model_copy(deep=True)

    assert [skill.name for skill in match.pick_skills(given)] == ["must1", "nice1"]
    assert given == before


def test_pick_skills_with_no_skills():
    assert picked_names([]) == []


def test_pick_skills_never_takes_more_than_five_when_a_skill_is_listed_twice():
    repeated = skills("twice", 1, "shown")

    assert len(picked_names(skills("shown", 4, "shown") + repeated + repeated)) == 5
