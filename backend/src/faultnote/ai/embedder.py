"""Text to vectors, on this machine. No key, no network, 23 MB of model."""

import asyncio
from pathlib import Path
from typing import Protocol

import numpy as np

from faultnote.ai.onnx_model import OnnxModel

DIMENSIONS = 384
MAX_TOKENS = 256  # longer texts are cut here, as the model's authors recommend
BATCH = 16


class Embedder(Protocol):
    """Anything with this method will do. Tests use a simple stand-in."""

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class MiniLmEmbedder:
    """all-MiniLM-L6-v2 with 8-bit weights."""

    def __init__(self, models_dir: Path) -> None:
        self._model = OnnxModel(models_dir / "all-MiniLM-L6-v2", MAX_TOKENS)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """The model blocks a CPU core, so it runs in a thread and the server keeps answering."""
        return await asyncio.to_thread(self.embed_now, texts)

    def embed_now(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH):
            vectors.extend(self._embed_batch(texts[start : start + BATCH]))
        return vectors

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        output = self._model.run(texts)  # one vector for each token: (texts, tokens, 384)
        # Mean pooling: average the real tokens and leave out the padding.
        weights = output.mask[:, :, None].astype(np.float32)
        sentences = (output.values * weights).sum(axis=1) / weights.sum(axis=1)
        # Length 1, so the dot product of two vectors is their cosine similarity.
        sentences /= np.linalg.norm(sentences, axis=1, keepdims=True)
        return [[float(number) for number in row] for row in sentences]
