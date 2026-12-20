"""Thread-safe semantic search adapter with timeout, validation, and cosine ranking."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
import sqlite3
import time
from typing import Callable

import numpy as np
import requests

from koha_ai import rules
from koha_ai.semantic.providers import EmbeddingProvider


class SemanticUnavailable(Exception):
    """Raised when the semantic service is unavailable, times out, or fails validation."""

    def __init__(self, code: str, latency_ms: int = 0):
        super().__init__(code)
        self.code = code
        self.latency_ms = latency_ms


@dataclass
class SemanticResult:
    """Standardized semantic retrieval output."""

    hits: list[tuple[int, float]]
    confidence: float
    model_version: str
    latency_ms: int


class SemanticSearchAdapter:
    """connection is a callable, so each request thread can bring its own database handle."""

    def __init__(
        self,
        connection: Callable[[], sqlite3.Connection],
        provider: EmbeddingProvider,
        timeout_s: float = 1.5,
    ):
        self.connection = connection
        self.provider = provider
        self.timeout_s = float(timeout_s)
        self._index: tuple[object, np.ndarray, np.ndarray] = (
            None,
            np.array([], dtype=np.int64),
            np.empty((0, 0), dtype=np.float32),
        )
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="embed")

    def _load_index(self, model_version: str) -> tuple[np.ndarray, np.ndarray]:
        con = self.connection()
        row = con.execute(
            "SELECT COUNT(*), MAX(updated_at) FROM vector_index WHERE model_name = ?",
            (model_version,),
        ).fetchone()
        stamp = (model_version, row[0] if row else 0, row[1] if row else None)
        cached, ids, matrix = self._index
        if stamp != cached:
            rows = con.execute(
                "SELECT biblionumber, embedding FROM vector_index WHERE model_name = ? "
                "ORDER BY biblionumber",
                (model_version,),
            ).fetchall()
            if not rows:
                ids = np.array([], dtype=np.int64)
                matrix = np.empty((0, 0), dtype=np.float32)
            else:
                ids = np.array([int(r[0]) for r in rows], dtype=np.int64)
                matrix = np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in rows])
            self._index = (stamp, ids, matrix)
        return ids, matrix

    def search(self, raw_query: str, top_k: int = 100) -> SemanticResult:
        """Validate, mask, embed query, and score against the vector index."""
        cleaned = rules.validate_query(raw_query)
        masked = rules.mask_personal_data(cleaned)

        t0 = time.perf_counter()
        ids, matrix = self._load_index(self.provider.model_version)
        if len(ids) == 0:
            raise SemanticUnavailable("empty_index", int((time.perf_counter() - t0) * 1000))

        future = self._pool.submit(self.provider.embed, [masked])
        try:
            raw_vec = future.result(timeout=self.timeout_s)
        except FutureTimeout as exc:
            raise SemanticUnavailable(
                "timeout", int((time.perf_counter() - t0) * 1000)
            ) from exc
        except PermissionError as exc:
            raise SemanticUnavailable(
                "auth", int((time.perf_counter() - t0) * 1000)
            ) from exc
        except requests.Timeout as exc:
            raise SemanticUnavailable(
                "timeout", int((time.perf_counter() - t0) * 1000)
            ) from exc
        except requests.RequestException as exc:
            raise SemanticUnavailable(
                "unavailable", int((time.perf_counter() - t0) * 1000)
            ) from exc
        except Exception as exc:
            raise SemanticUnavailable(
                "unavailable", int((time.perf_counter() - t0) * 1000)
            ) from exc

        latency_ms = int((time.perf_counter() - t0) * 1000)

        # Validate vector shape and numeric finiteness (D-04 fix: convert first)
        try:
            vec = np.asarray(raw_vec, dtype=np.float32)
        except (TypeError, ValueError) as exc:
            raise SemanticUnavailable("bad_response", latency_ms) from exc

        expected_dim = matrix.shape[1]
        if vec.ndim != 2 or vec.shape != (1, expected_dim):
            raise SemanticUnavailable("bad_response", latency_ms)
        if not bool(np.all(np.isfinite(vec))):
            raise SemanticUnavailable("bad_response", latency_ms)

        norm = float(np.linalg.norm(vec[0]))
        if norm <= 1e-9:
            raise SemanticUnavailable("bad_response", latency_ms)
        q_unit = vec[0] / norm

        scores = matrix @ q_unit
        if not bool(np.all(np.isfinite(scores))):
            raise SemanticUnavailable("bad_response", latency_ms)

        k = min(int(top_k), len(ids))
        top_idx = np.argsort(-scores, kind="stable")[:k]
        hits = [(int(ids[idx]), float(scores[idx])) for idx in top_idx]
        confidence = hits[0][1] if hits else 0.0
        return SemanticResult(
            hits=hits,
            confidence=confidence,
            model_version=self.provider.model_version,
            latency_ms=latency_ms,
        )
