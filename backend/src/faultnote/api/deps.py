"""What the routes need: the services, the worker and the project behind the API key."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from faultnote.services import Services
from faultnote.store import projects
from faultnote.worker import Worker


@dataclass(frozen=True)
class Project:
    id: int
    name: str
    daily_model_limit: int


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


def get_worker(request: Request) -> Worker:
    worker: Worker = request.app.state.worker
    return worker


ServicesDep = Annotated[Services, Depends(get_services)]
WorkerDep = Annotated[Worker, Depends(get_worker)]


async def current_project(services: ServicesDep, x_api_key: Annotated[str | None, Header()] = None) -> Project:
    """Every /v1 route runs this first. No key and a wrong key get the same answer."""
    if x_api_key:
        async with services.pool.connection() as conn:
            row = await projects.find_project(conn, x_api_key)
        if row:
            return Project(row["id"], row["name"], row["daily_model_limit"])
    raise HTTPException(401, "Send a valid key in the X-API-Key header.")


ProjectDep = Annotated[Project, Depends(current_project)]


async def check_daily_limit(services: ServicesDep, project: ProjectDep) -> None:
    async with services.pool.connection() as conn:
        used = await projects.model_uses_today(conn, project.id)
    if used >= project.daily_model_limit:
        raise HTTPException(
            429,
            f"This project has used its {project.daily_model_limit} model calls for today. Try again tomorrow.",
        )


DailyLimit = Depends(check_daily_limit)
