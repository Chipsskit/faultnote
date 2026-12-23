"""The real model, from its file. It is small enough to run in every test run."""

import math

import pytest

from faultnote.ai.embedder import DIMENSIONS, MiniLmEmbedder
from faultnote.config import BACKEND_DIR


@pytest.fixture(scope="module")
def embedder() -> MiniLmEmbedder:
    return MiniLmEmbedder(BACKEND_DIR / "models")


def similarity(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


async def test_vectors_have_the_right_size_and_length_one(embedder: MiniLmEmbedder) -> None:
    [vector] = await embedder.embed(["The button is missing"])
    assert len(vector) == DIMENSIONS
    assert math.sqrt(similarity(vector, vector)) == pytest.approx(1, abs=1e-3)


async def test_the_same_meaning_is_closer_than_the_same_words(embedder: MiniLmEmbedder) -> None:
    missing, not_found, unrelated = await embedder.embed(
        ["The button is missing", "The element could not be found", "The button is blue and the sky is too"]
    )
    assert similarity(missing, not_found) > similarity(unrelated, not_found)


async def test_padding_hardly_changes_a_vector(embedder: MiniLmEmbedder) -> None:
    [alone] = await embedder.embed(["timeout"])
    together = await embedder.embed(["timeout", "a much longer text " * 20])
    assert similarity(alone, together[0]) > 0.98


async def test_more_texts_than_one_batch_keep_their_order(embedder: MiniLmEmbedder) -> None:
    vectors = await embedder.embed([f"text number {i}" for i in range(20)])
    [again] = await embedder.embed(["text number 18"])
    scores = [similarity(vector, again) for vector in vectors]
    assert scores.index(max(scores)) == 18
