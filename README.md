# ProveIt

ProveIt compares a CV with a job ad, asks questions about the skills, and teaches the gaps with tutorials from a checked list. It is at an early stage: it can [check a CV against a job ad](#check-a-cv-against-a-job-ad), but has no quiz or tutorials yet.

## Run it

You need [Docker](https://docs.docker.com/get-started/get-docker/) with Docker Compose.

```bash
cp .env.example .env        # then choose a database password in .env (it appears twice)
docker compose up --build   # start, then open http://127.0.0.1:8000/docs
```

`http://127.0.0.1:8000/health` answers "ok" when the app can reach the database.

For calls to Claude, put your API key into `ANTHROPIC_API_KEY` in `.env`. All calls go through `src/proveit/llm.py`, which saves tokens, cost and time of each call in the `llm_calls` table, without any prompt or answer. The tests use a fake Claude and need no key.

## Check a CV against a job ad

`POST /checks` lists the skills a job ad asks for and says whether the CV shows each one (`shown`, `partly` or `missing`), with a quote from the CV. Code checks every quote: a skill whose quote is not in the CV becomes `missing`. It also picks up to 5 skills for the quiz.

With the app running and your API key in `.env`, this sends two text files. You need [jq](https://jqlang.org/).

```bash
jq -n --rawfile cv examples/cv.txt --rawfile ad examples/ad.txt '{cv_text: $cv, ad_text: $ad}' \
  | curl -s http://127.0.0.1:8000/checks -H 'Content-Type: application/json' -d @- | jq
```

This makes a real, paid call to Claude, well under one cent for the example. The CV and ad in `examples/` are invented. Use these two files rather than the `/docs` page for longer texts: JSON does not allow real line breaks inside a text.

| Answer | When |
|---|---|
| 201 | `id`, all `skills`, and the `picked` ones |
| 422 | A text is missing, empty or over 15,000 characters |
| 502 | Claude gave no usable answer; the check is saved as `failed` |

Both texts are stored in your local database and sent to Anthropic. Email addresses and phone numbers are **not** removed yet, so delete them from a real CV first. `docker compose down -v` deletes all stored data.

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
