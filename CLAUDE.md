# ProveIt

Compares a CV with a job ad, asks questions about claimed and missing skills, and teaches the gaps. Python 3.13, FastAPI, `uv`. Planned: PostgreSQL with pgvector, Claude API, LangGraph, Langfuse, Docker Compose, GitHub Actions.

## Commands
- Install: `uv sync`
- Database for tests: `docker compose up -d db` (needs `.env`, see `.env.example`)
- Tests: `uv run --env-file .env pytest`
- Style: `uv run ruff check . && uv run ruff format --check .`
- Start everything: `docker compose up --build`
- Start only the app, with reload: `uv run --env-file .env uvicorn proveit.main:app --reload`

## How work is done
Work goes in small chunks, one at a time, in order.
1. **Plan:** on a branch `chunk-<number>`, write `docs/chunks/<number>.md`, at most one page: goal, files, steps, tests, what can go wrong, open questions. Then stop and wait for approval. Change no code before that.
2. **Build:** only that chunk, with tests. If the plan turns out to be wrong, stop and ask.
3. **Hand over:** open a pull request. Say what was built, the test results, and what the owner should understand before merging. The owner reads every line and merges.

## Rules
- Keep the code simple enough for the owner to explain every part without notes.
- Automated tests never call a real LLM.
- Never commit API keys, real CVs, copied job ad text or anything from `private/`. Use invented examples.
- This repository is meant to be public. Keep private details out of code, commits, pull requests and `docs/`.
