"""The connection pool and the migrations."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

Conn = psycopg.AsyncConnection[DictRow]
Pool = AsyncConnectionPool[Conn]

# Any number works, as long as every FaultNote process uses the same one.
_MIGRATION_LOCK = 20261223


@asynccontextmanager
async def open_pool(url: str, max_size: int = 8) -> AsyncIterator[Pool]:
    """`async with pool.connection()` commits at the end, or rolls everything back on an error."""
    kwargs: dict[str, Any] = {"row_factory": dict_row}
    pool: Pool = AsyncConnectionPool(url, kwargs=kwargs, min_size=1, max_size=max_size, open=False)
    async with pool:
        await pool.wait(timeout=15)
        yield pool


async def migrate(pool: Pool, directory: Path) -> list[str]:
    """Runs every new `NNN_name.sql` file once, in order. Returns the names it ran."""
    applied: list[str] = []
    async with pool.connection() as conn:
        # Two servers may start at the same time. The second one waits here, then finds nothing to do.
        await conn.execute("SELECT pg_advisory_xact_lock(%s)", (_MIGRATION_LOCK,))
        await conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        rows = await (await conn.execute("SELECT name FROM schema_migrations")).fetchall()
        done = {row["name"] for row in rows}
        for file in sorted(directory.glob("*.sql")):
            if file.name in done:
                continue
            await conn.execute(file.read_bytes())
            await conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file.name,))
            applied.append(file.name)
    return applied


def to_vector(numbers: list[float]) -> str:
    """pgvector reads a vector from text such as `[0.1,0.2]`."""
    return "[" + ",".join(f"{number:.6f}" for number in numbers) + "]"
