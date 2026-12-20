"""Assignment 3 regression test suite (TC-01 through TC-39)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import time

import numpy as np
import pytest

from koha_ai import rules
from koha_ai.ai_store import AIStore
from koha_ai.catalog import Catalog
from koha_ai.config import Settings
from koha_ai.orchestrator import SearchOrchestrator
from koha_ai.semantic import index_worker
from koha_ai.semantic.adapter import SemanticSearchAdapter
from koha_ai.semantic.providers import HashProvider
from koha_ai.web import create_app
from scripts import secret_scan

BASE_DIR = Path(__file__).resolve().parent.parent


_UNSET = object()


class FakeProvider:
    """Controlled embedding provider for deterministic unit/integration tests."""

    def __init__(self, vec: object = _UNSET, delay_s: float = 0.0, version: str = "fake-1"):
        self.model_version = version
        self._vec = vec
        self._delay_s = delay_s
        self.calls = 0

    def embed(self, texts: list[str]) -> np.ndarray:
        self.calls += 1
        if self._delay_s > 0:
            time.sleep(self._delay_s)
        if self._vec is not _UNSET:
            return self._vec  # type: ignore[return-value]
        out = np.zeros((len(texts), 4), dtype=np.float32)
        out[:, 0] = 1.0
        return out


@pytest.fixture()
def mini_env(tmp_path: Path):
    """Create a 5-book Koha SQLite database for deterministic A3 tests."""
    db_path = tmp_path / "mini.db"
    con = sqlite3.connect(str(db_path))
    schema_sql = (BASE_DIR / "koha_ai" / "schema.sql").read_text(encoding="utf-8")
    con.executescript(schema_sql)

    books = [
        (1, "A. Smith", "Library Automation Systems", "Automated cataloguing and circulation."),
        (2, "B. Jones", "Information Retrieval Basics", "Keyword indexing and Boolean search."),
        (3, "C. Lee", "Semantic Search in Archives", "Dense vector embeddings for library discovery."),
        (4, "D. Patel", "Digital Library Metadata", "MARC21 and Dublin Core standards."),
        (5, "E. Khan", "Database Systems Design", "Relational schemas and SQL query plans."),
    ]
    for bib, author, title, abstract in books:
        con.execute(
            "INSERT INTO biblio (biblionumber, author, title, abstract, copyrightdate) VALUES (?, ?, ?, ?, 2020)",
            (bib, author, title, abstract),
        )
        con.execute(
            "INSERT INTO items (itemnumber, biblionumber, barcode, homebranch, notforloan, onloan) VALUES (?, ?, ?, 'MAIN', 0, NULL)",
            (bib, bib, f"BC-{bib}"),
        )
        con.execute(
            "INSERT INTO biblio_fts (biblionumber, title, author, abstract) VALUES (?, ?, ?, ?)",
            (bib, title, author, abstract),
        )

    con.execute("INSERT INTO borrowers VALUES (1, 'patron1', 'patron', 'CARD-1')")
    con.execute("INSERT INTO borrowers VALUES (2, 'librarian1', 'librarian', 'CARD-2')")

    # Insert deterministic 4-d vectors (record 1 has highest dot product with [1,0,0,0])
    vecs = {
        1: np.array([0.90, 0.4358899, 0.0, 0.0], dtype=np.float32),
        2: np.array([0.70, 0.7141428, 0.0, 0.0], dtype=np.float32),
        3: np.array([0.60, 0.80, 0.0, 0.0], dtype=np.float32),
        4: np.array([0.40, 0.9165151, 0.0, 0.0], dtype=np.float32),
        5: np.array([0.20, 0.9797959, 0.0, 0.0], dtype=np.float32),
    }
    for bib, v in vecs.items():
        con.execute(
            "INSERT INTO vector_index VALUES (?, 'fake-1', ?, ?, '2026-12-15T00:00:00Z')",
            (bib, f"h-{bib}", sqlite3.Binary(v.tobytes())),
        )
    con.commit()
    con.close()

    def conn_factory():
        c = sqlite3.connect(str(db_path), timeout=5.0)
        c.row_factory = sqlite3.Row
        return c

    settings = Settings(
        db_path=db_path,
        log_path=tmp_path / "events.jsonl",
        provider="local",
        timeout_s=1.5,
        semantic_weight=0.50,
        confidence_threshold=0.39,
        semantic_enabled=True,
    )
    return settings, conn_factory, Catalog(conn_factory), AIStore(conn_factory, settings.log_path)


# --- Group A: Input validation ---
def test_tc01_valid_input_accepted():
    assert rules.validate_query("  library   automation ") == "library automation"


def test_tc02_missing_field_rejected():
    with pytest.raises(rules.ValidationError, match="missing"):
        rules.validate_query(None)


def test_tc03_wrong_type_rejected():
    with pytest.raises(rules.ValidationError, match="whole number"):
        rules.validate_limit("ten")
    with pytest.raises(rules.ValidationError, match="must be text"):
        rules.validate_query(42)


def test_tc04_range_limits():
    for bad_lim in (0, 51, -1):
        with pytest.raises(rules.ValidationError):
            rules.validate_limit(bad_lim)
    assert rules.validate_limit(1) == 1
    assert rules.validate_limit(50) == 50
    assert len(rules.validate_query("a" * 2500)) == 2500
    with pytest.raises(rules.ValidationError):
        rules.validate_query("a" * 2501)


def test_tc05_unsafe_input_cleaned():
    cleaned = rules.validate_query("<script>alert(1)</script> library\x00 'OR 1=1; --")
    assert "<script>" not in cleaned
    assert "\x00" not in cleaned
    assert "library" in cleaned


# --- Group B: Business rules ---
def test_tc06_deterministic_merge():
    lex = [(1, 2.0), (2, 1.5)]
    sem = [(2, 0.8), (3, 0.7)]
    runs = [rules.merge(lex, sem, 0.50) for _ in range(10)]
    assert all(r == runs[0] for r in runs)


def test_tc07_rule_breaking_output_blocked(mini_env):
    settings, conn_factory, catalog, store = mini_env
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5)
    # Inject unknown record 999
    adapter.search = lambda q, k=100: type(  # type: ignore[method-assign]
        "R", (), {"hits": [(999, 0.9)], "confidence": 0.9, "model_version": "fake-1", "latency_ms": 1}
    )()
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library")
    assert out.status == "fallback"
    assert out.error_code == "rule:unknown_record"


def test_tc08_works_without_ai(mini_env):
    settings, conn_factory, catalog, store = mini_env
    settings.semantic_enabled = False
    prov = FakeProvider()
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, prov, 1.5), store)
    out = orch.search("library")
    assert out.status == "keyword_only"
    assert prov.calls == 0
    assert 1 in out.ranked_ids


# --- Group C: AI component and adapter ---
def test_tc09_standard_result_object(mini_env):
    _, conn_factory, _, _ = mini_env
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5)
    res = adapter.search("library automation", 5)
    assert pytest.approx(res.confidence, abs=1e-4) == 0.9
    assert res.model_version == "fake-1"
    assert res.latency_ms >= 0
    assert len(res.hits) == 5


def test_tc10_provider_swap(mini_env):
    settings, conn_factory, _, _ = mini_env
    settings.provider = "hash"
    p_hash = HashProvider()
    con = conn_factory()
    index_worker.sync(con, p_hash)
    con.close()
    adapter = SemanticSearchAdapter(conn_factory, p_hash, 1.5)
    res = adapter.search("library automation", 3)
    assert res.model_version == "hash-bow-256"


def test_tc11_malformed_response_handled(mini_env):
    settings, conn_factory, catalog, store = mini_env
    bad_outputs = [
        None,
        [[None, None, None, None]],
        [[np.nan, 0.0, 0.0, 0.0]],
        [[0.0, 0.0]],
        [[0.0, 0.0, 0.0, 0.0]],
        "not-a-vector",
    ]
    for bad in bad_outputs:
        adapter = SemanticSearchAdapter(conn_factory, FakeProvider(vec=bad), 1.5)
        orch = SearchOrchestrator(settings, catalog, adapter, store)
        out = orch.search("library")
        assert out.status == "fallback"
        assert out.error_code == "bad_response"


def test_tc12_high_confidence_accepted(mini_env):
    settings, conn_factory, catalog, store = mini_env
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5)
    # confidence ~0.90 >= 0.39
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library")
    assert out.status == "hybrid"
    assert store.pending_reviews() == []


def test_tc13_low_confidence_to_review(mini_env):
    settings, conn_factory, catalog, store = mini_env
    low_vec = np.array([[0.34, 0.0, 0.0, 0.940425]], dtype=np.float32)
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(vec=low_vec), 1.5)
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library")
    assert out.status == "low_confidence"
    assert len(store.pending_reviews()) == 1
    assert len(store.pending_reviews()[0]["top_ids"]) == 3


def test_tc14_timeout_gives_fallback(mini_env):
    settings, conn_factory, catalog, store = mini_env
    settings.timeout_s = 0.2
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(delay_s=0.6), 0.2)
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library")
    assert out.status == "fallback"
    assert out.error_code == "timeout"
    assert out.latency_ms >= 180


# --- Group D: Integration and data ---
def test_tc15_complete_operation(mini_env):
    settings, conn_factory, catalog, store = mini_env
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5)
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library automation", 5)
    assert out.status == "hybrid"
    assert len(out.results) == 5
    assert any(r["ai_assisted"] for r in out.results)


def test_tc16_result_metadata(mini_env):
    settings, conn_factory, catalog, store = mini_env
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5), store)
    out = orch.search("library")
    con = conn_factory()
    row = con.execute("SELECT model_version, confidence, latency_ms FROM ai_search_result WHERE request_id = ?", (out.request_id,)).fetchone()
    con.close()
    assert row is not None and row[0] == "fake-1" and row[1] is not None


def test_tc17_log_complete_and_safe(mini_env):
    settings, conn_factory, catalog, store = mini_env
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5), store)
    orch.search("books for user@example.com")
    log_text = settings.log_path.read_text(encoding="utf-8")
    assert "user@example.com" not in log_text
    assert "query_sha" in log_text


def test_tc18_review_saved(mini_env):
    settings, conn_factory, catalog, store = mini_env
    low_vec = np.array([[0.34, 0.0, 0.0, 0.940425]], dtype=np.float32)
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, FakeProvider(vec=low_vec), 1.5), store)
    out = orch.search("obscure topic")
    store.decide_review(out.request_id, "accept", "librarian1")
    assert store.pending_reviews() == []


def test_tc19_koha_records_unchanged(mini_env):
    settings, conn_factory, catalog, store = mini_env
    con = conn_factory()
    before = con.execute("SELECT COUNT(*) FROM biblio").fetchone()[0]
    con.close()
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5), store)
    for q in ("library", "semantic", "database"):
        orch.search(q)
    con = conn_factory()
    after = con.execute("SELECT COUNT(*) FROM biblio").fetchone()[0]
    con.close()
    assert before == after == 5


# --- Group E: Failure injection ---
def test_tc20_service_stopped(mini_env):
    settings, conn_factory, catalog, store = mini_env
    class DownProvider(FakeProvider):
        def embed(self, texts):
            raise ConnectionError("port closed")
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, DownProvider(), 1.5), store)
    out = orch.search("library")
    assert out.status == "fallback" and out.error_code == "unavailable"


def test_tc21_slow_service(mini_env):
    settings, conn_factory, catalog, store = mini_env
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(delay_s=0.6), 0.25)
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library")
    assert out.status == "fallback" and out.error_code == "timeout"


def test_tc22_form_bypassed(mini_env):
    _, conn_factory, _, _ = mini_env
    prov = FakeProvider()
    adapter = SemanticSearchAdapter(conn_factory, prov, 1.5)
    for bad in (None, "", "   ", 123, "x" * 2501):
        with pytest.raises(rules.ValidationError):
            adapter.search(bad)  # type: ignore[arg-type]
    assert prov.calls == 0


def test_tc23_impossible_value(mini_env):
    settings, conn_factory, catalog, store = mini_env
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5)
    adapter.search = lambda q, k=100: type(  # type: ignore[method-assign]
        "R", (), {"hits": [(1, 7.0)], "confidence": 7.0, "model_version": "fake-1", "latency_ms": 1}
    )()
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    out = orch.search("library")
    assert out.status == "fallback" and out.error_code == "rule:illegal_score"


def test_tc24_personal_data_masked():
    masked = rules.mask_personal_data("security books for alice@uni.edu call 03001234567 card 12345678")
    assert "alice@uni.edu" not in masked
    assert "03001234567" not in masked
    assert "[email]" in masked and "[number]" in masked


def test_tc25_wrong_service_key(mini_env):
    settings, conn_factory, catalog, store = mini_env
    class AuthFailProvider(FakeProvider):
        def embed(self, texts):
            raise PermissionError("auth")
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, AuthFailProvider(), 1.5), store)
    out = orch.search("library")
    assert out.status == "fallback" and out.error_code == "auth"


# --- Group F: AI-specific behaviour ---
def test_tc26_repeated_runs(mini_env):
    settings, conn_factory, catalog, store = mini_env
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5), store)
    outputs = [orch.search("library").ranked_ids for _ in range(10)]
    assert all(o == outputs[0] for o in outputs)


def test_tc27_small_changes(mini_env):
    settings, conn_factory, catalog, store = mini_env
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5), store)
    base = set(orch.search("library automation").ranked_ids)
    changed = set(orch.search("  LIBRARY   AUTOMATION ").ranked_ids)
    assert len(base & changed) == len(base)


def test_tc28_unusual_inputs(mini_env):
    assert rules.validate_query("x") == "x"
    assert len(rules.validate_query("a" * 2499)) == 2499


def test_tc29_exactly_at_threshold():
    assert rules.is_confident(0.39, 0.39) is True
    assert rules.is_confident(0.3899, 0.39) is False


def test_tc30_empty_vector_index(mini_env):
    settings, conn_factory, catalog, store = mini_env
    con = conn_factory()
    con.execute("DELETE FROM vector_index")
    con.commit()
    con.close()
    prov = FakeProvider()
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, prov, 1.5), store)
    out = orch.search("library")
    assert out.status == "fallback" and out.error_code == "empty_index" and prov.calls == 0


# --- Group G: Non-functional and security ---
def test_tc31_response_time(mini_env):
    settings, conn_factory, catalog, store = mini_env
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5), store)
    latencies = [orch.search("library").latency_ms for _ in range(20)]
    assert max(latencies) < 1500


def test_tc32_concurrent_users(mini_env):
    settings, conn_factory, catalog, store = mini_env
    adapter = SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5)
    orch = SearchOrchestrator(settings, catalog, adapter, store)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: orch.search("library").ranked_ids, range(20)))
    assert len(results) == 20 and all(r == results[0] for r in results)


def test_tc33_no_secrets():
    assert secret_scan.scan() == []


def test_tc34_access_control(mini_env):
    settings, _, _, _ = mini_env
    settings.provider = "hash"
    app = create_app(settings)
    client = app.test_client()
    resp = client.get("/review")
    assert resp.status_code == 403


# --- Group H: User interface ---
def test_tc35_ai_results_labelled(mini_env):
    settings, conn_factory, _, _ = mini_env
    con = conn_factory()
    index_worker.sync(con, HashProvider())
    con.close()
    settings.provider = "hash"
    app = create_app(settings)
    client = app.test_client()
    html = client.get("/search?q=library+automation+systems&mode=hybrid").get_data(as_text=True)
    assert "AI-assisted" in html
    kw_html = client.get("/search?q=library+automation+systems&mode=keyword").get_data(as_text=True)
    assert "AI-assisted" not in kw_html


def test_tc36_fallback_explained(mini_env):
    settings, _, _, _ = mini_env
    settings.provider = "local"
    settings.model_dir = settings.db_path.parent / "missing_model"
    # Use http to closed port to trigger fallback notice
    settings.provider = "http"
    settings.embed_url = "http://127.0.0.1:59999/embed"
    app = create_app(settings)
    client = app.test_client()
    html = client.get("/search?q=library&mode=hybrid").get_data(as_text=True)
    assert "currently unavailable" in html


def test_tc37_feedback_and_review_actions(mini_env):
    settings, _, _, _ = mini_env
    settings.provider = "hash"
    app = create_app(settings)
    client = app.test_client()
    r = client.post("/feedback", json={"request_id": "r1", "biblionumber": 1, "rating": "not_helpful", "reason": "off_topic"})
    assert r.status_code == 200


# --- Group I: Evaluation ---
def test_tc38_both_methods_same_queries(mini_env):
    settings, conn_factory, catalog, store = mini_env
    orch = SearchOrchestrator(settings, catalog, SemanticSearchAdapter(conn_factory, FakeProvider(), 1.5), store)
    kw = orch.search("library", mode="keyword")
    hy = orch.search("library", mode="hybrid")
    assert kw.query == hy.query


def test_tc39_repeatable():
    lex = [(1, 3.0), (2, 2.0)]
    sem = [(2, 0.8), (3, 0.7)]
    assert rules.merge(lex, sem, 0.50) == rules.merge(lex, sem, 0.50)
