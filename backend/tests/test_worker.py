import asyncio

import pytest

from conftest import ScriptedModel, lab_upload, verdict
from faultnote.ai.llm import ModelError
from faultnote.services import Services
from faultnote.store import runs, triages
from faultnote.worker import Worker


@pytest.fixture
async def triage_id(services: Services, project: int) -> int:
    run_id, _ = await services.ingest(project, lab_upload("shop-12"))
    async with services.pool.connection() as conn:
        group = (await runs.run_groups(conn, run_id))[0]
        return await triages.queue_triage(conn, group["id"])


async def read(services: Services, project: int, triage_id: int) -> dict[str, object]:
    async with services.pool.connection() as conn:
        triage = await triages.get_triage(conn, project, triage_id)
    assert triage is not None
    return triage


async def test_a_job_ends_with_an_answer_and_a_trace(
    services: Services, model: ScriptedModel, project: int, triage_id: int
) -> None:
    model.replies = [verdict()]
    assert await Worker(services).run_one() is True
    triage = await read(services, project, triage_id)
    assert (triage["state"], triage["cause"], triage["method"]) == ("done", "timing", "workflow")
    async with services.pool.connection() as conn:
        steps = await triages.steps_after(conn, triage_id)
    assert [step["kind"] for step in steps] == ["evidence", "model", "check"]
    assert await Worker(services).run_one() is False


async def test_a_model_that_stays_away_fails_the_job(
    services: Services, model: ScriptedModel, project: int, triage_id: int
) -> None:
    model.replies = [ModelError("The model server answered 503")]
    await Worker(services).run_one()
    triage = await read(services, project, triage_id)
    assert (triage["state"], triage["error"]) == ("failed", "The model server answered 503")


async def test_an_unexpected_crash_is_tried_three_times(
    services: Services, model: ScriptedModel, project: int, triage_id: int
) -> None:
    model.replies = [KeyError("bug")] * 3
    states = []
    for _ in range(3):
        await Worker(services).run_one()
        states.append((await read(services, project, triage_id))["state"])
    assert states == ["queued", "queued", "failed"]


async def test_a_new_job_wakes_a_sleeping_worker(
    services: Services, model: ScriptedModel, project: int, triage_id: int
) -> None:
    async with services.pool.connection() as conn:
        await conn.execute("UPDATE triages SET state = 'failed', finished_at = now()")
    worker = Worker(services, poll_seconds=60)
    task = asyncio.create_task(worker.run_forever())
    await asyncio.sleep(0.1)  # it has looked at the empty queue and sleeps for a minute now
    model.replies = [verdict()]
    async with services.pool.connection() as conn:
        await conn.execute("UPDATE triages SET state = 'queued', finished_at = NULL")
    worker.wake()
    try:
        async with asyncio.timeout(5):
            while (await read(services, project, triage_id))["state"] != "done":  # noqa: ASYNC110
                await asyncio.sleep(0.02)
    finally:
        task.cancel()
