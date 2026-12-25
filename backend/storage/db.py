"""
Tiny Postgres helper using pg8000 (pure Python, no compiled wheels).
Active only when the DATABASE_URL environment variable is set; otherwise every caller falls back
to local files, so local development and the tests need no database.
"""

import os
from urllib.parse import unquote, urlparse

_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS diagnoses (
        id TEXT PRIMARY KEY,
        created_at TEXT,
        test_name TEXT,
        module TEXT,
        error_type TEXT,
        root_cause TEXT,
        confidence DOUBLE PRECISION,
        model_used TEXT,
        top_match_id TEXT,
        kb_entry_used TEXT,
        feedback TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_failures (
        id TEXT PRIMARY KEY,
        created_at TEXT,
        test_name TEXT,
        module TEXT,
        error_type TEXT,
        error_message TEXT,
        stacktrace TEXT,
        log_text TEXT,
        known_issue_id TEXT,
        resolution TEXT,
        search_text TEXT
    )
    """,
]

_schema_ready = False


def enabled() -> bool:
    return bool(os.environ.get("DATABASE_URL", "").strip())


def _connect():
    import pg8000.native  # imported lazily so the tests do not need the package

    url = urlparse(os.environ["DATABASE_URL"].strip())
    return pg8000.native.Connection(
        user=unquote(url.username or ""),
        password=unquote(url.password or ""),
        host=url.hostname,
        port=url.port or 5432,
        database=(url.path or "/").lstrip("/"),
        ssl_context=True,
        timeout=15,
    )


def run(sql: str, **params):
    """Run one statement on a fresh connection and return its rows (a list of lists)."""
    global _schema_ready
    conn = _connect()
    try:
        if not _schema_ready:
            for statement in _SCHEMA:
                conn.run(statement)
            _schema_ready = True
        return conn.run(sql, **params)
    finally:
        conn.close()