"""Questions about Playwright, answered from its documentation."""

from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from faultnote.ai.llm import ModelError
from faultnote.api.deps import DailyLimit, ProjectDep, ServicesDep
from faultnote.api.triages import SSE_HEADERS, sse
from faultnote.models import Question
from faultnote.store import questions
from faultnote.store.search import Mode

router = APIRouter(prefix="/v1/docs", tags=["docs"])


@router.get("/search")
async def search(
    services: ServicesDep,
    project: ProjectDep,
    q: Annotated[str, Query(min_length=2, max_length=300)],
    mode: Mode = "hybrid",
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> list[dict[str, Any]]:
    """The search alone, with the position each half gave a result. Useful to see why something was found."""
    return [dict(row) for row in await services.docs.search(q, limit, mode)]


@router.post("/ask", dependencies=[DailyLimit])
async def ask(body: Question, services: ServicesDep, project: ProjectDep) -> StreamingResponse:
    async with services.pool.connection() as conn:
        question_id = await questions.save_question(conn, project.id, body.question)

    async def events() -> AsyncIterator[str]:
        chunk_ids: list[int] = []
        try:
            async for name, data in services.docs.answer(body.question):
                if name == "sources":
                    chunk_ids = [source["id"] for source in data]
                if name == "done":
                    async with services.pool.connection() as conn:
                        await questions.save_answer(conn, question_id, data["answer"], chunk_ids, data["latency_ms"])
                yield sse(name, data)
        except ModelError as error:
            yield sse("problem", str(error))

    return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)
