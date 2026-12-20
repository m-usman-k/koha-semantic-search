"""Assignment 4 new tests (TC-40 through TC-45) for V2 Title-Protected & Lead-Guarded Merge."""

import numpy as np
import pytest

from koha_ai import rules
from koha_ai.orchestrator import SearchOrchestrator
from koha_ai.semantic.adapter import SemanticSearchAdapter
from tests.test_a3_suite import FakeProvider, mini_env  # noqa: F401


def test_tc40_boundary_lead_ratio_and_zero_bm25():
    """TC-40: Boundary value — lead_ratio == 1.35 triggers lead guard; 1.34 does not; bm25_2 == 0 safe."""
    sem = [(2, 0.90), (3, 0.85)]
    # At exact boundary 1.35 -> w_eff=0.20, so lex[0] (bib=1) beats sem[0] (bib=2)
    lex_at = [(1, 1.35), (2, 1.00)]
    res_at = rules.merge_v2(lex_at, sem, semantic_weight=0.50, lead_ratio_threshold=1.35)
    assert res_at[0][0] == 1

    # Just below boundary 1.34 -> w_eff=0.50, so bib=2 (0.5*(1/1.34) + 0.5*0.90 = 0.823) > bib=1 (0.50)
    lex_below = [(1, 1.34), (2, 1.00)]
    res_below = rules.merge_v2(lex_below, sem, semantic_weight=0.50, lead_ratio_threshold=1.35)
    assert res_below[0][0] == 2

    # Zero denominator boundary: bm25_2 == 0 must not raise ZeroDivisionError
    lex_zero = [(1, 2.5), (2, 0.0)]
    res_zero = rules.merge_v2(lex_zero, sem, semantic_weight=0.50, lead_ratio_threshold=1.35)
    assert res_zero[0][0] == 1


def test_tc41_invalid_merge_v2_inputs():
    """TC-41: Invalid input — lead_ratio_threshold <= 1.0 or non-string query raises ValidationError."""
    with pytest.raises(rules.ValidationError, match="greater than 1.0"):
        rules.merge_v2([(1, 2.0)], [(1, 0.8)], lead_ratio_threshold=1.0)
    with pytest.raises(rules.ValidationError, match="must be a string"):
        rules.merge_v2([(1, 2.0)], [(1, 0.8)], query=12345)  # type: ignore[arg-type]


def test_tc42_malformed_ai_output_v2_fallback(mini_env):  # noqa: F811
    """TC-42: Wrong/malformed AI output (score=7.0 or unknown record) in V2 triggers V0 fallback."""
    settings, conn_factory, catalog, store = mini_env
    settings.merge_mode = "v2"
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5)
    adapter.search = lambda q, k=100: type(  # type: ignore[method-assign]
        "R", (), {"hits": [(999999, 0.9)], "confidence": 0.9, "model_version": "fake-1", "latency_ms": 2}
    )()
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library automation")
    assert out.status == "fallback"
    assert out.error_code == "rule:unknown_record"
    assert 1 in out.ranked_ids


def test_tc43_ai_timeout_v2_fallback(mini_env):  # noqa: F811
    """TC-43: AI failure/timeout in V2 stops at timeout limit and falls back cleanly to V0."""
    settings, conn_factory, catalog, store = mini_env
    settings.merge_mode = "v2"
    settings.timeout_s = 0.2
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(delay_s=1.0), 0.2)
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library automation")
    assert out.status == "fallback"
    assert out.error_code == "timeout"
    assert out.latency_ms >= 180
    assert 1 in out.ranked_ids


def test_tc44_exact_title_protection():
    """TC-44: Exact-title protection keeps matching title at Rank 1 even when AI ranks others higher."""
    titles = {1: "Use Made of Technical Libraries", 2: "General Library Surveys", 3: "Academic Buildings"}
    lex = [(1, 3.0), (2, 2.8)]
    sem = [(2, 0.95), (3, 0.92), (1, 0.45)]
    v1_ranked = rules.merge(lex, sem, semantic_weight=0.50)
    v2_ranked = rules.merge_v2(lex, sem, semantic_weight=0.50, titles_by_id=titles, query="Use Made of Technical Libraries")
    assert v1_ranked[0][0] == 2  # V1 pushed exact title down
    assert v2_ranked[0][0] == 1  # V2 protects exact title at Rank 1


def test_tc45_protected_keyword_lead():
    """TC-45: Dominant lexical match (lead_ratio >= 1.35) omitted from AI list stays Rank 1 in V2."""
    lex = [(1, 5.0), (2, 2.5)]  # lead_ratio = 2.0 >= 1.35
    sem = [(2, 0.95), (3, 0.90)]  # record 1 omitted by AI
    v1_ranked = rules.merge(lex, sem, semantic_weight=0.50)
    v2_ranked = rules.merge_v2(lex, sem, semantic_weight=0.50, lead_ratio_threshold=1.35)
    assert v1_ranked[0][0] == 2  # V1 pushed record 1 down
    assert v2_ranked[0][0] == 1  # V2 keeps dominant lexical lead at Rank 1
