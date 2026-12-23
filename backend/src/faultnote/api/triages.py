"""Starting an explanation and following it live."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse

from faultnote.api.deps import DailyLimit, ProjectDep, ServicesDep, WorkerDep
from faultnote.services import Services
from faultnote.store import runs, triages

router = APIRouter(prefix="/v1", tags=["triages"])
_LOOK_EVERY_SECONDS = 0.3


def sse(event: str, data: Any) -> str:
    """One server-sent event: a name, a line of JSON, and an empty line that ends it."""
    return f"event: {event}\ndata: {json.dumps(jsonable_encoder(data))}\n\n"


SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}  # proxies must not collect events


@router.post("/groups/{group_id}/triages", status_code=202, dependencies=[DailyLimit])
async def start_triage(group_id: int, services: ServicesDep, worker: WorkerDep, project: ProjectDep) -> dict[str, int]:
    """202 means accepted, not finished. A model needs seconds, and a request should not hang that long."""
    async with services.pool.connection() as conn:
        if await runs.get_group(conn, project.id, group_id) is None:
            raise HTTPException(404, "There is no such failure.")
        triage_id = await triages.queue_triage(conn, group_id)
    worker.wake()
    return {"triage_id": triage_id}


async def _read(services: Services, project_id: int, triage_id: int, after_step: int = 0) -> dict[str, Any] | None:
    async with services.pool.connection() as conn:
        triage = await triages.get_triage(conn, project_id, triage_id)
        if triage is None:
            return None
        return {**triage, "steps": await triages.steps_after(conn, triage_id, after_step)}


@router.get("/triages/{triage_id}")
async def read_triage(triage_id: int, services: ServicesDep, project: ProjectDep) -> dict[str, Any]:
    triage = await _read(services, project.id, triage_id)
    if triage is None:
        raise HTTPException(404, "There is no such explanation.")
    return triage


@router.get("/triages/{triage_id}/events")
async def follow_triage(triage_id: int, services: ServicesDep, project: ProjectDep) -> StreamingResponse:
    """Sends every step as it happens, then the result."""
    if await _read(services, project.id, triage_id) is None:
        raise HTTPException(404, "There is no such explanation.")

    async def events() -> AsyncIterator[str]:
        last_step = 0
        while True:
            triage = await _read(services, project.id, triage_id, last_step)
            if triage is None:
                return
            for step in triage.pop("steps"):
                last_step = step["id"]
                yield sse("step", step)
            if triage["state"] in ("done", "failed"):
                yield sse("result", triage)
                return
            await asyncio.sleep(_LOOK_EVERY_SECONDS)

    return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)
