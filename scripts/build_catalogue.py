"""Build SQLite Koha catalogue + FTS5 + all-MiniLM-L6-v2 vector index from CISI.ALL."""

from pathlib import Path
import sqlite3

from koha_ai.config import Settings
from koha_ai.semantic import index_worker
from koha_ai.semantic.providers import LocalOnnxProvider

BASE_DIR = Path(__file__).resolve().parent.parent


def parse_cisi_all(path: Path) -> list[dict]:
    """Parse CISI.ALL into structured bibliographic records."""
    records: list[dict] = []
    current: dict | None = None
    field = None

    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.rstrip("\r\n")
        if line.startswith(".I "):
            if current is not None:
                records.append(current)
            current = {
                "biblionumber": int(line[3:].strip()),
                "title": "",
                "author": "",
                "abstract": "",
            }
            field = None
        elif line.startswith(".T"):
            field = "title"
        elif line.startswith(".A"):
            field = "author"
        elif line.startswith(".W"):
            field = "abstract"
        elif line.startswith(".X") or line.startswith(".B"):
            field = None
        elif current is not None and field is not None:
            text = line.strip()
            if text:
                if current[field]:
                    current[field] += " " + text
                else:
                    current[field] = text

    if current is not None:
        records.append(current)
    return records


def build() -> None:
    s = Settings.from_env()
    cisi_all = BASE_DIR / "data" / "cisi" / "CISI.ALL"
    if not cisi_all.exists():
        raise FileNotFoundError(f"Missing {cisi_all}. Run `python -m scripts.get_data` first.")

    records = parse_cisi_all(cisi_all)
    print(f"Parsed {len(records)} CISI records.")

    s.db_path.parent.mkdir(parents=True, exist_ok=True)
    if s.db_path.exists():
        s.db_path.unlink()

    con = sqlite3.connect(str(s.db_path))
    schema_sql = (BASE_DIR / "koha_ai" / "schema.sql").read_text(encoding="utf-8")
    con.executescript(schema_sql)

    for idx, rec in enumerate(records, start=1):
        bib = rec["biblionumber"]
        con.execute(
            "INSERT INTO biblio (biblionumber, author, title, abstract, copyrightdate) VALUES (?, ?, ?, ?, ?)",
            (bib, rec["author"], rec["title"], rec["abstract"], 1975),
        )
        con.execute(
            "INSERT INTO biblioitems (biblioitemnumber, biblionumber, isbn, itemtype, publicationyear) VALUES (?, ?, ?, ?, ?)",
            (bib, bib, f"978-0-000-{bib:05d}-0", "BK", 1975),
        )
        con.execute(
            "INSERT INTO items (itemnumber, biblionumber, barcode, homebranch, notforloan, onloan) VALUES (?, ?, ?, ?, ?, ?)",
            (idx, bib, f"KOHA-{bib:05d}", "MAIN", 0, None),
        )
        con.execute(
            "INSERT INTO biblio_metadata (id, biblionumber, format, metadata) VALUES (?, ?, 'marcxml', ?)",
            (idx, bib, f"<record><title>{rec['title']}</title></record>"),
        )
        con.execute(
            "INSERT INTO biblio_fts (biblionumber, title, author, abstract) VALUES (?, ?, ?, ?)",
            (bib, rec["title"], rec["author"], rec["abstract"]),
        )

    con.execute(
        "INSERT INTO borrowers (borrowernumber, userid, role, cardnumber) VALUES (1, 'patron1', 'patron', 'CARD-0001')"
    )
    con.execute(
        "INSERT INTO borrowers (borrowernumber, userid, role, cardnumber) VALUES (2, 'librarian1', 'librarian', 'CARD-9001')"
    )
    con.commit()

    provider = LocalOnnxProvider(s.model_dir)
    embedded = index_worker.sync(con, provider, batch_size=64)
    con.close()
    print(f"Database built at {s.db_path} with {embedded} embedded vectors.")


if __name__ == "__main__":
    build()
