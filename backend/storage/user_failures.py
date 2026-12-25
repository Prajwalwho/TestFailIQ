"""
Failures added through /api/ingest ("Add to History").

The base index ships with the repo and is read-only on a free host, so anything users add would be
lost at every restart. When DATABASE_URL is set, each added failure is also saved in Postgres and
re-added to the in-memory index at startup. Without a database these functions do nothing.
"""

from storage import db
from storage.faiss_store import FailureRecord, FAISSStore

_INSERT = (
    "INSERT INTO user_failures (id, created_at, test_name, module, error_type, error_message, "
    "stacktrace, log_text, known_issue_id, resolution, search_text) VALUES "
    "(:id, :created_at, :test_name, :module, :error_type, :error_message, :stacktrace, "
    ":log_text, :known_issue_id, :resolution, :search_text) ON CONFLICT (id) DO NOTHING"
)
_SELECT = (
    "SELECT id, created_at, test_name, module, error_type, error_message, stacktrace, "
    "log_text, known_issue_id, resolution, search_text FROM user_failures ORDER BY created_at"
)


def save_user_failure(record: FailureRecord, search_text: str) -> None:
    if not db.enabled():
        return
    try:
        db.run(
            _INSERT,
            id=record.id, created_at=record.timestamp, test_name=record.test_name,
            module=record.module, error_type=record.error_type, error_message=record.error_message,
            stacktrace=record.stacktrace, log_text=record.log_text,
            known_issue_id=record.known_issue_id, resolution=record.resolution,
            search_text=search_text,
        )
    except Exception as e:
        print(f"[UserFailures] Could not save {record.id}: {type(e).__name__}: {e}")


def restore_user_failures(store: FAISSStore) -> int:
    """Re-add saved user failures to the in-memory index. Returns how many were added."""
    if not db.enabled():
        return 0
    try:
        rows = db.run(_SELECT)
    except Exception as e:
        print(f"[UserFailures] Could not load saved failures: {type(e).__name__}: {e}")
        return 0
    restored = 0
    for (rec_id, created_at, test_name, module, error_type, error_message, stacktrace,
         log_text, known_issue_id, resolution, search_text) in rows:
        if store.get_by_id(rec_id):
            continue
        record = FailureRecord(
            id=rec_id, test_name=test_name, module=module, error_type=error_type,
            error_message=error_message, stacktrace=stacktrace, log_text=log_text,
            timestamp=created_at, known_issue_id=known_issue_id, resolution=resolution,
        )
        store.add(record, search_text)
        restored += 1
    print(f"[UserFailures] Restored {restored} user-added failures from the database.")
    return restored