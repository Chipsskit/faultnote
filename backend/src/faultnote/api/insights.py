"""How FaultNote itself is doing: live numbers, the evaluation report and a health check."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException

from faultnote.api.deps import ProjectDep, ServicesDep
from faultnote.store import projects, triages

router = APIRouter()


@router.get("/v1/stats", tags=["insights"])
async def stats(services: ServicesDep, project: ProjectDep) -> dict[str, Any]:
    async with services.pool.connection() as conn:
        numbers = await triages.statistics(conn, project.id)
        used = await projects.model_uses_today(conn, project.id)
    return {**numbers, "used_today": used, "daily_limit": project.daily_model_limit}


@router.get("/v1/evaluation", tags=["insights"])
async def evaluation(services: ServicesDep) -> dict[str, Any]:
    """The report that `evals/` wrote. It is measured, never typed in, and it needs no key to read."""
    file = services.settings.backend_dir / "evals" / "results" / "report.json"
    if not file.exists():
        raise HTTPException(404, "The evaluation has not been run yet.")
    report: dict[str, Any] = json.loads(file.read_text(encoding="utf-8"))
    return report


@router.get("/v1/config", tags=["insights"])
async def config(services: ServicesDep) -> dict[str, Any]:
    """What the web page has to know before anyone signs in."""
    settings = services.settings
    return {
        "demo_key": settings.demo_key if settings.demo else None,
        "model": settings.llm_model if services.model else None,
        "method": settings.triage_method if services.model else "rule",
        "prompt_version": settings.prompt_version,
    }


@router.get("/healthz", tags=["health"])
async def health(services: ServicesDep) -> dict[str, str]:
    async with services.pool.connection() as conn:
        await conn.execute("SELECT 1")
    return {"status": "ok"}
