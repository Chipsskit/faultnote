"""Takes jobs from the queue and explains them.

The queue is the `triages` table. If the server stops in the middle of a job, the row is still there
and another worker takes it over. That is why this is not a FastAPI background task.
"""

import asyncio
import logging
from contextlib import suppress

from faultnote.ai.evidence import load_case
from faultnote.ai.llm import ModelError
from faultnote.ai.triage import Step
from faultnote.services import Services
from faultnote.store import runs, triages

log = logging.getLogger("faultnote.worker")


class Worker:
    def __init__(self, services: Services, poll_seconds: float = 1.0) -> None:
        self._services = services
        self._poll_seconds = poll_seconds
        self._news = asyncio.Event()

    def wake(self) -> None:
        """Called after a new job, so nobody waits for the next look at the queue."""
        self._news.set()

    async def run_forever(self) -> None:
        while True:
            self._news.clear()
            try:
                worked = await self.run_one()
            except Exception:  # the loop must survive, for example a database that restarts
                log.exception("The worker could not take a job")
                worked = False
            if not worked:
                with suppress(TimeoutError):
                    await asyncio.wait_for(self._news.wait(), self._poll_seconds)

    async def run_one(self) -> bool:
        """Handles one job. Returns False when the queue is empty."""
        pool = self._services.pool
        async with pool.connection() as conn:
            job = await triages.claim_triage(conn)
        if job is None:
            return False
        triage_id = int(job["id"])
        try:
            await self._explain(triage_id, int(job["group_id"]))
        except ModelError as error:
            await self._give_up(triage_id, str(error))
        except Exception as error:
            log.exception("Triage %s broke", triage_id)
            if job["attempts"] < triages.MAX_ATTEMPTS:
                async with pool.connection() as conn:
                    await triages.requeue_triage(conn, triage_id, type(error).__name__)
            else:
                await self._give_up(triage_id, f"Unexpected error: {type(error).__name__}")
        return True

    async def _explain(self, triage_id: int, group_id: int) -> None:
        pool = self._services.pool

        # Each step is saved at once, so the page can show the work while it happens.
        async def save_step(step: Step) -> None:
            async with pool.connection() as conn:
                await triages.add_step(conn, triage_id, step)

        async with pool.connection() as conn:
            project_id = await runs.group_project(conn, group_id)
            case = await load_case(conn, project_id, group_id)
        assert case is not None
        outcome = await self._services.triage(save_step).explain(case)
        async with pool.connection() as conn:
            await triages.finish_triage(
                conn,
                triage_id,
                outcome.verdict,
                method=outcome.method,
                model=outcome.model,
                prompt_version=outcome.prompt_version,
            )
        log.info("Triage %s: %s by %s", triage_id, outcome.verdict.cause, outcome.method)

    async def _give_up(self, triage_id: int, reason: str) -> None:
        log.warning("Triage %s failed: %s", triage_id, reason)
        async with self._services.pool.connection() as conn:
            await triages.fail_triage(conn, triage_id, reason)
