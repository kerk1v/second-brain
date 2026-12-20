"""Local CPU embedding and reranking models (ADR 0029 / ADR 0030).

FastEmbed/ONNX Runtime is imported lazily so the API can start and tests can
inject a fake runtime even where ONNX wheels are unavailable. No network calls
are made by this module except the one-time model download performed by
fastembed into the configured cache directory.
"""

from __future__ import annotations

import asyncio
import os
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from app.ai.registry import (
    LOCAL_EMBEDDING_DIMENSIONS,
    LOCAL_EMBEDDING_MODEL,
    LOCAL_RERANK_MODEL,
    LOCAL_RERANK_SOURCE,
)

E5_QUERY_PREFIX = "query: "
E5_PASSAGE_PREFIX = "passage: "
_EMBEDDING_SOURCE = "Xenova/multilingual-e5-small"
_EMBEDDING_SOURCE_FILE = "onnx/model_quantized.onnx"


class LocalModelError(Exception):
    """Raised when a local model cannot be loaded or fails inference."""


class LocalModelRuntimeProtocol(Protocol):
    def embed_texts(self, texts: list[str], model: str) -> list[list[float]]: ...

    def rerank(self, query: str, documents: list[str], model: str) -> list[float]: ...


_register_lock = threading.Lock()
_custom_models_registered = False


def _register_custom_embedding_model() -> None:
    global _custom_models_registered
    if _custom_models_registered:
        return
    with _register_lock:
        if _custom_models_registered:
            return
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType

        existing = {item["model"] for item in TextEmbedding.list_supported_models()}
        if LOCAL_EMBEDDING_MODEL not in existing:
            TextEmbedding.add_custom_model(
                model=LOCAL_EMBEDDING_MODEL,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=_EMBEDDING_SOURCE),
                dim=LOCAL_EMBEDDING_DIMENSIONS,
                model_file=_EMBEDDING_SOURCE_FILE,
            )
        _custom_models_registered = True


class LocalModelRuntime:
    """Lazy fastembed-backed CPU runtime for the two local models."""

    def __init__(self, settings: Any | None = None) -> None:
        self.cache_dir: str | None = (
            getattr(settings, "local_model_cache_dir", None) if settings is not None else None
        )
        if self.cache_dir:
            # huggingface_hub/xet write logs and metadata under HF_HOME; keep it
            # on the writable model volume for read-only root filesystems.
            os.environ.setdefault("HF_HOME", str(Path(self.cache_dir).parent / "huggingface"))
        self._lock = threading.Lock()
        self._embedder: Any | None = None
        self._reranker: Any | None = None

    def _get_embedder(self) -> Any:
        if self._embedder is not None:
            return self._embedder
        with self._lock:
            if self._embedder is not None:
                return self._embedder
            try:
                _register_custom_embedding_model()
                from fastembed import TextEmbedding

                self._embedder = TextEmbedding(
                    model_name=LOCAL_EMBEDDING_MODEL, cache_dir=self.cache_dir
                )
            except Exception as exc:  # noqa: BLE001
                raise LocalModelError(f"Local embedding model unavailable: {exc}") from exc
            return self._embedder

    def _get_reranker(self) -> Any:
        if self._reranker is not None:
            return self._reranker
        with self._lock:
            if self._reranker is not None:
                return self._reranker
            try:
                from fastembed.rerank.cross_encoder import TextCrossEncoder

                self._reranker = TextCrossEncoder(
                    model_name=LOCAL_RERANK_SOURCE, cache_dir=self.cache_dir
                )
            except Exception as exc:  # noqa: BLE001
                raise LocalModelError(f"Local rerank model unavailable: {exc}") from exc
            return self._reranker

    def embed_texts(self, texts: list[str], model: str) -> list[list[float]]:
        if model != LOCAL_EMBEDDING_MODEL:
            raise LocalModelError(f"Unsupported local embedding model {model!r}")
        if not texts:
            return []
        embedder = self._get_embedder()
        try:
            raw = list(embedder.embed(texts))
        except Exception as exc:  # noqa: BLE001
            raise LocalModelError(f"Local embedding failed: {exc}") from exc
        vectors: list[list[float]] = []
        for item in raw:
            vector = [float(value) for value in item]
            if len(vector) != LOCAL_EMBEDDING_DIMENSIONS:
                raise LocalModelError(
                    f"Local embedding returned {len(vector)} dimensions, "
                    f"expected {LOCAL_EMBEDDING_DIMENSIONS}"
                )
            vectors.append(vector)
        if len(vectors) != len(texts):
            raise LocalModelError("Local embedding returned an unexpected vector count")
        return vectors

    def rerank(self, query: str, documents: list[str], model: str) -> list[float]:
        if model != LOCAL_RERANK_MODEL:
            raise LocalModelError(f"Unsupported local rerank model {model!r}")
        if not documents:
            return []
        reranker = self._get_reranker()
        try:
            raw = list(reranker.rerank(query, documents))
        except Exception as exc:  # noqa: BLE001
            raise LocalModelError(f"Local rerank failed: {exc}") from exc
        scores = [float(value) for value in raw]
        if len(scores) != len(documents):
            raise LocalModelError("Local rerank returned an unexpected score count")
        return scores


@lru_cache(maxsize=8)
def _cached_runtime(cache_dir: str | None) -> LocalModelRuntime:
    class _CacheSettings:
        local_model_cache_dir = cache_dir

    return LocalModelRuntime(_CacheSettings())


def default_local_runtime(settings: Any | None) -> LocalModelRuntime:
    cache_dir = getattr(settings, "local_model_cache_dir", None) if settings is not None else None
    return _cached_runtime(cache_dir)


def _resolve_runtime(runtime: Any | None, settings: Any | None) -> Any:
    if runtime is not None:
        return runtime
    return default_local_runtime(settings)


async def embed_local_texts(
    texts: list[str],
    *,
    model: str = LOCAL_EMBEDDING_MODEL,
    runtime: Any | None = None,
    settings: Any | None = None,
) -> list[list[float]]:
    runner = _resolve_runtime(runtime, settings)
    return await asyncio.to_thread(runner.embed_texts, texts, model)


async def rerank_local_documents(
    query: str,
    documents: list[str],
    *,
    model: str = LOCAL_RERANK_MODEL,
    runtime: Any | None = None,
    settings: Any | None = None,
) -> list[float]:
    runner = _resolve_runtime(runtime, settings)
    return await asyncio.to_thread(runner.rerank, query, documents, model)


def with_e5_prefix(role: str, text: str) -> str:
    prefix = E5_QUERY_PREFIX if role == "query" else E5_PASSAGE_PREFIX
    return prefix + text
