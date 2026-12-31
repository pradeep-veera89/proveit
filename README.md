# ProveIt

ProveIt compares a CV with a job ad, asks questions about the skills, and teaches the gaps with tutorials from a checked list. It is at an early stage: it can [check a CV against a job ad](#check-a-cv-against-a-job-ad), [load](#load-the-tutorials) and [search tutorials](#search-the-tutorials), and [explain a mistake](#explain-a-mistake), but has no quiz yet.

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

## Load the tutorials

`tutorials.toml` lists pages, each with the skill it teaches. One command downloads them, splits each page into sections and saves every section with a vector, which the [search](#search-the-tutorials) uses. You need [uv](https://docs.astral.sh/uv/) (see [Work on it](#work-on-it)).

```bash
docker compose up -d db
uv run --env-file .env python -m proveit.tutorials
```

The first run also downloads the embedding model (`bge-small-en-v1.5`, under 100 MB) to `~/.cache/proveit`. It runs on your computer and needs no API key.

You can run the command again at any time: it replaces the sections of each listed page and deletes those of pages you removed from the list. If a page fails, its old sections stay, the other pages still load and the command ends with an error. The page text stays in your database; only the links are part of this repository.

## Search the tutorials

After loading them, this prints the 3 sections closest in meaning to a text, such as a wrong answer:

```bash
uv run --env-file .env python -m proveit.search "Changing a file in a running container changes the image"
```

The number in front is the similarity (cosine): higher is closer. The search applies no minimum, so 3 sections come back even if none fits. [Explain a mistake](#explain-a-mistake) does apply one.

## Explain a mistake

With the tutorials loaded and your API key in `.env`, this explains a mistake from the sections closest to it:

```bash
uv run --env-file .env python -m proveit.explain "Changing a file in a running container changes the image"
```

Only sections with a similarity of at least 0.60 are used; if there are none, Claude is not called. [How the number was chosen](docs/chunks/3.4-results.md), from few examples.

Claude gets the sections with numbers and answers with the numbers it used. The code turns those numbers into links from the database and removes any web address from the explanation, so Claude cannot invent a link. It can still explain something wrongly, so check the linked page.

If the search or Claude finds no fitting section, it says `No tutorial found.` Your text is sent to Anthropic, and each run that reaches Claude is a paid call, well under one cent.

## Run the evals

An eval is a test that scores the app, such as how often the search finds the right section. This runs all evals and saves the result in `evals/results/`:

```bash
docker compose up -d db
uv run --env-file .env python -m proveit.tutorials   # if the tutorials are not loaded yet
uv run --env-file .env python -m proveit.evals
```

The first evals compare three ways to find the right section for the 20 invented wrong statements in `mistakes.toml`: search by meaning, search by words and a plain list of the first 3 sections of the skill's page. Each counts how often the right section is among its 3. [Results](docs/chunks/4.2-results.md).

Each file holds the date, the code version, the Claude and embedding models and the counts. Result files are committed. Publish only runs from committed code: a version ending in `-dirty` cannot be reproduced.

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
