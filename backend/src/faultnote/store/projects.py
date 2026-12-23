"""Projects, their API keys and their daily limits."""

import hashlib

from psycopg.rows import DictRow

from faultnote.db import Conn


def hash_key(api_key: str) -> str:
    """A plain hash is enough here, because keys are long and random. Passwords would need a slow one."""
    return hashlib.sha256(api_key.encode()).hexdigest()


async def create_project(conn: Conn, name: str, api_key: str, daily_model_limit: int = 50) -> int:
    """Creates the project, or gives an existing one this key and limit."""
    cursor = await conn.execute(
        """
        INSERT INTO projects (name, api_key_hash, daily_model_limit) VALUES (%s, %s, %s)
        ON CONFLICT (name) DO UPDATE
            SET api_key_hash = excluded.api_key_hash, daily_model_limit = excluded.daily_model_limit
        RETURNING id
        """,
        (name, hash_key(api_key), daily_model_limit),
    )
    row = await cursor.fetchone()
    assert row is not None
    return int(row["id"])


async def find_project(conn: Conn, api_key: str) -> DictRow | None:
    cursor = await conn.execute(
        "SELECT id, name, daily_model_limit FROM projects WHERE api_key_hash = %s", (hash_key(api_key),)
    )
    return await cursor.fetchone()


async def model_uses_today(conn: Conn, project_id: int) -> int:
    """Explanations and questions both cost model calls, so both count."""
    cursor = await conn.execute(
        """
        SELECT (SELECT count(*) FROM triages
                  JOIN failure_groups ON failure_groups.id = triages.group_id
                  JOIN runs ON runs.id = failure_groups.run_id
                 WHERE runs.project_id = %(project)s AND triages.created_at >= date_trunc('day', now()))
             + (SELECT count(*) FROM questions
                 WHERE project_id = %(project)s AND created_at >= date_trunc('day', now())) AS uses
        """,
        {"project": project_id},
    )
    row = await cursor.fetchone()
    assert row is not None
    return int(row["uses"])
