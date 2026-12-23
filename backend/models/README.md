# Models in this repository

| Folder | Model | Used for | License |
| --- | --- | --- | --- |
| `backend/models/all-MiniLM-L6-v2` | [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), 8-bit ONNX file by [Xenova](https://huggingface.co/Xenova/all-MiniLM-L6-v2) | Embeddings | Apache 2.0 |
| `backend/evals/models/ms-marco-MiniLM-L-6-v2` | [cross-encoder/ms-marco-MiniLM-L-6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-6-v2), ONNX file by Xenova, reduced to 8 bits for this project | An experiment in `evals/` | Apache 2.0 |

They are small enough for Git (23 MB each), so FaultNote runs without a download and without a key.

SHA-256 of the embedding model: `afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1`
