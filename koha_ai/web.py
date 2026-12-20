"""Flask web layer for Koha OPAC semantic search and librarian review."""

import sqlite3
from flask import Flask, abort, jsonify, redirect, render_template_string, request, session, url_for

from koha_ai import rules
from koha_ai.ai_store import AIStore
from koha_ai.catalog import Catalog
from koha_ai.config import Settings
from koha_ai.orchestrator import SearchOrchestrator
from koha_ai.semantic.adapter import SemanticSearchAdapter
from koha_ai.semantic.providers import make_provider

_BASE_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }}</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; margin: 0; padding: 1.5rem; background: #f8fafc; color: #0f172a; }
  .wrap { max-width: 900px; margin: 0 auto; }
  .card { background: #fff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 1rem; margin-bottom: 1rem; }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 0.85rem; font-weight: 600; background: #fef3c7; color: #92400e; }
  .notice { background: #fef9c3; border: 1px solid #eab308; padding: 0.75rem; border-radius: 6px; margin-bottom: 1rem; }
  .btn { padding: 0.45rem 0.85rem; border: 1px solid #334155; background: #1e293b; color: #fff; border-radius: 4px; cursor: pointer; }
  .btn-sec { background: #fff; color: #1e293b; }
  input[type=text], select { padding: 0.5rem; border: 1px solid #94a3b8; border-radius: 4px; }
</style>
</head>
<body><div class="wrap">{{ body|safe }}</div></body>
</html>"""


def create_app(settings: Settings | None = None) -> Flask:
    """Create the Flask application with per-request SQLite connections."""
    cfg = settings or Settings.from_env()
    app = Flask(__name__)
    app.secret_key = cfg.flask_secret_key

    def get_con() -> sqlite3.Connection:
        con = sqlite3.connect(str(cfg.db_path), timeout=5.0)
        con.row_factory = sqlite3.Row
        return con

    catalog = Catalog(get_con)
    store = AIStore(get_con, cfg.log_path)
    provider = make_provider(cfg) if cfg.semantic_enabled else None
    adapter = SemanticSearchAdapter(get_con, provider, cfg.timeout_s) if provider else None
    orchestrator = SearchOrchestrator(cfg, catalog, adapter, store)

    @app.get("/")
    def home():
        body = (
            "<h1>Koha Library OPAC</h1>"
            "<form action='/search' method='get'>"
            "<label for='q'>Search catalogue</label><br>"
            "<input id='q' name='q' type='text' style='width:70%' required> "
            "<select name='mode'><option value='hybrid'>Hybrid AI</option>"
            "<option value='keyword'>Keyword only</option></select> "
            "<button class='btn' type='submit'>Search</button></form>"
        )
        return render_template_string(_BASE_HTML, title="Koha OPAC", body=body)

    @app.get("/search")
    def search():
        raw_q = request.args.get("q")
        raw_limit = request.args.get("limit", "10")
        mode = request.args.get("mode", "hybrid")
        try:
            outcome = orchestrator.search(raw_q, raw_limit, mode=mode)
        except rules.ValidationError as exc:
            return render_template_string(
                _BASE_HTML,
                title="Invalid search",
                body=f"<div class='notice'>{exc}</div><a href='/'>Back</a>",
            ), 400

        parts = [f"<h1>Results for: {outcome.query}</h1>"]
        if outcome.status == "fallback":
            parts.append(
                "<div class='notice'>AI search is currently unavailable. Showing keyword results.</div>"
            )
        elif outcome.status == "low_confidence":
            parts.append(
                "<div class='notice'>AI confidence was low. Showing keyword results only.</div>"
            )
        for r in outcome.results:
            badge = "<span class='badge'>AI-assisted</span> " if r["ai_assisted"] else ""
            parts.append(
                f"<div class='card'>{badge}<strong>{r['title']}</strong>"
                f"<p>{r['author']} | Available: {r['availability']['available']}/{r['availability']['total']}</p>"
                f"<a href='/record/{r['biblionumber']}'>View record</a></div>"
            )
        return render_template_string(_BASE_HTML, title="Search Results", body="".join(parts))

    @app.get("/record/<int:biblionumber>")
    def record(biblionumber: int):
        recs = catalog.get_records([biblionumber])
        if not recs:
            abort(404)
        rec = recs[0]
        return render_template_string(
            _BASE_HTML,
            title=rec["title"],
            body=f"<h1>{rec['title']}</h1><p>{rec['abstract']}</p><a href='/'>Home</a>",
        )

    @app.post("/feedback")
    def feedback():
        data = request.get_json(silent=True) or request.form
        store.save_feedback(
            request_id=str(data.get("request_id", "")),
            biblionumber=int(data.get("biblionumber", 0)),
            rating=str(data.get("rating", "helpful")),
            reason=str(data.get("reason", "")),
            comment=str(data.get("comment", "")),
        )
        return jsonify({"status": "saved"})

    @app.post("/login")
    def login():
        data = request.get_json(silent=True) or request.form
        userid = str(data.get("userid", ""))
        borrower = catalog.get_borrower(userid)
        if not borrower:
            return jsonify({"error": "invalid"}), 401
        session["userid"] = borrower["userid"]
        session["role"] = borrower["role"]
        return redirect(url_for("home"))

    @app.get("/review")
    def review():
        role = session.get("role", "patron")
        if not rules.can_review(role):
            store.record_search(
                request_id="auth-deny",
                raw_query="/review",
                masked_query="/review",
                status="access_denied",
                confidence=None,
                model_version=None,
                latency_ms=0,
                top_ids=[],
                error_code="403",
            )
            abort(403)
        items = store.pending_reviews()
        return jsonify({"pending": items})

    @app.post("/review/<request_id>")
    def decide(request_id: str):
        role = session.get("role", "patron")
        if not rules.can_review(role):
            abort(403)
        data = request.get_json(silent=True) or request.form
        decision = str(data.get("decision", "accept"))
        store.decide_review(request_id, decision, session.get("userid", "librarian"))
        return jsonify({"status": decision})

    return app
