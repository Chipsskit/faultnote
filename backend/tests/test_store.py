import asyncio
from pathlib import Path

import psycopg
import pytest

from conftest import OTHER_KEY, lab_upload
from faultnote.ai.evidence import load_case
from faultnote.db import migrate
from faultnote.models import CheckedVerdict, Confirmation
from faultnote.services import Services
from faultnote.store import projects, runs, search, triages


async def first_group(services: Services, project: int, name: str) -> int:
    run_id, _ = await services.ingest(project, lab_upload(name))
    async with services.pool.connection() as conn:
        return int((await runs.run_groups(conn, run_id))[0]["id"])


async def test_migrations_run_once(services: Services) -> None:
    assert await migrate(services.pool, services.settings.migrations_dir) == []


async def test_a_broken_migration_leaves_nothing_behind(services: Services, tmp_path: Path) -> None:
    (tmp_path / "900_broken.sql").write_text("CREATE TABLE half_done (id int); SELECT * FROM does_not_exist;")
    with pytest.raises(psycopg.errors.UndefinedTable):
        await migrate(services.pool, tmp_path)
    async with services.pool.connection() as conn:
        row = await (await conn.execute("SELECT to_regclass('half_done') AS name")).fetchone()
    assert row == {"name": None}


async def test_the_same_run_is_stored_once_even_at_the_same_moment(services: Services, project: int) -> None:
    results = await asyncio.gather(*(services.ingest(project, lab_upload("shop-05")) for _ in range(4)))
    assert len({run_id for run_id, _ in results}) == 1
    assert [created for _, created in results].count(True) == 1
    async with services.pool.connection() as conn:
        row = await (await conn.execute("SELECT count(*) AS n FROM test_results")).fetchone()
    assert row == {"n": 6}


async def test_no_secret_reaches_the_database(services: Services, project: int) -> None:
    upload = lab_upload("shop-08")
    upload.run.commit_message = "Deploy with password=hunter2"
    for case in upload.tests:
        if case.failure:
            case.failure.console.append("error: Bearer hunter2hunter2")
            case.failure.requests[0].url = "http://shop/?token=hunter2"
    await services.ingest(project, upload)
    async with services.pool.connection() as conn:
        for table in ("runs", "failures", "failure_groups"):
            rows = await (await conn.execute(f"SELECT {table}::text AS row FROM {table}")).fetchall()
            assert rows
            assert not any("hunter2" in row["row"] for row in rows), table


async def test_two_projects_may_use_the_same_run_id(services: Services, project: int) -> None:
    async with services.pool.connection() as conn:
        other = await projects.create_project(conn, "two", OTHER_KEY)
    await services.ingest(project, lab_upload("shop-05"))
    _, created = await services.ingest(other, lab_upload("shop-05"))
    assert created


async def test_history_holds_earlier_runs_of_the_same_test_only(services: Services, project: int) -> None:
    for number in (1, 2, 4):
        await services.ingest(project, lab_upload(f"shop-history-{number}"))
    group = await first_group(services, project, "shop-10")
    await services.ingest(project, lab_upload("shop-12"))  # same time as the failure, so not earlier
    async with services.pool.connection() as conn:
        case = await load_case(conn, project, group)
    assert case is not None
    assert case.test_title == "counts products in the cart"
    assert [status for _, status in case.history] == ["flaky", "passed", "passed"]


async def test_only_confirmed_failures_of_the_same_project_are_similar(services: Services, project: int) -> None:
    async with services.pool.connection() as conn:
        other = await projects.create_project(conn, "two", OTHER_KEY)
    confirmed = await first_group(services, project, "shop-12")
    await first_group(services, project, "shop-08")  # not confirmed
    foreign = await first_group(services, other, "shop-12")
    group = await first_group(services, project, "shop-02")
    async with services.pool.connection() as conn:
        assert await search.similar_failures(conn, project, group, "Order 1001 placed") == []
        assert await runs.confirm_cause(conn, project, confirmed, Confirmation(cause="timing", note="Slow"))
        assert await runs.confirm_cause(conn, other, foreign, Confirmation(cause="environment"))
        found = await search.similar_failures(conn, project, group, "Order 1001 placed")
    assert [(row["id"], row["confirmed_cause"]) for row in found] == [(confirmed, "timing")]


