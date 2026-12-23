"""Hybrid search in one SQL statement: vectors for meaning, keywords for exact names.

Postgres has full-text search, but its ranking counts how often a word appears in a text and does not
know how rare the word is. In documentation about tests, the word "test" then beats everything.
`evals/` showed it: keyword search alone found the right section for only 52% of the questions, and
adding it made vector search worse. So the keyword half computes BM25 itself, which counts rare words more.

The two scores are on different scales, so they are merged by position. This is reciprocal rank
fusion (RRF): each list gives a row weight / (60 + position), and the sums decide the order.
"""

from typing import Literal

from psycopg.rows import DictRow

from faultnote.db import Conn, to_vector
from faultnote.text import split_identifiers

Mode = Literal["hybrid", "vector", "keyword"]
RRF_K = 60
CANDIDATES = 20
# With equal weights, keyword hits that share only common words pushed good answers down. 0.2 was chosen on the
# development half of the questions: exact names still win, and plain questions are left alone.
KEYWORD_WEIGHT = 0.2

# Both searches first define `pool`: the rows they may look at, with id, embedding and words.
_RANKINGS = f"""
question AS (
    SELECT lexeme FROM unnest(to_tsvector('english', %(words)s))
), any_word AS (
    SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery AS query FROM question
), size AS (
    SELECT count(*)::float AS texts, avg(length(words))::float AS average FROM pool
), hits AS (
    -- One row for each question word in each text, with its count in that text.
    SELECT pool.id, found.lexeme, cardinality(found.positions) AS uses, length(pool.words) AS length
    FROM pool, any_word, unnest(pool.words) AS found
    WHERE pool.words @@ any_word.query AND found.lexeme IN (SELECT lexeme FROM question)
), rarity AS (
    SELECT lexeme, ln(1 + (texts - count(*) + 0.5) / (count(*) + 0.5)) AS weight
    FROM hits, size GROUP BY lexeme, texts
), bm25 AS (
    -- 1.2 and 0.75 are the usual constants: repeats count less and less, long texts are held back.
    SELECT id, sum(weight * uses * 2.2 / (uses + 1.2 * (0.25 + 0.75 * length / average))) AS score
    FROM hits JOIN rarity USING (lexeme), size GROUP BY id
), by_keyword AS (
    SELECT id, row_number() OVER (ORDER BY score DESC, id) AS position
    FROM bm25 ORDER BY score DESC, id LIMIT {CANDIDATES}
), by_vector AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(vector)s::vector, id) AS position,
           1 - (embedding <=> %(vector)s::vector) AS similarity
    FROM pool ORDER BY embedding <=> %(vector)s::vector, id LIMIT {CANDIDATES}
)
"""  # noqa: S608  (only constants of this file go into the text; values are parameters)

_DOCS_SQL = f"""
WITH pool AS (
    SELECT id, embedding, words FROM doc_chunks WHERE collection = %(collection)s
), {_RANKINGS}
SELECT doc_chunks.id, page, heading, url, content,
       by_vector.position AS vector_position, by_keyword.position AS keyword_position,
       (CASE WHEN %(mode)s <> 'keyword' THEN coalesce(1.0 / ({RRF_K} + by_vector.position), 0) ELSE 0 END
      + CASE WHEN %(mode)s <> 'vector' THEN coalesce(%(keyword_weight)s / ({RRF_K} + by_keyword.position), 0) ELSE 0 END
       )::float AS score
FROM by_vector FULL JOIN by_keyword USING (id) JOIN doc_chunks USING (id)
WHERE (%(mode)s <> 'vector' OR by_vector.id IS NOT NULL)
  AND (%(mode)s <> 'keyword' OR by_keyword.id IS NOT NULL)
ORDER BY score DESC, id
LIMIT %(limit)s
"""  # noqa: S608


async def search_docs(
    conn: Conn,
    question: str,
    vector: list[float],
    *,
    limit: int = 5,
    mode: Mode = "hybrid",
    collection: str = "playwright",
    keyword_weight: float = KEYWORD_WEIGHT,
) -> list[DictRow]:
    cursor = await conn.execute(
        _DOCS_SQL,
        {
            "words": split_identifiers(question),
            "vector": to_vector(vector),
            "collection": collection,
            "mode": mode,
            "keyword_weight": keyword_weight,
            "limit": limit,
        },
    )
    return await cursor.fetchall()


_FAILURES_SQL = f"""
WITH pool AS (
    SELECT failure_groups.id, embedding, words
    FROM failure_groups JOIN runs ON runs.id = failure_groups.run_id
    WHERE runs.project_id = %(project)s AND confirmed_cause IS NOT NULL AND failure_groups.id <> %(group)s
), {_RANKINGS}
SELECT failure_groups.id, title, confirmed_cause, confirmed_note, by_vector.similarity::float AS similarity
FROM by_vector LEFT JOIN by_keyword USING (id) JOIN failure_groups USING (id)
ORDER BY 1.0 / ({RRF_K} + by_vector.position) + coalesce({KEYWORD_WEIGHT} / ({RRF_K} + by_keyword.position), 0) DESC, id
LIMIT %(limit)s
"""  # noqa: S608


async def similar_failures(conn: Conn, project_id: int, group_id: int, signature: str, limit: int = 3) -> list[DictRow]:
    """Earlier failures of the same project whose cause a person has confirmed."""
    cursor = await conn.execute("SELECT embedding::text AS vector FROM failure_groups WHERE id = %s", (group_id,))
    row = await cursor.fetchone()
    if row is None:
        return []
    cursor = await conn.execute(
        _FAILURES_SQL,
        {
            "project": project_id,
            "group": group_id,
            "vector": row["vector"],
            "words": signature[:2_000],
            "limit": limit,
        },
    )
    return await cursor.fetchall()
