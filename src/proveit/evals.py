"""
Runs the evals and saves the result with the date, code version and models.

Try it with: uv run --env-file .env python -m proveit.evals
"""

import json
import subprocess
import sys
import tomllib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from proveit import db, llm, search, tutorials

RESULTS_FOLDER = Path("evals/results")
MISTAKES_FILE = Path("mistakes.toml")


def load_mistakes() -> list[dict]:
    """The invented mistakes, each with its skill and the title of the right section."""
    with MISTAKES_FILE.open("rb") as file:
        return tomllib.load(file)["mistake"]


def check_titles(connection: psycopg.Connection, mistakes: list[dict]) -> None:
    """Stops if a right section is not in the database, as no method could find it."""
    known = set(connection.execute("SELECT skill, title FROM tutorials WHERE reviewed").fetchall())
    missing = [m["right"] for m in mistakes if (m["skill"], m["right"]) not in known]
    if missing:
        sys.exit(
            f"Not in the database: {', '.join(missing)}. "
            f"Load the tutorials (see README.md) or fix {MISTAKES_FILE}."
        )


def count_right(find: Callable[[psycopg.Connection, dict], list[dict]]) -> tuple[int, int]:
    """Counts the mistakes for which `find` returns the right section."""
    mistakes = load_mistakes()
    with db.connect() as connection:
        check_titles(connection, mistakes)
        right = 0
        for mistake in mistakes:
            titles = [(s["skill"], s["title"]) for s in find(connection, mistake)]
            if (mistake["skill"], mistake["right"]) in titles:
                right += 1
    return right, len(mistakes)


# Each eval returns (how many were right, out of how many). Chunk 4.3 adds its own.
# Only the list is told the skill of the mistake.
EVALS: dict[str, Callable[[], tuple[int, int]]] = {
    "vector search": lambda: count_right(lambda c, m: search.search(c, m["text"])),
    "word search": lambda: count_right(lambda c, m: search.keyword_search(c, m["text"])),
    "list by skill": lambda: count_right(lambda c, m: search.list_by_skill(c, m["skill"])),
}


def run_record(when: datetime, version: str, results: dict) -> dict:
    """Puts one run together: what was measured, when and with what."""
    claude_model = llm.MODEL
    embedding_model = tutorials.MODEL
    date = when.isoformat(timespec="seconds")
    return {
        "date": date,
        "version": version,
        "claude_model": claude_model,
        "embedding_model": embedding_model,
        "results": results,
    }


def save_record(record: dict, folder: Path) -> Path:
    """Writes the record as a JSON file in the folder and returns the file's path."""
    bare_name = record["date"]
    name = bare_name.replace(":", "-")  # Windows does not allow ":" in a file name
    folder.mkdir(parents=True, exist_ok=True)
    page = folder / f"{name}.json"
    page.write_text(json.dumps(record, indent=2))
    return page


def git_version() -> str:
    """The commit of the code, ending in "-dirty" if a tracked file has uncommitted changes."""
    done = subprocess.run(
        ["git", "describe", "--always", "--dirty"], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def run_evals() -> dict:
    """Runs every eval and returns its counts by name."""
    results = {}
    for name, run in EVALS.items():
        right, total = run()
        results[name] = {"right": right, "total": total}
    return results


def main() -> None:
    version = git_version()
    results = run_evals()
    path = save_record(run_record(datetime.now(UTC), version, results), RESULTS_FOLDER)

    for name, count in results.items():
        print(f"{name}: {count['right']} of {count['total']}")
    print(f"Saved to {path}")


if __name__ == "__main__":
    main()
