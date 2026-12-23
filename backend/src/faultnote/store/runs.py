"""Runs, test results and failure groups."""

from datetime import datetime

from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from faultnote.db import Conn, to_vector
from faultnote.models import Confirmation
from faultnote.reports import PreparedRun


async def find_run(conn: Conn, project_id: int, ci_run_id: str) -> int | None:
    cursor = await conn.execute("SELECT id FROM runs WHERE project_id = %s AND ci_run_id = %s", (project_id, ci_run_id))
    row = await cursor.fetchone()
    return int(row["id"]) if row else None


async def save_run(conn: Conn, project_id: int, run: PreparedRun, embeddings: list[list[float]]) -> int | None:
    """Stores a whole run in one transaction. Returns None when this CI run is already stored."""
    info = run.info
    cursor = await conn.execute(
        """
        INSERT INTO runs (project_id, ci_run_id, branch, commit_sha, commit_message, changed_files, started_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (project_id, ci_run_id) DO NOTHING
        RETURNING id
        """,
        (
            project_id,
            info.ci_run_id,
            info.branch,
            info.commit_sha,
            info.commit_message,
            info.changed_files,
            info.started_at,
        ),
    )
    inserted = await cursor.fetchone()
    if inserted is None:
        return None
    run_id = int(inserted["id"])

    group_ids: dict[str, int] = {}
    for group, embedding in zip(run.groups, embeddings, strict=True):
        cursor = await conn.execute(
            """
            INSERT INTO failure_groups (run_id, fingerprint, title, signature, embedding)
            VALUES (%s, %s, %s, %s, %s) RETURNING id
            """,
            (run_id, group.fingerprint, group.title, group.signature, to_vector(embedding)),
        )
        row = await cursor.fetchone()
        assert row is not None
        group_ids[group.fingerprint] = row["id"]

    for case in run.cases:
        cursor = await conn.execute(
            """
            INSERT INTO test_results (run_id, test_key, title, status, duration_ms, retries)
            VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
            """,
            (run_id, case.key, case.title, case.status, case.duration_ms, case.retries),
        )
        row = await cursor.fetchone()
        assert row is not None
        if case.failure:
            await conn.execute(
                """
                INSERT INTO failures (test_result_id, group_id, message, snippet, page_snapshot, console, requests)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    row["id"],
                    group_ids[case.failure.fingerprint],
                    case.failure.message,
                    case.failure.snippet,
                    case.failure.page_snapshot,
                    Jsonb(case.failure.console),
                    Jsonb([request.model_dump() for request in case.failure.requests]),
                ),
            )
    return run_id


async def list_runs(conn: Conn, project_id: int, limit: int) -> list[DictRow]:
    """The newest runs, with their test counts and how many groups still wait for a person."""
    cursor = await conn.execute(
        """
        SELECT runs.id, runs.ci_run_id, runs.branch, runs.commit_sha, runs.commit_message, runs.started_at,
               counts.*, groups.*
        FROM runs
        CROSS JOIN LATERAL (
            SELECT count(*) FILTER (WHERE status = 'passed') AS passed,
                   count(*) FILTER (WHERE status = 'failed') AS failed,
                   count(*) FILTER (WHERE status = 'flaky') AS flaky
            FROM test_results WHERE run_id = runs.id
        ) AS counts
        CROSS JOIN LATERAL (
            SELECT count(*) AS groups, count(confirmed_cause) AS confirmed
            FROM failure_groups WHERE run_id = runs.id
        ) AS groups
        WHERE runs.project_id = %s
        ORDER BY runs.started_at DESC, runs.id DESC
        LIMIT %s
        """,
        (project_id, limit),
    )
    return await cursor.fetchall()


async def get_run(conn: Conn, project_id: int, run_id: int) -> DictRow | None:
    cursor = await conn.execute(
        """
        SELECT id, ci_run_id, branch, commit_sha, commit_message, changed_files, started_at
        FROM runs WHERE id = %s AND project_id = %s
        """,
        (run_id, project_id),
    )
    return await cursor.fetchone()


async def run_results(conn: Conn, run_id: int) -> list[DictRow]:
    cursor = await conn.execute(
        "SELECT test_key, title, status, duration_ms, retries FROM test_results WHERE run_id = %s ORDER BY id",
        (run_id,),
    )
    return await cursor.fetchall()


async def run_groups(conn: Conn, run_id: int) -> list[DictRow]:
    """The groups of one run, biggest first, each with its newest explanation."""
    cursor = await conn.execute(
        """
        SELECT failure_groups.id, failure_groups.title, failure_groups.confirmed_cause,
               (SELECT count(*) FROM failures WHERE group_id = failure_groups.id) AS failures,
               newest.id AS triage_id, newest.state AS triage_state, newest.cause AS triage_cause,
               newest.summary AS triage_summary
        FROM failure_groups
        LEFT JOIN LATERAL (
            SELECT id, state, cause, summary FROM triages
            WHERE group_id = failure_groups.id ORDER BY id DESC LIMIT 1
        ) AS newest ON true
        WHERE failure_groups.run_id = %s
        ORDER BY failures DESC, failure_groups.id
        """,
        (run_id,),
    )
    return await cursor.fetchall()


async def get_group(conn: Conn, project_id: int, group_id: int) -> DictRow | None:
    """A group of another project does not exist, as far as the caller can tell."""
    cursor = await conn.execute(
        """
        SELECT failure_groups.id, failure_groups.run_id, failure_groups.title, failure_groups.signature,
               failure_groups.confirmed_cause, failure_groups.confirmed_note, failure_groups.confirmed_at,
               runs.project_id, runs.branch, runs.commit_sha, runs.commit_message, runs.changed_files,
               runs.started_at
        FROM failure_groups JOIN runs ON runs.id = failure_groups.run_id
        WHERE failure_groups.id = %s AND runs.project_id = %s
        """,
        (group_id, project_id),
    )
    return await cursor.fetchone()


async def group_project(conn: Conn, group_id: int) -> int:
    """For the worker, which has no API key to tell it the project."""
    cursor = await conn.execute(
        """
        SELECT runs.project_id FROM failure_groups JOIN runs ON runs.id = failure_groups.run_id
        WHERE failure_groups.id = %s
        """,
        (group_id,),
    )
    row = await cursor.fetchone()
    assert row is not None
    return int(row["project_id"])


async def group_failures(conn: Conn, group_id: int) -> list[DictRow]:
    cursor = await conn.execute(
        """
        SELECT test_results.test_key, test_results.title, test_results.status, test_results.duration_ms,
               test_results.retries, failures.message, failures.snippet, failures.page_snapshot,
               failures.console, failures.requests
        FROM failures JOIN test_results ON test_results.id = failures.test_result_id
        WHERE failures.group_id = %s ORDER BY failures.id
        """,
        (group_id,),
    )
    return await cursor.fetchall()


async def history_of_test(
    conn: Conn, project_id: int, test_key: str, before: datetime, limit: int = 10
) -> list[DictRow]:
    """Earlier results of one test, newest first."""
    cursor = await conn.execute(
        """
        SELECT runs.id AS run_id, test_results.status, runs.started_at, runs.commit_message
        FROM test_results JOIN runs ON runs.id = test_results.run_id
        WHERE runs.project_id = %s AND test_results.test_key = %s AND runs.started_at < %s
        ORDER BY runs.started_at DESC LIMIT %s
        """,
        (project_id, test_key, before, limit),
    )
    return await cursor.fetchall()


async def confirm_cause(conn: Conn, project_id: int, group_id: int, confirmation: Confirmation) -> bool:
    cursor = await conn.execute(
        """
        UPDATE failure_groups SET confirmed_cause = %s, confirmed_note = %s, confirmed_at = now()
        FROM runs
        WHERE runs.id = failure_groups.run_id AND failure_groups.id = %s AND runs.project_id = %s
        """,
        (confirmation.cause, confirmation.note, group_id, project_id),
    )
    return cursor.rowcount == 1
