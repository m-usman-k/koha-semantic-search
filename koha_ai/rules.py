"""Deterministic business rules for Koha search (no AI or I/O dependencies)."""

import math
import re


class ValidationError(Exception):
    """Raised when user input violates validation constraints."""


class RuleViolation(Exception):
    """Raised when AI output violates Koha business invariants."""


_TAG_RE = re.compile(r"<[^>]+>")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_LONG_NUM_RE = re.compile(r"\b\d{7,}\b|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b")


def validate_query(raw_query: object) -> str:
    """Clean and validate a patron search query."""
    if raw_query is None:
        raise ValidationError("The search text (q) is missing.")
    if not isinstance(raw_query, str):
        raise ValidationError("The search text (q) must be text.")
    cleaned = _CTRL_RE.sub(" ", _TAG_RE.sub("", raw_query)).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        raise ValidationError("The search text (q) cannot be empty.")
    if len(cleaned) > 2500:
        raise ValidationError("The search text (q) exceeds the 2,500-character limit.")
    return cleaned


def validate_limit(raw_limit: object) -> int:
    """Validate results-per-page limit (1..50)."""
    if raw_limit is None or raw_limit == "":
        return 10
    if isinstance(raw_limit, bool):
        raise ValidationError("Results per page must be a whole number.")
    try:
        val = int(raw_limit)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Results per page must be a whole number.") from exc
    if val < 1 or val > 50:
        raise ValidationError("Results per page must be between 1 and 50.")
    return val


def mask_personal_data(text: str) -> str:
    """Mask email addresses and long numbers before sending text to an embedding model."""
    masked = _EMAIL_RE.sub("[email]", text)
    masked = _LONG_NUM_RE.sub("[number]", masked)
    return masked


def check_semantic_hits(hits: list[tuple[int, float]], known_ids: set[int]) -> None:
    """Output validation: every hit must be a real, unique record with a legal score."""
    seen: set[int] = set()
    for number, score in hits:
        if not isinstance(number, int) or isinstance(number, bool):
            raise RuleViolation("unknown_record")
        if number not in known_ids:
            raise RuleViolation("unknown_record")
        if number in seen:
            raise RuleViolation("duplicate_record")
        if not (isinstance(score, (int, float)) and not isinstance(score, bool)):
            raise RuleViolation("illegal_score")
        fscore = float(score)
        if not (math.isfinite(fscore) and -1.001 <= fscore <= 1.001):
            raise RuleViolation("illegal_score")
        seen.add(number)


def is_confident(confidence: float, threshold: float) -> bool:
    """Return True when semantic confidence meets or exceeds the threshold."""
    return float(confidence) >= float(threshold)


def merge(
    lexical: list[tuple[int, float]],
    semantic: list[tuple[int, float]],
    semantic_weight: float = 0.50,
) -> list[tuple[int, float]]:
    """V1 linear normalized hybrid merge: score = (1 - w)*kw + w*sem."""
    max_lex = max((s for _, s in lexical), default=0.0)
    max_sem = max((s for _, s in semantic), default=0.0)

    lex_map = {
        bib: (score / max_lex if max_lex > 0 else 0.0)
        for bib, score in lexical
    }
    sem_map = {
        bib: (max(0.0, score) / max_sem if max_sem > 0 else 0.0)
        for bib, score in semantic
    }

    all_ids = set(lex_map) | set(sem_map)
    w = float(semantic_weight)
    combined: list[tuple[int, float]] = []
    for bib in all_ids:
        score = (1.0 - w) * lex_map.get(bib, 0.0) + w * sem_map.get(bib, 0.0)
        combined.append((bib, score))

    # Deterministic tie-break: higher score first, then lower biblionumber
    combined.sort(key=lambda item: (-round(item[1], 12), item[0]))
    return combined


def normalize_title(text: str) -> str:
    """Lowercase and strip punctuation for deterministic exact-title comparison."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return re.sub(r"\s+", " ", cleaned)


def merge_v2(
    lexical: list[tuple[int, float]],
    semantic: list[tuple[int, float]],
    semantic_weight: float = 0.50,
    titles_by_id: dict[int, str] | None = None,
    query: str = "",
    lead_ratio_threshold: float = 1.35,
) -> list[tuple[int, float]]:
    """V2 Title-Protected & Lead-Guarded Adaptive Hybrid Merge."""
    if not isinstance(query, str):
        raise ValidationError("query must be a string.")
    if float(lead_ratio_threshold) <= 1.0:
        raise ValidationError("lead_ratio_threshold must be greater than 1.0.")

    max_lex = max((s for _, s in lexical), default=0.0)
    lex_map = {
        bib: (score / max_lex if max_lex > 0 else 0.0)
        for bib, score in lexical
    }
    # Confidence-scaled semantic scores (preserve raw cosine similarity in [0, 1])
    sem_map = {bib: max(0.0, float(score)) for bib, score in semantic}

    # Protected keyword lead: lower semantic weight when BM25 #1 clearly leads #2
    w_eff = float(semantic_weight)
    if len(lexical) == 1 and lexical[0][1] > 0:
        w_eff = min(w_eff, 0.20)
    elif len(lexical) >= 2:
        top1, top2 = lexical[0][1], lexical[1][1]
        lead_ratio = (top1 / top2) if top2 > 0 else float("inf")
        if lead_ratio >= float(lead_ratio_threshold):
            w_eff = min(w_eff, 0.20)

    # Exact-title protection
    norm_q = normalize_title(query)
    q_words = norm_q.split()
    exact_title_ids: set[int] = set()
    if titles_by_id and norm_q:
        for bib in lex_map:
            t_norm = normalize_title(titles_by_id.get(bib, ""))
            if not t_norm:
                continue
            if t_norm == norm_q or (len(q_words) >= 3 and norm_q in t_norm):
                exact_title_ids.add(bib)

    all_ids = set(lex_map) | set(sem_map)
    combined: list[tuple[int, float]] = []
    for bib in all_ids:
        base_score = (1.0 - w_eff) * lex_map.get(bib, 0.0) + w_eff * sem_map.get(bib, 0.0)
        if bib in exact_title_ids:
            base_score += 2.0
        combined.append((bib, base_score))

    combined.sort(key=lambda item: (-round(item[1], 12), item[0]))
    return combined


def availability(items: list[dict]) -> dict[str, int]:
    """Deterministic item availability summary (never touched by AI)."""
    total = len(items)
    available = sum(
        1 for it in items if not it.get("onloan") and int(it.get("notforloan", 0)) == 0
    )
    return {"total": total, "available": available}


def can_review(role: str) -> bool:
    """Only librarians/staff may access the AI low-confidence review queue."""
    return str(role).strip().lower() in ("librarian", "staff", "admin")
