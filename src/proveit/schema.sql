-- The app runs this file at every start, so every command must be safe to repeat.
-- It creates missing tables, but never changes a table that already exists.

CREATE EXTENSION IF NOT EXISTS vector;

-- One check of one CV against one job ad.
CREATE TABLE IF NOT EXISTS sessions (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    cv_text    text NOT NULL,
    ad_text    text NOT NULL,
    status     text NOT NULL,
    match      jsonb,
    report     jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS questions (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES sessions (id) ON DELETE CASCADE,
    skill      text NOT NULL,
    type       text NOT NULL,
    question   text NOT NULL,
    checklist  jsonb,
    answer     text,
    grade      text,
    reason     text
);

-- One section of a tutorial page.
CREATE TABLE IF NOT EXISTS tutorials (
    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    skill     text NOT NULL,
    title     text NOT NULL,
    link      text NOT NULL,
    position  integer NOT NULL, -- the number of the section on its page
    text      text NOT NULL,
    embedding vector(384) NOT NULL, -- the size that bge-small-en-v1.5 returns
    reviewed  boolean NOT NULL DEFAULT false,
    UNIQUE (skill, link, position)
);

-- One row per call to Claude. Never store CV text here.
CREATE TABLE IF NOT EXISTS llm_calls (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id    uuid REFERENCES sessions (id) ON DELETE CASCADE, -- empty for calls outside a session
    step          text NOT NULL,
    model         text NOT NULL,
    input_tokens  integer,
    output_tokens integer,
    cost_eur      numeric(10, 6),
    duration_ms   integer,
    status        text NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);
