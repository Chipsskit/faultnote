"""Questions about the docs and their answers."""

from faultnote.db import Conn


async def save_question(conn: Conn, project_id: int, question: str) -> int:
    cursor = await conn.execute(
        "INSERT INTO questions (project_id, question) VALUES (%s, %s) RETURNING id", (project_id, question)
    )
    row = await cursor.fetchone()
    assert row is not None
    return int(row["id"])


async def save_answer(conn: Conn, question_id: int, answer: str, chunk_ids: list[int], latency_ms: int) -> None:
    await conn.execute(
        "UPDATE questions SET answer = %s, chunk_ids = %s, latency_ms = %s WHERE id = %s",
        (answer, chunk_ids, latency_ms, question_id),
    )
