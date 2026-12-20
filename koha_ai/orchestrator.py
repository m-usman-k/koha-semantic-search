"""Search workflow orchestrator: coordinates keyword search, semantic AI, and fallback."""

from dataclasses import dataclass, field
import logging
import time
import uuid

from koha_ai import rules
from koha_ai.ai_store import AIStore
from koha_ai.catalog import Catalog
from koha_ai.config import Settings
from koha_ai.semantic.adapter import SemanticSearchAdapter, SemanticUnavailable

CANDIDATES = 100
_LOGGER = logging.getLogger(__name__)


@dataclass
class SearchOutcome:
    """Complete search response returned to the web layer or evaluation harness."""

    request_id: str
    query: str
    status: str  # 'keyword_only' | 'hybrid' | 'low_confidence' | 'fallback'
    results: list[dict] = field(default_factory=list)
    ranked_ids: list[int] = field(default_factory=list)
    confidence: float | None = None
    model_version: str | None = None
    latency_ms: int = 0
    error_code: str | None = None


class SearchOrchestrator:
    """Coordinates V0 keyword search, V1/V2 semantic augmentation, and safe fallback."""

    def __init__(
        self,
        settings: Settings,
        catalog: Catalog,
        adapter: SemanticSearchAdapter | None,
        store: AIStore | None = None,
    ):
        self.s = settings
        self.catalog = catalog
        self.adapter = adapter
        self.store = store

    def search(
        self,
        raw_query: object,
        raw_limit: object = 10,
        mode: str = "hybrid",
    ) -> SearchOutcome:
        """Execute validated search with deterministic fallback and safe record-keeping."""
        query = rules.validate_query(raw_query)
        limit = rules.validate_limit(raw_limit)
        request_id = uuid.uuid4().hex[:12]

        t0 = time.perf_counter()
        lexical = self.catalog.keyword_search(query, limit=CANDIDATES, mode="or")
        out = SearchOutcome(request_id=request_id, query=query, status="keyword_only")

        if mode == "keyword" or not self.s.semantic_enabled or self.adapter is None:
            out.latency_ms = int((time.perf_counter() - t0) * 1000)
            self._finish(out, lexical, {}, limit, {n for n, _ in lexical})
            return out

        try:
            ai = self.adapter.search(query, CANDIDATES)
            rules.check_semantic_hits(ai.hits, self.catalog.known_ids())
        except SemanticUnavailable as error:
            return self._fall_back(out, lexical, limit, error.code, error.latency_ms)
        except rules.RuleViolation as error:
            return self._fall_back(out, lexical, limit, f"rule:{error}", 0)

        out.confidence = ai.confidence
        out.model_version = ai.model_version
        out.latency_ms = ai.latency_ms

        confident = rules.is_confident(ai.confidence, self.s.confidence_threshold)
        out.status = "hybrid" if confident else "low_confidence"
        if not confident:
            ranked = lexical
        elif self.s.merge_mode == "v1":
            ranked = rules.merge(lexical, ai.hits, self.s.semantic_weight)
        else:
            titles = self.catalog.get_titles([bib for bib, _ in lexical])
            ranked = rules.merge_v2(
                lexical,
                ai.hits,
                self.s.semantic_weight,
                titles_by_id=titles,
                query=query,
                lead_ratio_threshold=self.s.lead_ratio_threshold,
            )
        self._finish(out, ranked, dict(ai.hits), limit, {n for n, _ in lexical})

        review_status = "pending" if not confident else "none"
        ai_top = [n for n, _ in ai.hits[:3]] if not confident else out.ranked_ids
        self._keep(
            lambda: self._record(out, ai_top, review_status=review_status)
        )
        return out

    def _fall_back(
        self,
        out: SearchOutcome,
        lexical: list[tuple[int, float]],
        limit: int,
        error_code: str,
        latency_ms: int,
    ) -> SearchOutcome:
        out.status = "fallback"
        out.error_code = error_code
        out.latency_ms = latency_ms
        self._finish(out, lexical, {}, limit, {n for n, _ in lexical})
        self._keep(lambda: self._record(out, out.ranked_ids, review_status="none"))
        return out

    def _finish(
        self,
        out: SearchOutcome,
        ranked: list[tuple[int, float]],
        sem_scores: dict[int, float],
        limit: int,
        lexical_ids: set[int],
    ) -> None:
        top_pairs = ranked[:limit]
        top_ids = [bib for bib, _ in top_pairs]
        out.ranked_ids = top_ids
        records = self.catalog.get_records(top_ids)
        score_map = dict(top_pairs)
        for rec in records:
            bib = rec["biblionumber"]
            rec["hybrid_score"] = round(score_map.get(bib, 0.0), 4)
            rec["semantic_score"] = (
                round(sem_scores[bib], 4) if bib in sem_scores else None
            )
            rec["in_lexical"] = bib in lexical_ids
            rec["ai_assisted"] = (
                out.status == "hybrid" and bib in sem_scores
            )
        out.results = records

    def _record(
        self, out: SearchOutcome, top_ids: list[int], review_status: str = "none"
    ) -> None:
        if self.store is None:
            return
        masked = rules.mask_personal_data(out.query)
        self.store.record_search(
            request_id=out.request_id,
            raw_query=out.query,
            masked_query=masked,
            status=out.status,
            confidence=out.confidence,
            model_version=out.model_version,
            latency_ms=out.latency_ms,
            top_ids=top_ids,
            error_code=out.error_code,
            review_status=review_status,
        )

    def _keep(self, fn) -> None:
        """Protect search responses from optional logging/storage failures (D-05)."""
        try:
            fn()
        except Exception as exc:
            _LOGGER.warning("AI store recording skipped: %s", exc)
