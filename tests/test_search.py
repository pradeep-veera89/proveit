from contextlib import nullcontext

import pytest

from proveit import search


def vector(first: float, second: float) -> str:
    """An invented vector that points in a chosen direction."""
    return str([first, second] + [0.0] * 382)


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    """Every searched text gets the same vector, so no model is needed."""
    monkeypatch.setattr(search, "embed", lambda texts: [vector(1, 0)] * len(texts))


def add(
    connection,
    title: str,
    embedding: str,
    reviewed: bool = True,
    *,
    skill: str = "Docker",
    position: int = 0,
    text: str = "Some text.",
) -> None:
    connection.execute(
        "INSERT INTO tutorials (skill, link, position, title, text, embedding, reviewed) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (skill, f"https://example.com/{title}", position, title, text, embedding, reviewed),
    )


def titles(results: list[dict]) -> list[str]:
    return [result["title"] for result in results]


def test_the_closest_section_comes_first(connection):
    add(connection, "far", vector(0, 1))
    add(connection, "same", vector(1, 0))
    add(connection, "near", vector(1, 1))

    assert titles(search.search(connection, "wrong")) == ["same", "near", "far"]


def test_no_more_than_3_sections_come_back(connection):
    add(connection, "opposite", vector(-1, 0))
    add(connection, "far", vector(0, 1))
    add(connection, "same", vector(1, 0))
    add(connection, "near", vector(1, 1))

    assert titles(search.search(connection, "wrong")) == ["same", "near", "far"]


def test_a_section_that_is_not_reviewed_is_never_returned(connection):
    add(connection, "unchecked", vector(1, 0), reviewed=False)
    add(connection, "checked", vector(0, 1))

    assert titles(search.search(connection, "wrong")) == ["checked"]


def test_an_empty_table_gives_an_empty_list(connection):
    assert search.search(connection, "wrong") == []


def test_a_result_has_the_section_and_its_similarity(connection):
    add(connection, "near", vector(1, 1))

    [result] = search.search(connection, "wrong")

    # The cosine of 45 degrees, the angle between (1, 0) and (1, 1).
    assert result.pop("similarity") == pytest.approx(0.7071, abs=0.0001)
    assert result == {
        "skill": "Docker",
        "title": "near",
        "link": "https://example.com/near",
        "text": "Some text.",
    }


def test_the_command_prints_each_result(connection, monkeypatch, capsys):
    add(connection, "same", vector(1, 0))
    # nullcontext: the command's `with` must not close the test connection.
    monkeypatch.setattr(search.db, "connect", lambda: nullcontext(connection))
    monkeypatch.setattr(search.sys, "argv", ["search", "wrong"])

    search.main()

    assert capsys.readouterr().out == "1.00  Docker  same\n      https://example.com/same\n"


def test_the_command_needs_a_text(monkeypatch):
    monkeypatch.setattr(search.sys, "argv", ["search"])

    with pytest.raises(SystemExit, match="Give one text"):
        search.main()


def test_word_search_puts_the_section_with_more_shared_words_first(connection):
    add(connection, "one", vector(1, 0), text="A layer.")
    add(connection, "two", vector(1, 0), text="A cached layer.")
    add(connection, "none", vector(1, 0), text="Something else.")

    # "layers" and "layer" have the same stem.
    assert titles(search.keyword_search(connection, "layers are cached")) == ["two", "one"]


def test_word_search_also_reads_the_title(connection):
    add(connection, "Volumes", vector(1, 0))

    assert titles(search.keyword_search(connection, "a volume")) == ["Volumes"]


def test_word_search_without_a_shared_word_finds_nothing(connection):
    add(connection, "one", vector(1, 0))

    assert search.keyword_search(connection, "xylophone zebra") == []


def test_word_search_gives_no_more_than_3_sections_that_are_reviewed(connection):
    add(connection, "unchecked", vector(1, 0), reviewed=False, text="A layer.")
    for title in ["a", "b", "c", "d"]:
        add(connection, title, vector(1, 0), text="A layer.")

    assert titles(search.keyword_search(connection, "layer")) == ["a", "b", "c"]


def test_the_list_is_the_first_3_reviewed_sections_of_the_skill_in_page_order(connection):
    add(connection, "fourth", vector(1, 0), position=4)
    add(connection, "second", vector(1, 0), position=2)
    add(connection, "unchecked", vector(1, 0), reviewed=False, position=0)
    add(connection, "other", vector(1, 0), skill="Git", position=0)
    add(connection, "first", vector(1, 0), position=1)
    add(connection, "third", vector(1, 0), position=3)

    assert titles(search.list_by_skill(connection, "Docker")) == ["first", "second", "third"]
