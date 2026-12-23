"""Explanations: the job queue, the trace and the results."""

from typing import Any

from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from faultnote.db import Conn
from faultnote.models import CheckedVerdict

MAX_ATTEMPTS = 3
# A worker that has been silent this long is taken for dead, and its job goes to another one.
STALE_AFTER = "5 minutes"


async def queue_triage(conn: Conn, group_id: int) -> int:
    """Puts a job into the queue. A job that is already waiting or running is reused."""
    await conn.execute("SELECT id FROM failure_groups WHERE id = %s FOR UPDATE", (group_id,))
    cursor = await conn.execute(
        "SELECT id FROM triages WHERE group_id = %s AND state IN ('queued', 'running') LIMIT 1", (group_id,)
    )
    if row := await cursor.fetchone():
        return int(row["id"])
    cursor = await conn.execute("INSERT INTO triages (group_id) VALUES (%s) RETURNING id", (group_id,))
    row = await cursor.fetchone()
    assert row is not None
    return int(row["id"])


async def claim_triage(conn: Conn) -> DictRow | None:
    """Takes the oldest job. SKIP LOCKED means that two workers never take the same one, and never wait."""
    cursor = await conn.execute(
        f"""
        UPDATE triages SET state = 'running', attempts = attempts + 1, started_at = now()
        WHERE id = (
            SELECT id FROM triages
            WHERE state = 'queued'
               OR (state = 'running' AND started_at < now() - interval '{STALE_AFTER}')
            ORDER BY created_at, id
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        RETURNING id, group_id, attempts
        """  # noqa: S608  (the interval is a constant of this file)
    )
    return await cursor.fetchone()


async def finish_triage(
    conn: Conn,
    triage_id: int,
    verdict: CheckedVerdict,
    *,
    method: str,
    model: str | None,
    prompt_version: str | None,
) -> None:
    await conn.execute(
        """
        UPDATE triages
        SET state = 'done', finished_at = now(), cause = %s, summary = %s, next_step = %s,
            evidence = %s, notes = %s, method = %s, model = %s, prompt_version = %s, error = NULL
        WHERE id = %s
        """,
        (
            verdict.cause,
            verdict.summary,
            verdict.next_step,
            Jsonb([quote.model_dump() for quote in verdict.evidence]),
            Jsonb(verdict.notes),
            method,
            model,
            prompt_version,
            triage_id,
        ),
    )


async def fail_triage(conn: Conn, triage_id: int, error: str) -> None:
    await conn.execute(
        "UPDATE triages SET state = 'failed', finished_at = now(), error = %s WHERE id = %s",
        (error[:1_000], triage_id),
    )


async def requeue_triage(conn: Conn, triage_id: int, error: str) -> None:
    await conn.execute("UPDATE triages SET state = 'queued', error = %s WHERE id = %s", (error[:1_000], triage_id))


async def add_step(conn: Conn, triage_id: int, step: dict[str, Any]) -> None:
    await conn.execute(
        """
        INSERT INTO steps (triage_id, kind, name, detail, input_tokens, output_tokens, cost_usd, latency_ms, error)
        VALUES (%(triage_id)s, %(kind)s, %(name)s, %(detail)s, %(input_tokens)s, %(output_tokens)s,
                %(cost_usd)s, %(latency_ms)s, %(error)s)
        """,
        {**step, "triage_id": triage_id},
    )


async def get_triage(conn: Conn, project_id: int, triage_id: int) -> DictRow | None:
    cursor = await conn.execute(
        """
        SELECT triages.id, triages.group_id, triages.state, triages.method, triages.model,
               triages.prompt_version, triages.cause, triages.summary, triages.next_step, triages.evidence,
               triages.notes, triages.error, triages.created_at, triages.started_at, triages.finished_at
        FROM triages
        JOIN failure_groups ON failure_groups.id = triages.group_id
        JOIN runs ON runs.id = failure_groups.run_id
        WHERE triages.id = %s AND runs.project_id = %s
        """,
        (triage_id, project_id),
    )
    return await cursor.fetchone()


async def newest_triage_id(conn: Conn, group_id: int) -> int | None:
    cursor = await conn.execute("SELECT id FROM triages WHERE group_id = %s ORDER BY id DESC LIMIT 1", (group_id,))
    row = await cursor.fetchone()
    return int(row["id"]) if row else None


async def steps_after(conn: Conn, triage_id: int, step_id: int = 0) -> list[DictRow]:
    cursor = await conn.execute(
        """
        SELECT id, kind, name, detail, input_tokens, output_tokens, cost_usd::float AS cost_usd,
               latency_ms, error
        FROM steps WHERE triage_id = %s AND id > %s ORDER BY id
        """,
        (triage_id, step_id),
    )
    return await cursor.fetchall()


async def statistics(conn: Conn, project_id: int) -> dict[str, Any]:
    """How the newest explanation of each group compares with what people confirmed, and what it cost."""
    cursor = await conn.execute(
        """
        WITH newest AS (
            SELECT DISTINCT ON (failure_groups.id)
                   failure_groups.confirmed_cause, triages.id, triages.cause, triages.method, triages.state,
                   extract(epoch FROM triages.finished_at - triages.started_at) AS seconds
            FROM failure_groups
            JOIN runs ON runs.id = failure_groups.run_id
            JOIN triages ON triages.group_id = failure_groups.id
            WHERE runs.project_id = %(project)s
            ORDER BY failure_groups.id, triages.id DESC
        )
        SELECT count(*) FILTER (WHERE state = 'done') AS explained,
               count(*) FILTER (WHERE state = 'failed') AS broken,
               count(*) FILTER (WHERE cause = 'needs_human') AS asked_person,
               count(*) FILTER (WHERE cause <> 'needs_human' AND confirmed_cause IS NOT NULL) AS checked,
               count(*) FILTER (WHERE cause = confirmed_cause) AS agreed,
               count(*) FILTER (WHERE method = 'rule') AS by_rule,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds) FILTER (WHERE state = 'done') AS p50_seconds,
               percentile_cont(0.95) WITHIN GROUP (ORDER BY seconds) FILTER (WHERE state = 'done') AS p95_seconds
        FROM newest
        """,
        {"project": project_id},
    )
    totals = await cursor.fetchone()
    cursor = await conn.execute(
        """
        SELECT coalesce(sum(steps.input_tokens), 0)::int AS input_tokens,
               coalesce(sum(steps.output_tokens), 0)::int AS output_tokens,
               sum(steps.cost_usd)::float AS cost_usd
        FROM steps
        JOIN triages ON triages.id = steps.triage_id
        JOIN failure_groups ON failure_groups.id = triages.group_id
        JOIN runs ON runs.id = failure_groups.run_id
        WHERE runs.project_id = %s
        """,
        (project_id,),
    )
    usage = await cursor.fetchone()
    cursor = await conn.execute(
        """
        SELECT test_results.test_key, min(test_results.title) AS title, count(*) AS runs,
               count(*) FILTER (WHERE status = 'flaky') AS flaky,
               count(*) FILTER (WHERE status = 'failed') AS failed
        FROM test_results JOIN runs ON runs.id = test_results.run_id
        WHERE runs.project_id = %s
        GROUP BY test_results.test_key
        HAVING count(*) FILTER (WHERE status IN ('flaky', 'failed')) > 0
        ORDER BY count(*) FILTER (WHERE status = 'flaky') DESC, count(*) FILTER (WHERE status = 'failed') DESC
        LIMIT 8
        """,
        (project_id,),
    )
    unstable = await cursor.fetchall()
    return {**(totals or {}), **(usage or {}), "unstable_tests": unstable}
