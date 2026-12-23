from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, StringConstraints

from proveit import db, llm
from proveit.match import Skill, match_skills, pick_skills

MAX_CHARS = 15_000  # per text

# Spaces and line breaks at both ends are cut off before the length is checked.
InputText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_CHARS)
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Runs once, before the app answers its first request.
    with db.connect() as connection:
        db.create_tables(connection)
    yield


app = FastAPI(title="ProveIt", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    """FastAPI's usual 422 answer, but without "input": it would send the whole CV back."""
    details = [{key: value for key, value in e.items() if key != "input"} for e in error.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(details)})


class CheckRequest(BaseModel):
    cv_text: InputText
    ad_text: InputText


class CheckResult(BaseModel):
    id: UUID
    skills: list[Skill]
    picked: list[Skill]


def add_session(cv_text: str, ad_text: str, connection: psycopg.Connection) -> UUID:
    row = connection.execute(
        "INSERT INTO sessions (cv_text, ad_text, status) VALUES (%s, %s, 'new') RETURNING id",
        (cv_text, ad_text),
    ).fetchone()
    return row[0]


@app.post("/checks", status_code=201)
def checks(request: CheckRequest) -> CheckResult:
    """
    Matches skills from a CV against a job ad and returns the results.

    Args:
        request (CheckRequest): The request body containing CV and job ad texts.
    """
    with db.connect() as connection:
        session_id = add_session(request.cv_text, request.ad_text, connection)

    try:
        match = match_skills(request.cv_text, request.ad_text, session_id)
    except llm.LLMError as error:
        with db.connect() as connection:
            connection.execute("UPDATE sessions SET status = 'failed' WHERE id = %s", (session_id,))
        # Raised after the block: an exception inside it would undo the update.
        raise HTTPException(status_code=502, detail=str(error)) from error
    with db.connect() as connection:
        connection.execute(
            "UPDATE sessions SET status = 'matched', match = %s WHERE id = %s",
            (Jsonb(match.model_dump()), session_id),
        )
    return CheckResult(id=session_id, skills=match.skills, picked=pick_skills(match))


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with db.connect() as connection:
            connection.execute("SELECT 1")
    except psycopg.OperationalError:
        # "from None" and a fixed text: the real error could show the host and user name.
        raise HTTPException(status_code=503, detail="database not reachable") from None
    return {"status": "ok"}
