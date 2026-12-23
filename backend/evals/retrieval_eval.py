"""Does the search find the right section of the docs?

Every question in `data/questions.json` lists the sections that answer it. The lists were made by
pooling: the top 5 of each search mode were read, and every section that answers the question was kept.
Settings are chosen on the `dev` half. The `test` half only confirms them.
"""

import json
import time
from pathlib import Path
from statistics import median
from typing import Any

from evals.reranker import CrossEncoder
from evals.scoring import mean_reciprocal_rank, recall_at
from faultnote.ai.ask import one_per_section
from faultnote.ai.knowledge import read_docs, store_docs
from faultnote.services import Services
from faultnote.store.search import CANDIDATES, Mode, search_docs
from faultnote.text import split_identifiers

HERE = Path(__file__).parent
QUESTIONS = HERE / "data" / "questions.json"
DEPTH = 10


def load_questions() -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    return questions


def _rank(urls: list[str], answers: list[str]) -> int | None:
    """The position of the first right section."""
    for position, url in enumerate(urls, start=1):
        if url.rsplit("/", 1)[-1] in answers:
            return position
    return None


def _numbers(
    name: str, ranks: list[int | None], questions: list[dict[str, Any]], seconds: list[float]
) -> dict[str, Any]:
    row: dict[str, Any] = {"name": name, "questions": len(ranks), "median_ms": round(median(seconds) * 1000, 1)}
    for split in ("all", "dev", "test"):
        part = [rank for rank, item in zip(ranks, questions, strict=True) if split in ("all", item["split"])]
        row[split] = {
            "recall_1": recall_at(part, 1),
            "recall_3": recall_at(part, 3),
            "recall_5": recall_at(part, 5),
            "mrr_10": mean_reciprocal_rank(part),
        }
    row["missed"] = [item["question"] for rank, item in zip(ranks, questions, strict=True) if not rank or rank > 5]
    a, d, t = row["all"], row["dev"], row["test"]
    print(
        f"{name:34} recall@1 {a['recall_1']:.0%}  recall@5 {a['recall_5']:.0%}  MRR {a['mrr_10']:.2f}   "
        f"(dev {d['recall_5']:.0%} / {d['mrr_10']:.2f}, test {t['recall_5']:.0%} / {t['mrr_10']:.2f})  "
        f"{row['median_ms']} ms",
        flush=True,
    )
    return row


async def _measure(name: str, search: Any, questions: list[dict[str, Any]]) -> dict[str, Any]:
    ranks, seconds = [], []
    for item in questions:
        started = time.perf_counter()
        found = await search(item["question"])
        seconds.append(time.perf_counter() - started)
        ranks.append(_rank([row["url"] for row in found], item["answers"]))
    return _numbers(name, ranks, questions, seconds)


# What Postgres offers by itself. It counts words, and does not know which words are rare.
_TS_RANK = """
SELECT url FROM doc_chunks,
       CAST(replace(plainto_tsquery('english', %s)::text, '&', '|') AS tsquery) AS query
WHERE collection = 'playwright' AND words @@ query
ORDER BY ts_rank_cd(words, query, 1) DESC, id LIMIT 30
"""


async def run_retrieval(services: Services) -> dict[str, Any]:
    questions = load_questions()
    settings = services.settings
    docs = settings.knowledge_dir / "playwright"
    await store_docs(services.pool, services.embedder, read_docs(docs))
    assistant = services.docs
    reranker = CrossEncoder(HERE / "models")

    async def by_mode(question: str, mode: Mode) -> Any:
        return await assistant.search(question, DEPTH, mode)

    async def equal_weights(question: str) -> Any:
        [vector] = await services.embedder.embed([question])
        async with services.pool.connection() as conn:
            found = await search_docs(conn, question, vector, limit=3 * DEPTH, keyword_weight=1.0)
        return one_per_section(found)[:DEPTH]

    async def with_reranker(question: str) -> Any:
        found = await assistant.search(question, CANDIDATES)
        order = await reranker.order(question, [row["content"] for row in found])
        return [found[position] for position in order][:DEPTH]

    async def postgres_ranking(question: str) -> Any:
        async with services.pool.connection() as conn:
            rows = await (await conn.execute(_TS_RANK, (split_identifiers(question),))).fetchall()
        return [{"url": url} for url in dict.fromkeys(row["url"] for row in rows)][:DEPTH]

    modes = [
        await _measure("keyword (Postgres ts_rank)", postgres_ranking, questions),
        await _measure("keyword (BM25)", lambda q: by_mode(q, "keyword"), questions),
        await _measure("vector", lambda q: by_mode(q, "vector"), questions),
        await _measure("hybrid, equal weights", equal_weights, questions),
        await _measure("hybrid, keywords count 0.2", lambda q: by_mode(q, "hybrid"), questions),
        await _measure("the same, then the reranker", with_reranker, questions),
    ]

    sizes = []
    for chars, overlap in ((400, 80), (1_200, 0), (1_200, 200), (2_400, 200)):
        name = f"experiment-{chars}-{overlap}"
        chunks = read_docs(docs, chars, overlap)
        await store_docs(services.pool, services.embedder, chunks, name)

        async def by_size(question: str, collection: str = name) -> Any:
            [vector] = await services.embedder.embed([question])
            async with services.pool.connection() as conn:
                found = await search_docs(conn, question, vector, limit=3 * DEPTH, collection=collection)
            return one_per_section(found)[:DEPTH]

        row = await _measure(f"{chars} characters, {overlap} overlap", by_size, questions)
        sizes.append({**row, "chunks": len(chunks)})
        async with services.pool.connection() as conn:
            await conn.execute("DELETE FROM doc_chunks WHERE collection = %s", (name,))
    return {"modes": modes, "chunk_sizes": sizes}
