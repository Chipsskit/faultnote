import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from faultnote.ai.llm import ModelError, OpenAICompatibleModel
from faultnote.ai.tools import SUBMIT
from faultnote.ai.triage import _assistant_message
from faultnote.config import Settings
from faultnote.models import Verdict

Handler = Callable[[httpx.Request], httpx.Response]
QUESTION = [{"role": "user", "content": "Why?"}]


@pytest.fixture(autouse=True)
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Retries wait in real life. Here the waits are only written down."""
    seconds: list[float] = []

    async def note(delay: float) -> None:
        seconds.append(delay)

    monkeypatch.setattr("faultnote.ai.llm.asyncio.sleep", note)
    return seconds


def model(handler: Handler, **settings: Any) -> OpenAICompatibleModel:
    values = {"llm_base_url": "http://model/v1", "llm_model": "big", **settings}
    client = httpx.AsyncClient(base_url="http://model/v1/", transport=httpx.MockTransport(handler))
    return OpenAICompatibleModel(Settings(_env_file=None, **values), client)  # type: ignore[call-arg]


def answer(text: str = "Because.", **message: Any) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": text, **message}}],
            "usage": {"prompt_tokens": 2_000, "completion_tokens": 100},
        },
    )


async def test_sends_the_request_and_reads_the_answer() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return answer()

    reply = await model(handler, llm_extra_body={"seed": 7}).complete(QUESTION, schema={"type": "object"})
    assert (reply.text, reply.model, reply.input_tokens, reply.output_tokens) == ("Because.", "big", 2_000, 100)
    assert seen[0]["temperature"] == 0
    assert seen[0]["seed"] == 7
    assert seen[0]["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert "tools" not in seen[0]


async def test_reads_tool_calls() -> None:
    calls = [{"id": "a", "type": "function", "function": {"name": "get_page", "arguments": ""}}]
    reply = await model(lambda _: answer("", tool_calls=calls)).complete(QUESTION, tools=[{}])
    assert [(call.id, call.name, call.arguments) for call in reply.tool_calls] == [("a", "get_page", "{}")]


async def test_a_signed_tool_call_goes_back_with_its_signature() -> None:
    """Gemini 3 answers the next step with 400 when the signature is missing."""
    signature = {"google": {"thought_signature": "abc"}}
    function = {"name": "get_page", "arguments": "{}"}
    calls = [{"id": "a", "type": "function", "function": function, "extra_content": signature}]
    reply = await model(lambda _: answer("", tool_calls=calls)).complete(QUESTION, tools=[{}])
    assert _assistant_message(reply)["tool_calls"] == calls


async def test_schemas_are_sent_without_pointers() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.content.decode())
        return answer()

    await model(handler).complete(QUESTION, schema=Verdict.model_json_schema(), tools=[SUBMIT.spec()])
    assert "$ref" not in seen[0]
    assert "$defs" not in seen[0]
    quote = json.loads(seen[0])["response_format"]["json_schema"]["schema"]["properties"]["evidence"]["items"]
    assert set(quote["properties"]) == {"source", "quote"}


async def test_a_busy_server_is_asked_again(waits: list[float]) -> None:
    replies = iter([httpx.Response(503), httpx.Response(429, headers={"retry-after": "7"}), answer()])
    assert (await model(lambda _: next(replies)).complete(QUESTION)).text == "Because."
    assert len(waits) == 2
    assert waits[1] == 7


async def test_a_wrong_key_fails_at_once(waits: list[float]) -> None:
    with pytest.raises(ModelError, match="401"):
        await model(lambda _: httpx.Response(401, text="bad key")).complete(QUESTION)
    assert waits == []


async def test_the_fallback_model_takes_over() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503) if json.loads(request.content)["model"] == "big" else answer()

    reply = await model(handler, llm_fallback_model="small", llm_input_price=1, llm_output_price=1).complete(QUESTION)
    assert reply.model == "small"
    assert reply.cost_usd is None  # the price belongs to the main model


async def test_an_unreachable_server_is_a_model_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(ModelError, match="cannot be reached"):
        await model(handler).complete(QUESTION)


async def test_cost_is_counted_only_with_a_price() -> None:
    priced = model(lambda _: answer(), llm_input_price=0.30, llm_output_price=2.50)
    assert (await priced.complete(QUESTION)).cost_usd == pytest.approx(0.00085)
    assert (await model(lambda _: answer()).complete(QUESTION)).cost_usd is None


async def test_streams_piece_by_piece() -> None:
    lines = [
        ": comment",
        'data: {"choices":[{"delta":{"role":"assistant"}}]}',
        'data: {"choices":[{"delta":{"content":"Use "}}]}',
        'data: {"choices":[{"delta":{"content":"waitForResponse"}}]}',
        'data: {"choices":[],"usage":{}}',
        "data: [DONE]",
    ]
    body = "\n\n".join(lines)
    pieces = [piece async for piece in model(lambda _: httpx.Response(200, text=body)).stream(QUESTION)]
    assert pieces == ["Use ", "waitForResponse"]


async def test_a_refused_stream_is_a_model_error() -> None:
    with pytest.raises(ModelError, match="500"):
        [piece async for piece in model(lambda _: httpx.Response(500)).stream(QUESTION)]
