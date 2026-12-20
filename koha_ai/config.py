"""Configuration loader for Koha AI-augmented search."""

from dataclasses import dataclass
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    """Runtime settings for Koha semantic search."""

    db_path: Path = BASE_DIR / "data" / "koha_cisi.db"
    model_dir: Path = BASE_DIR / "models" / "all-MiniLM-L6-v2"
    log_path: Path = BASE_DIR / "results" / "ai_events.jsonl"
    provider: str = "local"
    embed_url: str = "http://127.0.0.1:8091/embed"
    embed_api_key: str = "local-dev-key"
    flask_secret_key: str = "local-flask-dev"
    timeout_s: float = 1.5
    semantic_weight: float = 0.50
    confidence_threshold: float = 0.39
    semantic_enabled: bool = True
    merge_mode: str = "v2"
    lead_ratio_threshold: float = 1.35

    @classmethod
    def from_env(cls) -> "Settings":
        """Build Settings from environment variables with safe defaults."""
        return cls(
            db_path=Path(os.getenv("KOHA_DB_PATH", str(BASE_DIR / "data" / "koha_cisi.db"))),
            model_dir=Path(os.getenv("MODEL_DIR", str(BASE_DIR / "models" / "all-MiniLM-L6-v2"))),
            log_path=Path(os.getenv("AI_LOG_PATH", str(BASE_DIR / "results" / "ai_events.jsonl"))),
            provider=os.getenv("EMBED_PROVIDER", "local").strip().lower(),
            embed_url=os.getenv("EMBED_URL", "http://127.0.0.1:8091/embed"),
            embed_api_key=os.getenv("EMBED_API_KEY", "local-dev-key"),
            flask_secret_key=os.getenv("FLASK_SECRET_KEY", "local-flask-dev"),
            timeout_s=float(os.getenv("TIMEOUT_S", "1.5")),
            semantic_weight=float(os.getenv("SEMANTIC_WEIGHT", "0.50")),
            confidence_threshold=float(os.getenv("CONFIDENCE_THRESHOLD", "0.39")),
            semantic_enabled=os.getenv("SEMANTIC_ENABLED", "1").strip() not in ("0", "false", "False"),
        )