async def test_nobody_can_confirm_for_another_project(services: Services, project: int) -> None:
    group = await first_group(services, project, "shop-05")
    async with services.pool.connection() as conn:
        other = await projects.create_project(conn, "two", OTHER_KEY)
        assert not await runs.confirm_cause(conn, other, group, Confirmation(cause="timing"))


# --- The queue -------------------------------------------------------------------------------------


async def test_a_waiting_job_is_reused(services: Services, project: int) -> None:
    group = await first_group(services, project, "shop-05")
    async with services.pool.connection() as conn:
        assert await triages.queue_triage(conn, group) == await triages.queue_triage(conn, group)


async def test_two_workers_never_take_the_same_job(services: Services, project: int) -> None:
    groups = [await first_group(services, project, name) for name in ("shop-05", "shop-06")]
    async with services.pool.connection() as conn:
        for group in groups:
            await triages.queue_triage(conn, group)
    # Both transactions are open at the same time, so the second one meets a locked row.
    async with services.pool.connection() as one, services.pool.connection() as two:
        await two.execute("SET LOCAL lock_timeout = '2s'")  # fail instead of waiting for ever
        jobs = [await triages.claim_triage(conn) for conn in (one, two, two)]
    assert [job and job["group_id"] for job in jobs] == [*groups, None]


async def test_a_dead_workers_job_is_taken_over(services: Services, project: int) -> None:
    group = await first_group(services, project, "shop-05")
    async with services.pool.connection() as conn:
        await triages.queue_triage(conn, group)
        assert await triages.claim_triage(conn) is not None
        assert await triages.claim_triage(conn) is None
        await conn.execute("UPDATE triages SET started_at = now() - interval '6 minutes'")
        job = await triages.claim_triage(conn)
    assert job is not None
    assert job["attempts"] == 2


async def test_the_database_refuses_a_finished_job_without_a_cause(services: Services, project: int) -> None:
    group = await first_group(services, project, "shop-05")
    with pytest.raises(psycopg.errors.CheckViolation):
        async with services.pool.connection() as conn:
            await conn.execute("INSERT INTO triages (group_id, state) VALUES (%s, 'done')", (group,))


async def test_statistics_compare_answers_with_people(services: Services, project: int) -> None:
    right, wrong, open_question = [
        await first_group(services, project, name) for name in ("shop-05", "shop-06", "shop-08")
    ]
    async with services.pool.connection() as conn:
        for group, cause in ((right, "product_bug"), (wrong, "timing"), (open_question, "needs_human")):
            await triages.queue_triage(conn, group)
            job = await triages.claim_triage(conn)
            assert job is not None
            answer = CheckedVerdict.model_validate({"cause": cause, "summary": "", "next_step": "", "evidence": []})
            await triages.finish_triage(conn, job["id"], answer, method="rule", model=None, prompt_version=None)
            await runs.confirm_cause(conn, project, group, Confirmation(cause="product_bug"))
        numbers = await triages.statistics(conn, project)
    assert (numbers["explained"], numbers["checked"], numbers["agreed"], numbers["asked_person"]) == (3, 2, 1, 1)
    assert numbers["cost_usd"] is None


# --- Search ----------------------------------------------------------------------------------------


async def test_a_rare_word_beats_a_common_one(services: Services) -> None:
    texts = {f"filler-{i}": "test page test expect test" for i in range(10)}
    texts |= {"common": "test test test test test", "rare": "run a test against a webserver"}
    async with services.pool.connection() as conn:
        for name, text in texts.items():
            await conn.execute(
                """
                INSERT INTO doc_chunks (collection, page, heading, url, content, search_text, embedding)
                VALUES ('t', %s, '', '', %s, %s, array_fill(0.05, ARRAY[384])::vector)
                """,
                (name, text, text),
            )
        found = await search.search_docs(conn, "test webserver", [0.05] * 384, mode="keyword", collection="t", limit=3)
    assert found[0]["page"] == "rare"


async def test_a_question_without_known_words_still_gets_vector_hits(services: Services) -> None:
    async with services.pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO doc_chunks (collection, page, heading, url, content, search_text, embedding)
            VALUES ('t', 'only', '', '', 'x', 'x', array_fill(0.05, ARRAY[384])::vector)
            """
        )
        vector = [0.05] * 384
        assert len(await search.search_docs(conn, "zzz", vector, collection="t")) == 1
        assert await search.search_docs(conn, "zzz", vector, collection="t", mode="keyword") == []
        assert await search.search_docs(conn, "?!", vector, collection="t", mode="keyword") == []
