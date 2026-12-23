"""One client for every model server that speaks the OpenAI chat format.

Gemini, OpenAI, Groq, Ollama and llama.cpp all do, so switching between them is a change in `.env`.
"""

import asyncio
import json
import random
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from faultnote.config import Settings

Message = dict[str, Any]

_RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}
_MAX_TRIES = 3
_MAX_WAIT_SECONDS = 20.0


class ModelError(Exception):
    """The model server gave no usable answer, even after retries."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON written by the model, so it can be broken
    extra: dict[str, Any] | None = None  # Gemini signs its calls, and refuses the next step without the signature


@dataclass(frozen=True)
class Reply:
    text: str
    model: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float | None = None


class ChatModel(Protocol):
    """What the rest of FaultNote needs from a model. Tests use a scripted stand-in."""

    @property
    def name(self) -> str: ...

    async def complete(
        self,
        messages: list[Message],
        *,
        tools: list[dict[str, Any]] | None = None,
        must_use_tool: bool = False,
        schema: dict[str, Any] | None = None,
    ) -> Reply: ...

    def stream(self, messages: list[Message]) -> AsyncIterator[str]: ...


class OpenAICompatibleModel:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._models = [name for name in (settings.llm_model, settings.llm_fallback_model) if name]
        key = settings.llm_api_key.get_secret_value()
        self._client = client or httpx.AsyncClient(
            base_url=settings.llm_base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=httpx.Timeout(settings.llm_timeout_seconds, connect=10),
        )

    @property
    def name(self) -> str:
        return self._settings.llm_model

    async def close(self) -> None:
        await self._client.aclose()

    async def complete(
        self,
        messages: list[Message],
        *,
        tools: list[dict[str, Any]] | None = None,
        must_use_tool: bool = False,
        schema: dict[str, Any] | None = None,
    ) -> Reply:
        """Asks the main model. If it stays unavailable, asks the fallback model."""
        problem: ModelError | None = None
        for model in self._models:
            body = self._body(model, messages)
            if tools:
                body["tools"] = [inline_refs(tool) for tool in tools]
                body["tool_choice"] = "required" if must_use_tool else "auto"
            if schema:
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "answer", "strict": True, "schema": inline_refs(schema)},
                }
            started = time.perf_counter()
            try:
                data = await self._post(body)
                return self._reply(data, model, started)
            except ModelError as error:
                problem = error
        raise problem or ModelError("No model is configured")

    async def stream(self, messages: list[Message]) -> AsyncIterator[str]:
        """Yields the answer piece by piece, as the model writes it."""
        body = self._body(self._settings.llm_model, messages) | {"stream": True}
        try:
            async with self._client.stream("POST", "chat/completions", json=body) as response:
                if response.status_code != 200:
                    raise ModelError(f"The model server answered {response.status_code}")
                async for line in response.aiter_lines():
                    if not line.startswith("data:") or line.endswith("[DONE]"):
                        continue
                    choices = json.loads(line.removeprefix("data:")).get("choices") or [{}]
                    if piece := (choices[0].get("delta") or {}).get("content"):
                        yield piece
        except (httpx.HTTPError, json.JSONDecodeError) as error:
            raise ModelError(f"The answer broke off: {type(error).__name__}") from error

    def _body(self, model: str, messages: list[Message]) -> dict[str, Any]:
        return {
            "model": model,
            "messages": messages,
            "temperature": 0,  # the same evidence should give the same answer
            "max_tokens": self._settings.llm_max_output_tokens,
            **self._settings.llm_extra_body,
        }

    async def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        """Tries again when the server is busy. A wrong key will not get better, so it fails at once."""
        problem = ""
        for attempt in range(1, _MAX_TRIES + 1):
            wait = min(2.0**attempt, _MAX_WAIT_SECONDS) * random.uniform(0.5, 1)  # noqa: S311
            try:
                response = await self._client.post("chat/completions", json=body)
            except httpx.HTTPError as error:
                problem = f"The model server cannot be reached: {type(error).__name__}"
            else:
                if response.status_code == 200:
                    data: dict[str, Any] = response.json()
                    return data
                problem = f"The model server answered {response.status_code}: {response.text[:300]}"
                if response.status_code not in _RETRY_STATUS:
                    raise ModelError(problem)
                wait = _retry_after(response) or wait
            if attempt < _MAX_TRIES:
                await asyncio.sleep(min(wait, _MAX_WAIT_SECONDS))
        raise ModelError(problem)

    def _reply(self, data: dict[str, Any], model: str, started: float) -> Reply:
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError) as error:
            raise ModelError("The model server sent no answer") from error
        usage = data.get("usage") or {}
        input_tokens = int(usage.get("prompt_tokens") or 0)
        output_tokens = int(usage.get("completion_tokens") or 0)
        return Reply(
            text=message.get("content") or "",
            model=model,
            tool_calls=[
                ToolCall(
                    call.get("id") or f"call_{index}",
                    call["function"]["name"],
                    call["function"]["arguments"] or "{}",
                    call.get("extra_content"),
                )
                for index, call in enumerate(message.get("tool_calls") or [])
            ],
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=round((time.perf_counter() - started) * 1000),
            cost_usd=self._cost(model, input_tokens, output_tokens),
        )

    def _cost(self, model: str, input_tokens: int, output_tokens: int) -> float | None:
        settings = self._settings
        if model != settings.llm_model or settings.llm_input_price is None or settings.llm_output_price is None:
            return None  # an unknown price stays unknown
        return (input_tokens * settings.llm_input_price + output_tokens * settings.llm_output_price) / 1_000_000


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return None


def inline_refs(schema: Any, definitions: dict[str, Any] | None = None) -> Any:
    """Pydantic puts nested types into `$defs` and points to them. Not every model server follows the pointers."""
    if isinstance(schema, list):
        return [inline_refs(item, definitions) for item in schema]
    if not isinstance(schema, dict):
        return schema
    definitions = schema.get("$defs", definitions or {})
    if "$ref" in schema:
        target = definitions[schema["$ref"].removeprefix("#/$defs/")]
        return inline_refs({**target, **{key: value for key, value in schema.items() if key != "$ref"}}, definitions)
    return {key: inline_refs(value, definitions) for key, value in schema.items() if key != "$defs"}
