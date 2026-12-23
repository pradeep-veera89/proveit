"""The only way to Claude: structured output, one retry, a time limit and the cost."""

import time
from uuid import UUID

import anthropic
from pydantic import BaseModel, ValidationError

from proveit.db import connect

MODEL = "claude-haiku-5-5"
MAX_TOKENS = 4000  # thinking and answer together
TIME_LIMIT_SECONDS = 30
ATTEMPTS = 2

# Prices for prompts up to 100,000 tokens. The exchange rate is fixed and only roughly right.
INPUT_USD_PER_MILLION = 0.10
OUTPUT_USD_PER_MILLION = 0.50
EUR_PER_USD = 0.9

# max_retries=0: the library would retry by itself, and we could not count those calls.
client = anthropic.Anthropic(timeout=TIME_LIMIT_SECONDS, max_retries=0)


class LLMError(Exception):
    """Claude gave no usable answer. The message is safe to show to a user."""


def call_llm[Answer: BaseModel](
    step_name: str,
    prompt: str,
    output_type: type[Answer],
    session_id: UUID | None = None,
) -> Answer:
    """Ask Claude and return the answer as an `output_type` object."""
    # Without a key the library fails with a TypeError that says little. Nothing is sent,
    # so there is no call to save.
    if not client.api_key:
        raise LLMError("Claude is not set up, check the API key.")

    schema = anthropic.transform_schema(output_type)

    for _attempt in range(ATTEMPTS):
        start = time.monotonic()
        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "format": {"type": "json_schema", "schema": schema},
                    "effort": "low",
                },
            )
        except anthropic.APITimeoutError as error:
            # No retry: the user would wait twice as long.
            save_call(session_id, step_name, "timeout", start)
            raise LLMError("Claude took too long to answer.") from error
        except anthropic.APIError as error:
            save_call(session_id, step_name, "error", start)
            raise LLMError("Claude could not be reached.") from error

        answer = None
        if response.stop_reason == "end_turn":
            try:
                # The first block can be thinking, so look for the text block.
                text = next(block.text for block in response.content if block.type == "text")
                answer = output_type.model_validate_json(text)
                status = "success"
            except (StopIteration, ValidationError):
                status = "invalid"
        else:
            status = response.stop_reason  # for example "refusal" or "max_tokens"

        # Every answer costs money, also one we cannot use.
        save_call(session_id, step_name, status, start, response.usage)

        if answer is not None:
            return answer
        if status == "refusal":
            break  # asking the same again will not help

    raise LLMError("Claude gave no usable answer.")


def save_call(
    session_id: UUID | None,
    step_name: str,
    status: str,
    start: float,
    usage: anthropic.types.Usage | None = None,
) -> None:
    """Save one row per call. No prompt and no answer: they can contain the CV."""
    duration_ms = round((time.monotonic() - start) * 1000)
    input_tokens = output_tokens = cost_eur = None  # unknown if no answer came back
    if usage:
        input_tokens = usage.input_tokens
        output_tokens = usage.output_tokens
        cost_usd = (
            input_tokens * INPUT_USD_PER_MILLION + output_tokens * OUTPUT_USD_PER_MILLION
        ) / 1_000_000
        cost_eur = cost_usd * EUR_PER_USD

    # An own connection, so the row stays when the caller's work fails.
    with connect() as connection:
        connection.execute(
            "INSERT INTO llm_calls "
            "(session_id, step, model, input_tokens, output_tokens, cost_eur, duration_ms, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                session_id,
                step_name,
                MODEL,
                input_tokens,
                output_tokens,
                cost_eur,
                duration_ms,
                status,
            ),
        )
