-- Existing Koha authoritative tables (read-only during search)
CREATE TABLE IF NOT EXISTS biblio (
    biblionumber INTEGER PRIMARY KEY,
    author TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    abstract TEXT NOT NULL DEFAULT '',
    copyrightdate INTEGER
);

CREATE TABLE IF NOT EXISTS biblioitems (
    biblioitemnumber INTEGER PRIMARY KEY,
    biblionumber INTEGER NOT NULL REFERENCES biblio(biblionumber),
    isbn TEXT DEFAULT '',
    itemtype TEXT DEFAULT 'BK',
    publicationyear INTEGER
);

CREATE TABLE IF NOT EXISTS items (
    itemnumber INTEGER PRIMARY KEY,
    biblionumber INTEGER NOT NULL REFERENCES biblio(biblionumber),
    barcode TEXT NOT NULL,
    homebranch TEXT NOT NULL DEFAULT 'MAIN',
    notforloan INTEGER NOT NULL DEFAULT 0,
    onloan TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS biblio_metadata (
    id INTEGER PRIMARY KEY,
    biblionumber INTEGER NOT NULL REFERENCES biblio(biblionumber),
    format TEXT NOT NULL DEFAULT 'marcxml',
    metadata TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS borrowers (
    borrowernumber INTEGER PRIMARY KEY,
    userid TEXT UNIQUE NOT NULL,
    role TEXT NOT NULL DEFAULT 'patron',
    cardnumber TEXT NOT NULL
);

-- FTS5 full-text index for deterministic keyword search (V0 baseline)
CREATE VIRTUAL TABLE IF NOT EXISTS biblio_fts USING fts5(
    biblionumber UNINDEXED,
    title,
    author,
    abstract,
    tokenize='porter unicode61'
);

-- Assignment 2 & 3 AI-Support tables (isolated from Koha tables)
CREATE TABLE IF NOT EXISTS model_version (
    model_name TEXT PRIMARY KEY,
    dimension INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vector_index (
    biblionumber INTEGER NOT NULL REFERENCES biblio(biblionumber),
    model_name TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    embedding BLOB NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (biblionumber, model_name)
);

CREATE TABLE IF NOT EXISTS ai_search_result (
    request_id TEXT PRIMARY KEY,
    query_sha TEXT NOT NULL,
    masked_query TEXT NOT NULL,
    status TEXT NOT NULL,
    confidence REAL,
    model_version TEXT,
    latency_ms INTEGER NOT NULL,
    top_ids_json TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'none',
    reviewer TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_feedback (
    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL REFERENCES ai_search_result(request_id),
    biblionumber INTEGER NOT NULL,
    rating TEXT NOT NULL,
    reason TEXT DEFAULT '',
    comment TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_event_log (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    error_code TEXT,
    latency_ms INTEGER NOT NULL,
    query_sha TEXT NOT NULL,
    created_at TEXT NOT NULL
);
