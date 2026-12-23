"""Tests for llm.py. Claude is always a fake here: no key, no network, no cost."""

from contextlib import nullcontext
from decimal import Decimal
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import BaseModel

from proveit import llm


class Greeting(BaseModel):
    message: str


def reply(text='{"message": "Hello"}', stop_reason="end_turn"):
    """What the library returns, with only the parts that llm.py reads."""
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        usage=SimpleNamespace(input_tokens=1_000_000, output_tokens=1_000_000),
    )


@pytest.fixture
def claude(monkeypatch, connection):
    """Replace Claude. Put replies (or errors) into `claude.replies` before the call."""
    fake = SimpleNamespace(replies=[], requests=[])

    def create(**request):
        fake.requests.append(request)
        next_reply = fake.replies.pop(0)
        if isinstance(next_reply, Exception):
            raise next_reply
        return next_reply

    monkeypatch.setattr(
        llm, "client", SimpleNamespace(api_key="fake", messages=SimpleNamespace(create=create))
    )
    # Save into the test tables. nullcontext stops `with` from closing the test connection.
    monkeypatch.setattr(llm, "connect", lambda: nullcontext(connection))
    return fake


def ask():
    return llm.call_llm("greeting", "Say hello.", Greeting)


def statuses(connection):
    rows = connection.execute("SELECT status FROM llm_calls ORDER BY id")
    return [row[0] for row in rows]


def test_valid_answer_is_returned_and_saved_with_its_cost(claude, connection):
    claude.replies = [reply()]

    assert ask() == Greeting(message="Hello")

    row = connection.execute(
        "SELECT step, model, input_tokens, output_tokens, cost_eur, status FROM llm_calls"
    ).fetchone()
    # One million tokens each: (0.10 + 0.50) USD * 0.9 = 0.54 EUR
    assert row == ("greeting", llm.MODEL, 1_000_000, 1_000_000, Decimal("0.540000"), "success")


def test_invalid_answer_is_tried_once_more(claude, connection):
    claude.replies = [reply(text="{}"), reply()]

    assert ask() == Greeting(message="Hello")
    assert statuses(connection) == ["invalid", "success"]


def test_two_invalid_answers_give_an_error(claude, connection):
    claude.replies = [reply(text="{}"), reply(text="not JSON")]

    with pytest.raises(llm.LLMError):
        ask()

    assert len(claude.requests) == 2
    assert statuses(connection) == ["invalid", "invalid"]


def test_cut_off_answer_is_tried_once_more(claude, connection):
    claude.replies = [reply(text='{"mess', stop_reason="max_tokens"), reply()]

    assert ask() == Greeting(message="Hello")
    assert statuses(connection) == ["max_tokens", "success"]


def test_refusal_is_not_tried_again(claude, connection):
    claude.replies = [reply(stop_reason="refusal")]

    with pytest.raises(llm.LLMError):
        ask()

    assert len(claude.requests) == 1
    assert statuses(connection) == ["refusal"]


REQUEST = httpx2.Request("POST", "https://example.com")


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (anthropic.APITimeoutError(request=REQUEST), "timeout"),
        (anthropic.APIConnectionError(request=REQUEST), "error"),
    ],
)
def test_failed_request_is_saved_without_cost_and_not_tried_again(
    claude, connection, error, status
):
    claude.replies = [error]

    with pytest.raises(llm.LLMError):
        ask()

    assert len(claude.requests) == 1
    row = connection.execute("SELECT status, cost_eur FROM llm_calls").fetchone()
    assert row == (status, None)


@pytest.mark.parametrize("api_key", [None, ""])
def test_missing_key_gives_an_error_before_any_call(claude, connection, api_key):
    llm.client.api_key = api_key

    with pytest.raises(llm.LLMError, match="API key"):
        ask()

    assert claude.requests == []
    assert statuses(connection) == []


def test_the_real_client_has_a_time_limit_and_no_hidden_retries():
    assert llm.client.timeout == 30
    assert llm.client.max_retries == 0
