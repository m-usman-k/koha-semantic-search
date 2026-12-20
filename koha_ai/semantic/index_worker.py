"""Incremental vector index synchronization worker."""

from datetime import datetime, timezone
import hashlib
import sqlite3

import numpy as np

from koha_ai.semantic.providers import EmbeddingProvider


def _content_hash(title: str, author: str, abstract: str) -> str:
    payload = f"{title}\n{author}\n{abstract}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def sync(
    con: sqlite3.Connection,
    provider: EmbeddingProvider,
    batch_size: int = 64,
) -> int:
    """Embed only new or modified bibliographic records into vector_index."""
    model_name = provider.model_version
    existing = {
        int(r[0]): r[1]
        for r in con.execute(
            "SELECT biblionumber, content_hash FROM vector_index WHERE model_name = ?",
            (model_name,),
        ).fetchall()
    }
    rows = con.execute(
        "SELECT biblionumber, title, author, abstract FROM biblio ORDER BY biblionumber"
    ).fetchall()

    to_embed: list[tuple[int, str, str]] = []
    for bib, title, author, abstract in rows:
        c_hash = _content_hash(title, author, abstract)
        if existing.get(int(bib)) != c_hash:
            text = f"{title}. {abstract}".strip() if abstract else title
            to_embed.append((int(bib), c_hash, text))

    if not to_embed:
        return 0

    now = datetime.now(timezone.utc).isoformat()
    dim = None
    for i in range(0, len(to_embed), batch_size):
        chunk = to_embed[i : i + batch_size]
        vecs = provider.embed([item[2] for item in chunk])
        if dim is None:
            dim = int(vecs.shape[1])
            con.execute(
                "INSERT OR REPLACE INTO model_version (model_name, dimension, created_at) "
                "VALUES (?, ?, ?)",
                (model_name, dim, now),
            )
        for (bib, c_hash, _), vec in zip(chunk, vecs):
            blob = np.asarray(vec, dtype=np.float32).tobytes()
            con.execute(
                """
                INSERT OR REPLACE INTO vector_index
                (biblionumber, model_name, content_hash, embedding, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (bib, model_name, c_hash, sqlite3.Binary(blob), now),
            )
    con.commit()
    return len(to_embed)
