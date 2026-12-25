import psycopg
import pytest

from proveit import tutorials

DOCKER = {"skill": "Docker", "link": "https://example.com/docker"}
PYTHON = {"skill": "Python", "link": "https://example.com/python"}

PAGE = """# Images

An image is a template.

## Layers

Each step adds a layer."""


@pytest.fixture
def pages(monkeypatch) -> dict:
    """Invented pages in place of downloads, and fixed vectors in place of the model."""
    pages = {DOCKER["link"]: ("Images", PAGE), PYTHON["link"]: ("Lists", "A list holds items.")}
    monkeypatch.setattr(tutorials, "fetch_page", pages.get)
    monkeypatch.setattr(tutorials, "embed", lambda texts: [str([1.0] * 384)] * len(texts))
    return pages


def rows(connection):
    return connection.execute(
        "SELECT skill, position, title, text FROM tutorials ORDER BY skill, position"
    ).fetchall()


def test_headings_start_sections():
    markdown = "Intro.\n\n# Images\n\nA template.\n\n## Layers\n\nOne per step."

    assert tutorials.split_sections(markdown, "Images") == [
        ("Images", "Intro."),
        ("Images", "A template."),
        ("Images > Layers", "One per step."),
    ]


@pytest.mark.parametrize(
    "code",
    [
        "```bash\n# a comment\n```",
        "Run this: ```\n# a comment\n```",  # the opening is not at the start of the line
    ],
)
def test_a_hash_line_in_a_code_block_is_not_a_heading(code):
    sections = tutorials.split_sections(f"{code}\n\n## Next\n\nText.", "Page")

    assert sections == [("Page", code), ("Page > Next", "Text.")]


def test_a_hash_without_a_space_is_not_a_heading():
    assert tutorials.split_sections("#hashtag", "Page") == [("Page", "#hashtag")]


def test_a_long_section_is_cut_between_paragraphs():
    first, second, third = "a" * 700, "b" * 700, "c" * 700

    sections = tutorials.split_sections(f"## Long\n\n{first}\n\n{second}\n\n{third}", "Page")

    assert sections == [("Page > Long", f"{first}\n\n{second}"), ("Page > Long", third)]


def test_one_paragraph_over_the_limit_stays_whole():
    long = "a" * (tutorials.MAX_SECTION_CHARS + 1)

    assert tutorials.split_sections(f"Short.\n\n{long}", "Page") == [
        ("Page", "Short."),
        ("Page", long),
    ]


def test_a_heading_without_text_gives_no_section():
    assert tutorials.split_sections("## Empty\n\n## Full\n\nText.", "Page") == [
        ("Page > Full", "Text.")
    ]


def test_every_section_is_saved_with_its_position(connection, pages):
    assert tutorials.load_tutorials(connection, [DOCKER]) == []

    assert rows(connection) == [
        ("Docker", 0, "Images", "An image is a template."),
        ("Docker", 1, "Images > Layers", "Each step adds a layer."),
    ]


def test_a_second_run_creates_no_duplicates(connection, pages):
    tutorials.load_tutorials(connection, [DOCKER, PYTHON])
    first_run = rows(connection)

    tutorials.load_tutorials(connection, [DOCKER, PYTHON])

    assert rows(connection) == first_run


def test_a_changed_page_replaces_its_old_sections(connection, pages):
    tutorials.load_tutorials(connection, [DOCKER])
    pages[DOCKER["link"]] = ("Images", "All new.")

    tutorials.load_tutorials(connection, [DOCKER])

    assert rows(connection) == [("Docker", 0, "Images", "All new.")]


def test_a_link_removed_from_the_list_is_deleted(connection, pages):
    tutorials.load_tutorials(connection, [DOCKER, PYTHON])

    tutorials.load_tutorials(connection, [PYTHON])

    assert [row[0] for row in rows(connection)] == ["Python"]


@pytest.mark.parametrize("broken_page", [None, ("Images", "")])
def test_a_failed_page_keeps_its_old_sections(connection, pages, broken_page):
    tutorials.load_tutorials(connection, [DOCKER])
    old = rows(connection)
    pages[DOCKER["link"]] = broken_page

    failed = tutorials.load_tutorials(connection, [DOCKER, PYTHON])

    assert failed == [DOCKER["link"]]
    assert rows(connection) == old + [("Python", 0, "Lists", "A list holds items.")]


def test_a_failed_save_keeps_the_old_sections(connection, pages):
    tutorials.load_tutorials(connection, [DOCKER])
    old = rows(connection)
    sections = [("New", "One."), ("New", "Two.")]
    vectors = [str([1.0] * 384), "not a vector"]  # the second insert fails

    with pytest.raises(psycopg.errors.InvalidTextRepresentation):
        tutorials.save_page(connection, "Docker", DOCKER["link"], sections, vectors)

    assert rows(connection) == old


def test_the_command_ends_with_an_error_if_a_page_failed(monkeypatch, tmp_path):
    tutorial_list = tmp_path / "tutorials.toml"
    tutorial_list.write_text('[[tutorial]]\nskill = "Docker"\nlink = "https://example.com/x"\n')
    monkeypatch.setattr(tutorials, "TUTORIAL_LIST", tutorial_list)
    # Only the exit is tested here, so keep the command away from your own data.
    monkeypatch.setattr(tutorials.db, "connect", lambda: FakeConnection())
    monkeypatch.setattr(tutorials.db, "create_tables", lambda connection: None)
    monkeypatch.setattr(tutorials, "load_tutorials", lambda connection, entries: ["x"])

    with pytest.raises(SystemExit, match="1 of 1 pages failed"):
        tutorials.main()


class FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, *error):
        return None
