"""Answers questions from the Playwright docs: search, build the context, stream, check the citations."""

import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from psycopg.rows import DictRow

from faultnote.ai.embedder import Embedder
from faultnote.ai.llm import ChatModel
from faultnote.ai.prompts import load_prompt
from faultnote.db import Pool
from faultnote.store.search import Mode, search_docs

SOURCES = 5
Event = tuple[str, Any]


@dataclass(frozen=True)
class DocsAssistant:
    pool: Pool
    embedder: Embedder
    model: ChatModel | None
    prompts_dir: Path
    prompt_version: str

    async def search(self, question: str, limit: int = SOURCES, mode: Mode = "hybrid") -> list[DictRow]:
        [vector] = await self.embedder.embed([question])
        async with self.pool.connection() as conn:
            found = await search_docs(conn, question, vector, limit=3 * limit, mode=mode)
        return one_per_section(found)[:limit]

    async def answer(self, question: str) -> AsyncIterator[Event]:
        """Events in order: `sources`, many `text` pieces, `done`. The page shows each one as it arrives."""
        started = time.perf_counter()
        sources = await self.search(question)
        yield (
            "sources",
            [
                {"number": number, **{key: row[key] for key in ("id", "page", "heading", "url", "content")}}
                for number, row in enumerate(sources, start=1)
            ],
        )
        if self.model is None or not sources:
            yield "done", {"answer": "", "invalid_citations": [], "latency_ms": _ms_since(started)}
            return
        messages = [
            {"role": "system", "content": load_prompt(self.prompts_dir, self.prompt_version, "ask")},
            {"role": "user", "content": build_question(question, sources)},
        ]
        answer = ""
        async for piece in self.model.stream(messages):
            answer += piece
            yield "text", piece
        yield (
            "done",
            {
                "answer": answer,
                "invalid_citations": invalid_citations(answer, len(sources)),
                "latency_ms": _ms_since(started),
            },
        )


def one_per_section(found: list[DictRow]) -> list[DictRow]:
    """A long section is stored in several pieces. Only its best piece stays, so five results are five sections."""
    best: dict[str, DictRow] = {}
    for row in found:
        best.setdefault(row["url"], row)
    return list(best.values())


def build_question(question: str, sources: list[DictRow]) -> str:
    texts = [
        f'<source number="{number}">\n{row["content"][:1_600].replace("</source", "<\\/source")}\n</source>'
        for number, row in enumerate(sources, start=1)
    ]
    return "\n\n".join(texts) + f"\n\nQuestion: {question}"


def invalid_citations(answer: str, sources: int) -> list[int]:
    """Numbers in the answer that point to no source. The page marks them."""
    without_code = re.sub(r"```.*?(```|\Z)|`[^`]*`", "", answer, flags=re.S)  # `items[0]` is no citation
    cited = {int(number) for number in re.findall(r"\[(\d{1,2})\]", without_code)}
    return sorted(number for number in cited if not 1 <= number <= sources)


def _ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
