"""The web server."""

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from faultnote.ai.embedder import Embedder
from faultnote.ai.llm import ChatModel
from faultnote.api import docs, insights, runs, triages
from faultnote.config import Settings
from faultnote.logs import set_up_logging
from faultnote.services import open_services
from faultnote.worker import Worker

log = logging.getLogger("faultnote.api")

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}
# Text from logs and models ends up on the page. React escapes it, and this is the second lock:
# the browser runs no script from anywhere else.
_CONTENT_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
)
API_DOCS = "/api-docs"


def create_app(
    settings: Settings | None = None, *, embedder: Embedder | None = None, model: ChatModel | None = None
) -> FastAPI:
    settings = settings or Settings()
    set_up_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Runs once around the life of the server: open everything, serve, close everything."""
        async with open_services(settings, embedder=embedder, model=model) as services:
            worker = Worker(services)
            app.state.services, app.state.worker = services, worker
            jobs = [asyncio.create_task(worker.run_forever()) for _ in range(settings.workers)]
            log.info("Ready. Model: %s", settings.llm_model or "none, answering with rules")
            yield
            for job in jobs:
                job.cancel()
            for job in jobs:
                with suppress(asyncio.CancelledError):
                    await job

    # The web page has its own address /docs, so the API description lives somewhere else.
    app = FastAPI(title="FaultNote", version="0.1.0", lifespan=lifespan, docs_url=API_DOCS, redoc_url=None)

    @app.middleware("http")
    async def log_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        for name, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path != API_DOCS:  # FastAPI loads that page's scripts from another site
            response.headers.setdefault("Content-Security-Policy", _CONTENT_POLICY)
        log.info(
            "%s %s %s",
            request.method,
            request.url.path,
            response.status_code,
            extra={"request_id": request_id, "ms": round((time.perf_counter() - started) * 1000)},
        )
        return response

    for module in (runs, triages, docs, insights):
        app.include_router(module.router)

    if settings.web_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=settings.web_dir / "assets"), name="assets")
        files = {file.name: file for file in settings.web_dir.iterdir() if file.is_file()}

        @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
        async def web(path: str) -> FileResponse:
            """The React app decides what to show, so every address of a page gets the same file."""
            if path.startswith("v1/"):
                raise HTTPException(404, "There is no such address.")
            return FileResponse(files.get(path, files["index.html"]))

    return app
