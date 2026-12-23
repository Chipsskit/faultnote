"""Builds the long-lived parts once and hands them to the API, the worker, the CLI and the evaluation."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from faultnote.ai.ask import DocsAssistant
from faultnote.ai.embedder import Embedder, MiniLmEmbedder
from faultnote.ai.llm import ChatModel, OpenAICompatibleModel
from faultnote.ai.triage import OnStep, Triage
from faultnote.config import Settings
from faultnote.db import Pool, migrate, open_pool
from faultnote.models import RunUpload
from faultnote.reports import prepare
from faultnote.store import runs


@dataclass(frozen=True)
class Services:
    settings: Settings
    pool: Pool
    embedder: Embedder
    model: ChatModel | None
    docs: DocsAssistant

    def triage(self, on_step: OnStep) -> Triage:
        settings = self.settings

        async def find_docs(query: str) -> list[dict[str, Any]]:
            return [dict(row) for row in await self.docs.search(query, limit=2)]

        return Triage(
            model=self.model,
            prompts_dir=settings.prompts_dir,
            prompt_version=settings.prompt_version,
            method=settings.triage_method,
            search_docs=find_docs,
            on_step=on_step,
            evidence_budget=settings.evidence_budget_chars,
            max_steps=settings.agent_max_steps,
            rules_first=settings.rules_first,
        )

    async def ingest(self, project_id: int, upload: RunUpload) -> tuple[int, bool]:
        """Stores an upload. Returns the run id and whether it is new."""
        async with self.pool.connection() as conn:
            if known := await runs.find_run(conn, project_id, upload.run.ci_run_id):
                return known, False  # skips the embeddings, which are the slow part
        prepared = prepare(upload)
        # Embedding happens before the transaction, so no database lock waits for the model.
        embeddings = await self.embedder.embed([group.signature for group in prepared.groups])
        async with self.pool.connection() as conn:
            run_id = await runs.save_run(conn, project_id, prepared, embeddings)
            if run_id is None:  # the same upload arrived twice at the same moment, and the other one won
                known = await runs.find_run(conn, project_id, upload.run.ci_run_id)
                assert known is not None
                return known, False
        return run_id, True


@asynccontextmanager
async def open_services(
    settings: Settings, *, embedder: Embedder | None = None, model: ChatModel | None = None
) -> AsyncIterator[Services]:
    """Tests pass their own embedder and model. Everyone else gets the real ones."""
    embedder = embedder or MiniLmEmbedder(settings.models_dir)
    own_model = OpenAICompatibleModel(settings) if model is None and settings.has_model else None
    model = model or own_model
    try:
        async with open_pool(settings.database_url.get_secret_value()) as pool:
            await migrate(pool, settings.migrations_dir)
            docs = DocsAssistant(
                pool=pool,
                embedder=embedder,
                model=model,
                prompts_dir=settings.prompts_dir,
                prompt_version=settings.prompt_version,
            )
            yield Services(settings, pool, embedder, model, docs)
    finally:
        if own_model:
            await own_model.close()
