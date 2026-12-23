"""An experiment that did not make it into the product: a second, slower look at search results.

A cross-encoder reads the question and a text together. `retrieval_eval.py` measures what that brings.
"""

import asyncio
from pathlib import Path

import numpy as np

from faultnote.ai.onnx_model import OnnxModel


class CrossEncoder:
    """ms-marco-MiniLM-L-6-v2 with 8-bit weights. It scores every candidate, so keep the list short."""

    def __init__(self, models_dir: Path) -> None:
        self._model = OnnxModel(models_dir / "ms-marco-MiniLM-L-6-v2", 512)

    async def order(self, question: str, texts: list[str]) -> list[int]:
        """Positions of the texts, best match first."""
        return await asyncio.to_thread(self.order_now, question, texts)

    def order_now(self, question: str, texts: list[str]) -> list[int]:
        if not texts:
            return []
        scores = self._model.run([(question, text) for text in texts]).values.reshape(-1)
        return [int(position) for position in np.argsort(-scores)]
