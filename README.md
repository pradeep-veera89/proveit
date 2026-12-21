# ProveIt

ProveIt compares a CV with a job ad, asks questions about the skills, and teaches the gaps with tutorials from a checked list. It is at an early stage: only `/health` works so far.

## Run it

You need [uv](https://docs.astral.sh/uv/). It installs the right Python version for you.

```bash
uv sync                                  # install
uv run pytest                            # tests
uv run ruff check . && uv run ruff format --check .   # code style
uv run uvicorn proveit.main:app --reload # start, then open http://127.0.0.1:8000/docs
```
