"""Read-only Koha catalogue access and FTS5 keyword search (V0 baseline)."""

import re
import sqlite3
from typing import Callable

from koha_ai import rules

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
    "he", "in", "is", "it", "its", "of", "on", "that", "the", "to", "was",
    "were", "will", "with", "what", "which", "who", "whom", "how", "why",
    "when", "where", "do", "does", "did", "can", "could", "should", "would",
    "about", "into", "or", "if", "their", "they", "this", "these", "those",
}

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


def tokenize_fts_terms(query: str) -> list[str]:
    """Extract clean alphanumeric tokens for FTS5, removing stopwords when others remain."""
    raw = [t.lower() for t in _TOKEN_RE.findall(query)]
    filtered = [t for t in raw if t not in _STOPWORDS]
    return filtered if filtered else raw


class Catalog:
    """Read-only repository for Koha biblio, items, borrowers, and FTS5 keyword search."""

    def __init__(self, connection_factory: Callable[[], sqlite3.Connection]):
        self._conn_factory = connection_factory

    def known_ids(self) -> set[int]:
        """Return all valid biblionumbers in the Koha catalogue."""
        con = self._conn_factory()
        rows = con.execute("SELECT biblionumber FROM biblio").fetchall()
        return {int(r[0]) for r in rows}

    def get_titles(self, biblionumbers: list[int] | None = None) -> dict[int, str]:
        """Return a mapping of biblionumber -> title."""
        con = self._conn_factory()
        if biblionumbers is None:
            rows = con.execute("SELECT biblionumber, title FROM biblio").fetchall()
        else:
            if not biblionumbers:
                return {}
            placeholders = ",".join("?" for _ in biblionumbers)
            rows = con.execute(
                f"SELECT biblionumber, title FROM biblio WHERE biblionumber IN ({placeholders})",
                list(biblionumbers),
            ).fetchall()
        return {int(r[0]): str(r[1]) for r in rows}

    def keyword_search(
        self, query: str, limit: int = 100, mode: str = "or"
    ) -> list[tuple[int, float]]:
        """Execute deterministic SQLite FTS5 BM25 search ('or' or 'and' mode)."""
        terms = tokenize_fts_terms(query)
        if not terms:
            return []

        joiner = " AND " if mode.lower() == "and" else " OR "
        # Quote each term so reserved FTS keywords like NOT/NEAR/OR never break syntax
        fts_expr = joiner.join(f'"{t}"' for t in terms[:32])

        con = self._conn_factory()
        sql = (
            "SELECT biblionumber, -bm25(biblio_fts) AS score "
            "FROM biblio_fts "
            "WHERE biblio_fts MATCH ? "
            "ORDER BY score DESC, biblionumber ASC "
            "LIMIT ?"
        )
        rows = con.execute(sql, (fts_expr, int(limit))).fetchall()
        # Ensure positive scores for downstream normalization
        return [(int(r[0]), max(1e-6, float(r[1]))) for r in rows]

    def get_records(self, biblionumbers: list[int]) -> list[dict]:
        """Fetch full bibliographic records + deterministic item availability."""
        if not biblionumbers:
            return []
        con = self._conn_factory()
        placeholders = ",".join("?" for _ in biblionumbers)
        bib_rows = con.execute(
            f"SELECT biblionumber, author, title, abstract, copyrightdate "
            f"FROM biblio WHERE biblionumber IN ({placeholders})",
            list(biblionumbers),
        ).fetchall()
        by_id = {
            int(r[0]): {
                "biblionumber": int(r[0]),
                "author": r[1],
                "title": r[2],
                "abstract": r[3],
                "copyrightdate": r[4],
                "items": [],
            }
            for r in bib_rows
        }
        item_rows = con.execute(
            f"SELECT biblionumber, itemnumber, barcode, homebranch, notforloan, onloan "
            f"FROM items WHERE biblionumber IN ({placeholders})",
            list(biblionumbers),
        ).fetchall()
        for r in item_rows:
            bib = int(r[0])
            if bib in by_id:
                by_id[bib]["items"].append(
                    {
                        "itemnumber": r[1],
                        "barcode": r[2],
                        "homebranch": r[3],
                        "notforloan": r[4],
                        "onloan": r[5],
                    }
                )
        ordered = []
        for bib in biblionumbers:
            if bib in by_id:
                rec = by_id[bib]
                rec["availability"] = rules.availability(rec["items"])
                ordered.append(rec)
        return ordered

    def get_borrower(self, userid: str) -> dict | None:
        """Look up a borrower record for role-based access checks."""
        con = self._conn_factory()
        row = con.execute(
            "SELECT borrowernumber, userid, role, cardnumber FROM borrowers WHERE userid = ?",
            (userid,),
        ).fetchone()
        if not row:
            return None
        return {
            "borrowernumber": int(row[0]),
            "userid": row[1],
            "role": row[2],
            "cardnumber": row[3],
        }
