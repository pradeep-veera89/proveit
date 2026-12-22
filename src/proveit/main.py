from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException

from proveit import db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Runs once, before the app answers its first request.
    with db.connect() as connection:
        db.create_tables(connection)
    yield


app = FastAPI(title="ProveIt", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with db.connect() as connection:
            connection.execute("SELECT 1")
    except psycopg.OperationalError:
        # "from None" and a fixed text: the real error could show the host and user name.
        raise HTTPException(status_code=503, detail="database not reachable") from None
    return {"status": "ok"}
