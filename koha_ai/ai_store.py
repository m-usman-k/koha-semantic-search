"""Persistence for AI search results, feedback, event logs, and librarian review."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Callable


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def hash_query(query: str) -> str:
    """Return a short SHA-256 hex digest of the query for privacy-safe logging."""
    return hashlib.sha256(query.encode("utf-8")).hexdigest()[:12]


class AIStore:
    """Manages AI-support tables and JSONL event logs."""

    def __init__(
        self,
        connection_factory: Callable[[], sqlite3.Connection],
        log_path: Path | None = None,
    ):
        self._conn_factory = connection_factory
        self._log_path = log_path

    def record_search(
        self,
        request_id: str,
        raw_query: str,
        masked_query: str,
        status: str,
        confidence: float | None,
        model_version: str | None,
        latency_ms: int,
        top_ids: list[int],
        error_code: str | None = None,
        review_status: str = "none",
    ) -> None:
        """Store AI search outcome in SQLite and append a privacy-safe JSONL event."""
        q_sha = hash_query(raw_query)
        now = utc_now_iso()
        con = self._conn_factory()
        con.execute(
            """
            INSERT OR REPLACE INTO ai_search_result
            (request_id, query_sha, masked_query, status, confidence, model_version,
             latency_ms, top_ids_json, review_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_id,
                q_sha,
                masked_query,
                status,
                confidence,
                model_version,
                int(latency_ms),
                json.dumps(top_ids),
                review_status,
                now,
            ),
        )
        con.execute(
            """
            INSERT INTO ai_event_log
            (request_id, event_type, error_code, latency_ms, query_sha, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (request_id, status, error_code, int(latency_ms), q_sha, now),
        )
        con.commit()

        if self._log_path is not None:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            event = {
                "time": now,
                "request_id": request_id,
                "event": status,
                "latency_ms": int(latency_ms),
                "error_code": error_code,
                "query_sha": q_sha,
                "output": top_ids,
                "confidence": round(confidence, 4) if confidence is not None else None,
                "model_version": model_version,
            }
            with self._log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event) + "\n")

    def save_feedback(
        self,
        request_id: str,
        biblionumber: int,
        rating: str,
        reason: str = "",
        comment: str = "",
    ) -> None:
        """Persist patron feedback on an AI-assisted search result."""
        con = self._conn_factory()
        con.execute(
            """
            INSERT INTO ai_feedback (request_id, biblionumber, rating, reason, comment, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (request_id, int(biblionumber), rating, reason, comment, utc_now_iso()),
        )
        con.commit()

    def pending_reviews(self) -> list[dict]:
        """List low-confidence AI suggestions awaiting librarian review."""
        con = self._conn_factory()
        rows = con.execute(
            """
            SELECT request_id, masked_query, confidence, model_version, top_ids_json, created_at
            FROM ai_search_result
            WHERE review_status = 'pending'
            ORDER BY created_at DESC
            """
        ).fetchall()
        return [
            {
                "request_id": r[0],
                "masked_query": r[1],
                "confidence": r[2],
                "model_version": r[3],
                "top_ids": json.loads(r[4]),
                "created_at": r[5],
            }
            for r in rows
        ]

    def decide_review(self, request_id: str, decision: str, reviewer: str) -> None:
        """Record a librarian review decision (accept / reject / correct)."""
        con = self._conn_factory()
        con.execute(
            """
            UPDATE ai_search_result
            SET review_status = ?, reviewer = ?, reviewed_at = ?
            WHERE request_id = ?
            """,
            (decision, reviewer, utc_now_iso(), request_id),
        )
        con.commit()
