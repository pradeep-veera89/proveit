"""
Loads the tutorials listed in tutorials.toml into the database.

Run it with: uv run --env-file .env python -m proveit.tutorials
"""

import re
import sys
import tomllib
from functools import cache
from pathlib import Path

import psycopg
import trafilatura
from fastembed import TextEmbedding

from proveit import db

TUTORIAL_LIST = Path("tutorials.toml")  # read from the folder you run the command in
MODEL = "BAAI/bge-small-en-v1.5"
MODEL_FOLDER = Path.home() / ".cache" / "proveit"  # the default, /tmp, is emptied at a restart
MAX_SECTION_CHARS = 1_500  # the model reads at most 512 tokens and ignores the rest

HEADING = re.compile(r"#{1,6} ")  # 1 to 6 "#" and a space, as in "## Volumes"


def split_sections(markdown: str, page_title: str) -> list[tuple[str, str]]:
    """
    Splits a page at its headings, and long parts between paragraphs.

    Args:
        markdown (str): The text of the page.
        page_title (str): The title of the page.

    Returns:
        list[tuple[str, str]]: The title and text of each section, in page order.
    """
    parts = [(page_title, [])]  # title and lines; the first one is the text before any heading
    in_code = False
    for line in markdown.splitlines():
        if not in_code and HEADING.match(line):
            heading = line.lstrip("#").strip()
            title = page_title if heading == page_title else f"{page_title} > {heading}"
            parts.append((title, []))
            continue
        parts[-1][1].append(line)
        # An odd number of ``` opens or closes a code block. It is not always at the line start.
        if line.count("```") % 2 == 1:
            in_code = not in_code

    return [
        (title, piece)
        for title, lines in parts
        for piece in split_long_text("\n".join(lines).strip())
    ]


def split_long_text(text: str) -> list[str]:
    """
    Collects paragraphs into pieces of up to MAX_SECTION_CHARS characters.

    A single paragraph over the limit stays whole. An empty text gives no pieces.
    """
    pieces = []
    piece = ""
    for paragraph in text.split("\n\n"):
        longer = f"{piece}\n\n{paragraph}" if piece else paragraph
        if piece and len(longer) > MAX_SECTION_CHARS:
            pieces.append(piece)
            piece = paragraph
        else:
            piece = longer
    if piece:
        pieces.append(piece)
    return pieces


def fetch_page(link: str) -> tuple[str, str] | None:
    """Downloads a page. Returns its title and its text as Markdown, or None if that fails."""
    html = trafilatura.fetch_url(link)
    if html is None:
        return None
    markdown = trafilatura.extract(html, output_format="markdown", include_formatting=True)
    if markdown is None:
        return None
    metadata = trafilatura.extract_metadata(html)
    title = (metadata.title if metadata else None) or link
    return title.rstrip("¶ "), markdown  # some sites add "¶" to their headings


@cache  # load the model only once
def embedding_model() -> TextEmbedding:
    return TextEmbedding(MODEL, cache_dir=str(MODEL_FOLDER))


def embed(texts: list[str]) -> list[str]:
    """Turns each text into a vector, written the way the database reads it."""
    return [str(vector.tolist()) for vector in embedding_model().embed(texts)]


def save_page(
    connection: psycopg.Connection,
    skill: str,
    link: str,
    sections: list[tuple[str, str]],
    vectors: list[str],
) -> None:
    """Replaces all sections of one page for one skill. All of it happens, or nothing."""
    with connection.transaction():
        connection.execute("DELETE FROM tutorials WHERE skill = %s AND link = %s", (skill, link))
        for position, ((title, text), vector) in enumerate(zip(sections, vectors, strict=True)):
            connection.execute(
                "INSERT INTO tutorials (skill, link, position, title, text, embedding, reviewed) "
                "VALUES (%s, %s, %s, %s, %s, %s, true)",  # reviewed: you chose the link
                (skill, link, position, title, text, vector),
            )


def delete_unlisted(connection: psycopg.Connection, entries: list[dict[str, str]]) -> None:
    """Deletes the sections of every page that is no longer in the list."""
    listed = {(entry["skill"], entry["link"]) for entry in entries}
    with connection.transaction():
        stored = connection.execute("SELECT DISTINCT skill, link FROM tutorials").fetchall()
        for skill, link in stored:
            if (skill, link) not in listed:
                connection.execute(
                    "DELETE FROM tutorials WHERE skill = %s AND link = %s", (skill, link)
                )
                print(f"removed: {skill} {link}")


def load_tutorials(connection: psycopg.Connection, entries: list[dict[str, str]]) -> list[str]:
    """
    Makes the database match the list.

    Args:
        connection (psycopg.Connection): With autocommit on, each page is saved at once.
        entries (list[dict[str, str]]): One "skill" and "link" per page.

    Returns:
        list[str]: The links that could not be loaded. Their old sections are kept.
    """
    delete_unlisted(connection, entries)

    failed = []
    for entry in entries:
        skill, link = entry["skill"], entry["link"]
        page = fetch_page(link)
        sections = split_sections(page[1], page[0]) if page else []
        if not sections:
            print(f"FAILED:  {skill} {link}")
            failed.append(link)
            continue
        # The title goes into the vector too, so that a short section keeps its topic.
        vectors = embed([f"{title}\n\n{text}" for title, text in sections])
        save_page(connection, skill, link, sections, vectors)
        print(f"{len(sections):4} sections: {skill} {link}")
    return failed


def main() -> None:
    with TUTORIAL_LIST.open("rb") as file:
        entries = tomllib.load(file)["tutorial"]

    with db.connect() as connection:
        # Without this, nothing would be saved until the very end.
        connection.autocommit = True
        db.create_tables(connection)
        failed = load_tutorials(connection, entries)

    if failed:
        sys.exit(f"{len(failed)} of {len(entries)} pages failed.")  # ends with an error code


if __name__ == "__main__":
    main()
