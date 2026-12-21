FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv
WORKDIR /app

# The libraries come first. Docker reuses this step when only our own code changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY README.md ./
COPY src ./src
RUN uv sync --locked --no-dev

# Do not run the app as root.
RUN useradd --no-create-home app
USER app

# 0.0.0.0 means: reachable from outside the container.
CMD ["/app/.venv/bin/uvicorn", "proveit.main:app", "--host", "0.0.0.0", "--port", "8000"]
