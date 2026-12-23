"""Uploading and reading runs."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from faultnote.ai.evidence import describe, load_case
from faultnote.api.deps import ProjectDep, ServicesDep
from faultnote.models import Confirmation, RunUpload
from faultnote.store import runs, triages

router = APIRouter(prefix="/v1", tags=["runs"])


async def read_limited(request: Request, limit: int) -> bytes:
    """Stops reading at the limit, whatever the Content-Length header says."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise HTTPException(413, f"The upload is larger than {limit // 1_000_000} MB.")
    return bytes(body)


@router.post(
    "/runs",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": RunUpload.model_json_schema(ref_template="#/components/schemas/{model}")}
            },
        }
    },
)
async def upload_run(
    request: Request, response: Response, services: ServicesDep, project: ProjectDep
) -> dict[str, Any]:
    """Stores a run. Sending the same run again is harmless and returns 200."""
    body = await read_limited(request, services.settings.max_upload_bytes)
    try:
        upload = RunUpload.model_validate_json(body)
    except ValidationError as error:
        raise RequestValidationError(
            error.errors(include_url=False, include_context=False, include_input=False)
        ) from error
    run_id, created = await services.ingest(project.id, upload)
    if not created:
        response.status_code = 200
    return {"run_id": run_id, "created": created}


@router.get("/runs")
async def list_runs(
    services: ServicesDep, project: ProjectDep, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> list[dict[str, Any]]:
    async with services.pool.connection() as conn:
        return await runs.list_runs(conn, project.id, limit)


@router.get("/runs/{run_id}")
async def read_run(run_id: int, services: ServicesDep, project: ProjectDep) -> dict[str, Any]:
    async with services.pool.connection() as conn:
        run = await runs.get_run(conn, project.id, run_id)
        if run is None:
            raise HTTPException(404, "There is no such run.")
        return {
            **run,
            "groups": await runs.run_groups(conn, run_id),
            "tests": await runs.run_results(conn, run_id),
        }


@router.get("/groups/{group_id}")
async def read_group(group_id: int, services: ServicesDep, project: ProjectDep) -> dict[str, Any]:
    """One failure with the same evidence the model gets, the history of its test, and the newest answer."""
    async with services.pool.connection() as conn:
        group = await runs.get_group(conn, project.id, group_id)
        case = await load_case(conn, project.id, group_id)
        if group is None or case is None:
            raise HTTPException(404, "There is no such failure.")
        failures = await runs.group_failures(conn, group_id)
        return {
            "id": group["id"],
            "run_id": group["run_id"],
            "title": group["title"],
            "commit_message": group["commit_message"],
            "started_at": group["started_at"],
            "confirmed_cause": group["confirmed_cause"],
            "confirmed_note": group["confirmed_note"],
            "tests": [{"title": row["title"], "status": row["status"]} for row in failures],
            "evidence": describe(case),
            "history": [{"started_at": at, "status": status} for at, status in reversed(case.history)],
            "triage_id": await triages.newest_triage_id(conn, group_id),
        }


@router.put("/groups/{group_id}/confirmed-cause", status_code=204)
async def confirm_cause(group_id: int, confirmation: Confirmation, services: ServicesDep, project: ProjectDep) -> None:
    """A person's answer. From now on it helps to explain similar failures."""
    async with services.pool.connection() as conn:
        if not await runs.confirm_cause(conn, project.id, group_id, confirmation):
            raise HTTPException(404, "There is no such failure.")
