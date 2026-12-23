"""Saves every model answer, so an evaluation can be repeated for free and without a key.

The key of a recording is a hash of the full request. Change one word of a prompt, and the old
recordings no longer match. That is on purpose: a new prompt has to be measured again.
"""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

from faultnote.ai.llm import ChatModel, Message, ModelError, Reply, ToolCall

_PATIENCE = 3


class NotRecordedError(Exception):
    pass


class RecordedModel:
    """Answers from the recordings first. Without an inner model, it only replays."""

    def __init__(self, name: str, file: Path, inner: ChatModel | None = None) -> None:
        self.name = name
        self._file = file
        self._inner = inner
        self._known: dict[str, dict[str, Any]] = {}
        if file.exists():
            for line in file.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                self._known[entry["key"]] = entry["reply"]

    async def complete(
        self,
        messages: list[Message],
        *,
        tools: list[dict[str, Any]] | None = None,
        must_use_tool: bool = False,
        schema: dict[str, Any] | None = None,
    ) -> Reply:
        key = self._key([messages, tools, must_use_tool, schema])
        if key not in self._known:
            if self._inner is None:
                raise NotRecordedError("This request was never recorded. Run the evaluation with a real model.")
            reply = await self._patiently(messages, tools=tools, must_use_tool=must_use_tool, schema=schema)
            self._save(key, asdict(reply))
        saved = dict(self._known[key])
        saved["tool_calls"] = [ToolCall(**call) for call in saved["tool_calls"]]
        return Reply(**saved)

    async def _patiently(self, messages: list[Message], **options: Any) -> Reply:
        """Free plans allow a few requests a minute. An evaluation has time, so it waits for the next minute."""
        assert self._inner is not None
        for _ in range(_PATIENCE):
            try:
                return await self._inner.complete(messages, **options)
            except ModelError as error:
                if "answered 429" not in str(error):
                    raise
                print("  The model server asks us to slow down. Waiting a minute.", flush=True)
                await asyncio.sleep(60)
        return await self._inner.complete(messages, **options)

    async def stream(self, messages: list[Message]) -> AsyncIterator[str]:
        """The evaluation needs whole answers, so a stream comes in one piece."""
        yield (await self.complete(messages)).text

    def _key(self, request: Any) -> str:
        text = json.dumps([self.name, request], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode()).hexdigest()[:24]

    def _save(self, key: str, reply: dict[str, Any]) -> None:
        self._known[key] = reply
        self._file.parent.mkdir(parents=True, exist_ok=True)
        with self._file.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"key": key, "reply": reply}, ensure_ascii=False) + "\n")
