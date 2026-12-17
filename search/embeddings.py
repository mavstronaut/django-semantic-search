"""Text embedding backends.

The app talks to an ``Embedder``; which one is used comes from the
``EMBEDDING_BACKEND`` setting:

* ``fastembed``: ``BAAI/bge-small-en-v1.5`` (384 dimensions) through ONNX
  Runtime. It runs on a laptop CPU and needs no PyTorch, which keeps the
  Docker image small.
* ``hashing``: a deterministic bag-of-words vector. It has no notion of
  meaning, but it is instant and needs no download, so the tests and CI use it.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol

import numpy as np
from django.conf import settings

EMBEDDING_DIMENSIONS = 384

_TOKEN = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    name: str
    dimensions: int

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray: ...

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray: ...


def _normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (vectors / norms).astype(np.float32)


class FastEmbedEmbedder:
    """Sentence embeddings from a small ONNX model, loaded on first use."""

    dimensions = EMBEDDING_DIMENSIONS

    def __init__(self, model_name: str, cache_dir: str | None = None) -> None:
        from fastembed import TextEmbedding  # imported lazily: it loads ONNX Runtime

        self.name = model_name
        self._model = TextEmbedding(model_name=model_name, cache_dir=cache_dir)

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray:
        # bge's optional query instruction ("Represent this sentence for searching
        # relevant passages: ") scored worse on eval/, so queries go in as typed.
        return _normalize(np.array(list(self._model.query_embed(list(texts)))))

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        return _normalize(np.array(list(self._model.passage_embed(list(texts), batch_size=32))))


class HashingEmbedder:
    """Signed feature hashing of lowercase words. Deterministic, no model."""

    name = "hashing"
    dimensions = EMBEDDING_DIMENSIONS

    def _embed(self, texts: Sequence[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), self.dimensions), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in _TOKEN.findall(text.lower()):
                digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
                value = int.from_bytes(digest, "little")
                sign = 1.0 if value & 1 else -1.0
                vectors[row, (value >> 1) % self.dimensions] += sign
        return _normalize(vectors)

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed(texts)

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed(texts)


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    backend = settings.EMBEDDING_BACKEND
    if backend == "hashing":
        return HashingEmbedder()
    if backend == "fastembed":
        return FastEmbedEmbedder(settings.EMBEDDING_MODEL, settings.EMBEDDING_CACHE_DIR)
    raise ValueError(f"Unknown EMBEDDING_BACKEND {backend!r}; use 'fastembed' or 'hashing'.")


def embed_query(text: str) -> np.ndarray:
    return get_embedder().embed_queries([text])[0]
