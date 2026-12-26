"""Tests for explain.py. search and call_llm are fakes: no model, no key, no cost."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from proveit import explain, llm


def section(title: str, link: str, similarity: float = 0.9) -> dict:
    return {
        "title": title,
        "link": f"https://example.com/{link}",
        "text": f"About {title}.",
        "similarity": similarity,
    }


SECTIONS = [section("Layers", "docker"), section("Caching", "docker"), section("Pods", "pods")]


@pytest.fixture
def fake(monkeypatch):
    """Replaces the search and Claude. Set `sections` and `answer` before the call."""
    state = SimpleNamespace(sections=SECTIONS, answer=None, prompts=[])

    def call_llm(**arguments):
        state.prompts.append(arguments["prompt"])
        if isinstance(state.answer, Exception):
            raise state.answer
        return state.answer

    monkeypatch.setattr(explain, "search", lambda connection, text: state.sections)
    monkeypatch.setattr(llm, "call_llm", call_llm)
    return state


def claude_says(text: str, sources: list[int]) -> explain.ClaudeExplanation:
    return explain.ClaudeExplanation(explanation=text, sources=sources)


def test_sections_are_numbered_from_1_in_order():
    assert explain.number_sections(SECTIONS[:2]) == (
        '<section number="1">\nLayers\nAbout Layers.\n</section>\n'
        '<section number="2">\nCaching\nAbout Caching.\n</section>'
    )


@pytest.mark.parametrize(
    ("numbers", "links"),
    [
        ([3, 1], ["pods", "docker"]),
        ([1, 2], ["docker"]),  # two sections of one page
        ([3, 3], ["pods"]),
        ([0, -1, 4], []),  # no such sections
        ([], []),
    ],
)
def test_links_for(numbers, links):
    expected = [f"https://example.com/{link}" for link in links]

    assert explain.links_for(numbers, SECTIONS) == expected


def test_the_mistake_and_the_sections_are_in_the_prompt_without_links(fake):
    fake.answer = claude_says("Right.", [1])

    explain.explain(None, "my mistake")

    [prompt] = fake.prompts
    lines = [line.strip() for line in prompt.splitlines()]
    assert "<mistake>\nmy mistake\n</mistake>" in "\n".join(lines)
    assert explain.number_sections(SECTIONS) in prompt
    assert "example.com" not in prompt


def test_the_result_has_the_explanation_and_links_from_the_sections(fake):
    fake.answer = claude_says("An image does not change.", [1])

    assert explain.explain(None, "mistake") == explain.Explanation(
        text="An image does not change.", links=["https://example.com/docker"]
    )


@pytest.mark.parametrize(
    ("written", "shown"),
    [
        ("See https://invented.example/page.", "See [link removed]."),
        ("See HTTP://invented.example, then stop.", "See [link removed], then stop."),
        ("(www.invented.example/a?b=1)", "([link removed])"),
        ("[the docs](https://invented.example)", "[the docs]([link removed])"),
    ],
)
def test_a_link_written_by_claude_never_appears(fake, written, shown):
    fake.answer = claude_says(written, [1])

    assert explain.explain(None, "mistake").text == shown


def test_nothing_found_means_no_call_to_claude(fake):
    fake.sections = []

    assert explain.explain(None, "mistake") is None
    assert fake.prompts == []


def test_close_enough_keeps_the_minimum_and_above_in_order():
    sections = [section("a", "a", 0.9), section("b", "b", 0.4), section("c", "c", 0.5)]

    assert explain.close_enough(sections, 0.5) == [sections[0], sections[2]]
    assert explain.close_enough(sections, 0.95) == []
    assert explain.close_enough([], 0.5) == []


def test_only_poor_matches_means_no_call_to_claude(fake):
    fake.sections = [section("Layers", "docker", explain.MIN_SIMILARITY - 0.01)]

    assert explain.explain(None, "mistake") is None
    assert fake.prompts == []


def test_a_poor_match_is_left_out_and_the_rest_are_numbered_again(fake):
    fake.sections = [section("Far", "far", 0.1), section("Pods", "pods")]
    fake.answer = claude_says("Right.", [1])

    result = explain.explain(None, "mistake")

    assert result.links == ["https://example.com/pods"]
    assert "Far" not in fake.prompts[0]


@pytest.mark.parametrize("sources", [[], [7]])
def test_no_usable_source_means_no_tutorial_found(fake, sources):
    fake.answer = claude_says("Something from memory.", sources)

    assert explain.explain(None, "mistake") is None


@pytest.fixture
def command(monkeypatch, fake):
    """Runs the command without a database."""
    monkeypatch.setattr(explain.db, "connect", lambda: nullcontext())
    monkeypatch.setattr(explain.sys, "argv", ["explain", "mistake"])
    return fake


def test_the_command_prints_the_explanation_and_links(command, capsys):
    command.answer = claude_says("Right.", [3])

    explain.main()

    assert capsys.readouterr().out == "Right.\nhttps://example.com/pods\n"


def test_the_command_says_when_no_tutorial_is_found(command, capsys):
    command.sections = []

    explain.main()

    assert capsys.readouterr().out == "No tutorial found.\n"


def test_the_command_shows_why_claude_failed(command):
    command.answer = llm.LLMError("Claude took too long to answer.")

    with pytest.raises(SystemExit, match="too long"):
        explain.main()


def test_the_command_needs_a_text(monkeypatch):
    monkeypatch.setattr(explain.sys, "argv", ["explain"])

    with pytest.raises(SystemExit, match="Give one text"):
        explain.main()
