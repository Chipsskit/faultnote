"""Runs a small Transformer from a file. The embedder and the reranker both use it."""

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class Output:
    values: NDArray[np.float32]
    mask: NDArray[np.int64]  # 1 for a real token, 0 for padding


class OnnxModel:
    def __init__(self, directory: Path, max_tokens: int) -> None:
        self._directory = directory
        self._max_tokens = max_tokens

    # Loading takes a moment, so both parts wait until the first use.
    @cached_property
    def _session(self) -> Any:
        import onnxruntime

        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        return onnxruntime.InferenceSession(str(self._directory / "model.onnx"), options)

    @cached_property
    def _tokenizer(self) -> Any:
        from tokenizers import Tokenizer

        return Tokenizer.from_file(str(self._directory / "tokenizer.json")).compile()

    def run(self, inputs: list[str] | list[tuple[str, str]]) -> Output:
        from tokenizers import Padding, Truncation

        # The tokenizer file carries its own limits (128 tokens, always padded), so both are set here.
        encoded = self._tokenizer.encode_batch(
            inputs, padding=Padding(), truncation=Truncation(max_length=self._max_tokens)
        )
        mask = np.array([item.attention_mask for item in encoded], dtype=np.int64)
        values = self._session.run(
            None,
            {
                "input_ids": np.array([item.ids for item in encoded], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.array([item.type_ids for item in encoded], dtype=np.int64),
            },
        )[0]
        return Output(values, mask)
