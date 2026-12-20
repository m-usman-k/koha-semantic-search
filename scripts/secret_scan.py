"""Scan repository files for accidental secrets or API keys."""

from pathlib import Path
import re

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
    re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"),
]
IGNORE_DIRS = {".git", ".venv", "__pycache__", "data", "models", ".pytest_cache"}


def scan(root: Path = BASE_DIR) -> list[str]:
    findings: list[str] = []
    for path in root.rglob("*"):
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if not path.is_file() or path.suffix in {".onnx", ".db", ".png", ".pyc"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                findings.append(f"{path.relative_to(root)}: matched {pat.pattern}")
    return findings


if __name__ == "__main__":
    hits = scan()
    print(f"Secret scan complete: {len(hits)} findings.")
    for h in hits:
        print("  ", h)
    raise SystemExit(1 if hits else 0)
