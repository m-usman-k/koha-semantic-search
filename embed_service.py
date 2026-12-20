"""Standalone HTTP embedding microservice for Koha semantic search."""

import os
from flask import Flask, jsonify, request

from koha_ai.config import Settings
from koha_ai.semantic.providers import LocalOnnxProvider


def create_embed_app(settings: Settings | None = None) -> Flask:
    """Create the Flask app serving L2-normalised embeddings."""
    cfg = settings or Settings.from_env()
    app = Flask(__name__)
    provider = LocalOnnxProvider(cfg.model_dir)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "model_version": provider.model_version})

    @app.post("/embed")
    def embed():
        key = request.headers.get("X-API-Key", "")
        if not cfg.embed_api_key or key != cfg.embed_api_key:
            return jsonify({"error": "unauthorized"}), 401
        payload = request.get_json(silent=True) or {}
        texts = payload.get("texts")
        if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
            return jsonify({"error": "texts must be a list of strings"}), 400
        vecs = provider.embed(texts)
        return jsonify(
            {"model_version": provider.model_version, "embeddings": vecs.tolist()}
        )

    return app


if __name__ == "__main__":
    s = Settings.from_env()
    port = int(os.getenv("EMBED_PORT", "8091"))
    create_embed_app(s).run(host="127.0.0.1", port=port)
