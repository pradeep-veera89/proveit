# ProveIt

ProveIt compares a CV with a job ad, asks questions about the skills, and teaches the gaps with tutorials from a checked list. It is at an early stage: the only endpoint is `/health`, and the match works from the command line.

## Run it

You need [Docker](https://docs.docker.com/get-started/get-docker/) with Docker Compose.

```bash
cp .env.example .env        # then choose a database password in .env (it appears twice)
docker compose up --build   # start, then open http://127.0.0.1:8000/docs
```

`http://127.0.0.1:8000/health` answers "ok" when the app can reach the database.

For calls to Claude, put your API key into `ANTHROPIC_API_KEY` in `.env`. No endpoint calls Claude yet; [the match](#try-the-match) can be tried from the command line. All calls go through `src/proveit/llm.py`, which saves tokens, cost and time of each call in the `llm_calls` table, without any prompt or answer. The tests use a fake Claude and need no key.

## Try the match

The match lists the skills a job ad asks for and says whether the CV shows each one (`shown`, `partly` or `missing`), with a quote from the CV. There is no endpoint for it yet, so you call it from the command line. You need [uv](https://docs.astral.sh/uv/) and your API key in `.env`, and the app must have started once, because it creates the tables.

```bash
docker compose up -d --build
uv run --env-file .env python -c 'from pathlib import Path; from proveit.match import match_skills; print(match_skills(Path("examples/cv.txt").read_text(), Path("examples/ad.txt").read_text()).model_dump_json(indent=2))'
```

This makes a real, paid call to Claude, well under one cent for the example. The CV and ad in `examples/` are invented. Code then checks every quote against the CV: a skill whose quote is not there becomes `missing`.

## Stop it

`docker compose down` stops everything and keeps the data. `docker compose down -v` also **deletes the data**. You need that after a change in `schema.sql`, because the app creates missing tables but never changes existing ones.

## Work on it

You also need [uv](https://docs.astral.sh/uv/). It installs the right Python version for you.

```bash
uv sync                                  # install
docker compose up -d db                  # the tests need the database
uv run --env-file .env pytest            # tests
uv run ruff check . && uv run ruff format --check .   # code style
docker compose stop app                  # free port 8000, if the app runs in Docker
uv run --env-file .env uvicorn proveit.main:app --reload   # start the app without Docker
```
