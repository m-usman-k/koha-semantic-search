"""Embedding providers behind a single Protocol interface."""

import hashlib
from pathlib import Path
import re
from typing import Protocol

import numpy as np
import onnxruntime as ort
import requests
from tokenizers import Tokenizer

from koha_ai.config import Settings

_WORD_RE = re.compile(r"[A-Za-z0-9]+")


class EmbeddingProvider(Protocol):
    """Protocol implemented by every embedding backend."""

    model_version: str

    def embed(self, texts: list[str]) -> np.ndarray:
        """Return one L2-normalised float32 vector per input text."""


class LocalOnnxProvider:
    """CPU ONNX Runtime provider for all-MiniLM-L6-v2."""

    def __init__(self, model_dir: Path, model_version: str = "all-MiniLM-L6-v2@1110a24"):
        self.model_version = model_version
        onnx_path = Path(model_dir) / "model.onnx"
        tok_path = Path(model_dir) / "tokenizer.json"
        if not onnx_path.exists() or not tok_path.exists():
            raise FileNotFoundError(
                f"Missing ONNX model or tokenizer in {model_dir}. Run `python -m scripts.get_data`."
            )
        self._tokenizer = Tokenizer.from_file(str(tok_path))
        self._tokenizer.enable_truncation(max_length=256)
        self._tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        sess_opts = ort.SessionOptions()
        sess_opts.inter_op_num_threads = 1
        sess_opts.intra_op_num_threads = 2
        self._session = ort.InferenceSession(
            str(onnx_path), sess_options=sess_opts, providers=["CPUExecutionProvider"]
        )
        self._input_names = {inp.name for inp in self._session.get_inputs()}

    def embed(self, texts: list[str]) -> np.ndarray:
        """Encode texts to L2-normalised 384-d float32 embeddings."""
        if not texts:
            return np.empty((0, 384), dtype=np.float32)
        encoded = self._tokenizer.encode_batch(texts)
        input_ids = np.array([e.ids for e in encoded], dtype=np.int64)
        attention_mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        feeds: dict[str, np.ndarray] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        if "token_type_ids" in self._input_names:
            feeds["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

        outputs = self._session.run(None, feeds)
        token_embeddings = outputs[0]  # (batch, seq_len, hidden)
        mask_expanded = attention_mask[:, :, None].astype(np.float32)
        summed = np.sum(token_embeddings * mask_expanded, axis=1)
        counts = np.clip(mask_expanded.sum(axis=1), a_min=1e-9, a_max=None)
        pooled = summed / counts
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        norms = np.clip(norms, a_min=1e-12, a_max=None)
        return (pooled / norms).astype(np.float32)


class HttpProvider:
    """HTTP client for the standalone embed_service.py microservice."""

    def __init__(self, embed_url: str, api_key: str, timeout_s: float = 1.5):
        self.embed_url = embed_url
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.model_version = "all-MiniLM-L6-v2@1110a24"

    def embed(self, texts: list[str]) -> np.ndarray:
        resp = requests.post(
            self.embed_url,
            json={"texts": texts},
            headers={"X-API-Key": self.api_key},
            timeout=self.timeout_s,
        )
        if resp.status_code in (401, 403):
            raise PermissionError("auth")
        resp.raise_for_status()
        payload = resp.json()
        if "model_version" in payload:
            self.model_version = str(payload["model_version"])
        vecs = np.asarray(payload["embeddings"], dtype=np.float32)
        return vecs


class HashProvider:
    """Deterministic feature-hashing bag-of-words fallback provider (256-d, no ML)."""

    model_version = "hash-bow-256"

    def embed(self, texts: list[str]) -> np.ndarray:
        mat = np.zeros((len(texts), 256), dtype=np.float32)
        for i, text in enumerate(texts):
            for tok in _WORD_RE.findall(text.lower()):
                bucket = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16) % 256
                mat[i, bucket] += 1.0
            norm = float(np.linalg.norm(mat[i]))
            if norm > 0:
                mat[i] /= norm
        return mat


def make_provider(s: Settings) -> EmbeddingProvider:
    """Factory selecting the configured embedding provider."""
    if s.provider == "http":
        return HttpProvider(s.embed_url, s.embed_api_key, s.timeout_s)
    if s.provider == "local":
        return LocalOnnxProvider(s.model_dir)
    if s.provider == "hash":
        return HashProvider()
    raise ValueError("EMBED_PROVIDER must be http, local or hash")
