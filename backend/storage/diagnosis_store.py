"""
Persistent store for diagnoses (one record per /api/diagnose call).
Feedback is attached to a diagnosis, not to an indexed failure.

Storage: Postgres when DATABASE_URL is set (survives restarts on free hosts), otherwise a local
JSON file. A database error is logged and never breaks a diagnosis.
"""

import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional

from storage import db

STORE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "diagnoses.json")

_SELECT = (
    "SELECT id, created_at, test_name, module, error_type, root_cause, confidence, "
    "model_used, top_match_id, kb_entry_used, feedback FROM diagnoses ORDER BY created_at"
)
_INSERT = (
    "INSERT INTO diagnoses (id, created_at, test_name, module, error_type, root_cause, "
    "confidence, model_used, top_match_id, kb_entry_used, feedback) VALUES "
    "(:id, :created_at, :test_name, :module, :error_type, :root_cause, :confidence, "
    ":model_used, :top_match_id, :kb_entry_used, :feedback) ON CONFLICT (id) DO NOTHING"
)


@dataclass
class DiagnosisRecord:
    id: str
    timestamp: str
    test_name: str
    module: str
    error_type: str
    root_cause: str
    confidence: float
    model_used: str
    top_match_id: Optional[str] = None     # id of the top similar failure
    kb_entry_used: Optional[str] = None
    feedback: Optional[str] = None         # "correct" | "incorrect" | None


class DiagnosisStore:
    def __init__(self):
        self.records: list[DiagnosisRecord] = []
        self.load()

    def load(self) -> None:
        if db.enabled():
            try:
                self.records = [DiagnosisRecord(*row) for row in db.run(_SELECT)]
                print(f"[DiagnosisStore] Loaded {len(self.records)} diagnoses from the database.")
                return
            except Exception as e:
                print(f"[DiagnosisStore] Database load failed ({type(e).__name__}: {e}); using the local file.")
        if os.path.exists(STORE_PATH):
            with open(STORE_PATH, encoding="utf-8") as f:
                self.records = [DiagnosisRecord(**item) for item in json.load(f)]

    def save(self) -> None:
        with open(STORE_PATH, "w", encoding="utf-8") as f:
            json.dump([asdict(r) for r in self.records], f, indent=2)

    def _persist_new(self, record: DiagnosisRecord) -> None:
        if db.enabled():
            try:
                values = asdict(record)
                values["created_at"] = values.pop("timestamp")
                db.run(_INSERT, **values)
            except Exception as e:
                print(f"[DiagnosisStore] Could not save {record.id} to the database: {type(e).__name__}: {e}")
            return
        self.save()

    def add(self, **fields) -> DiagnosisRecord:
        record = DiagnosisRecord(
            id=f"DX-{uuid.uuid4().hex[:8].upper()}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            **fields,
        )
        self.records.append(record)
        self._persist_new(record)
        return record

    def update_feedback(self, diagnosis_id: str, feedback: str) -> bool:
        for r in self.records:
            if r.id == diagnosis_id:
                r.feedback = feedback
                if db.enabled():
                    try:
                        db.run("UPDATE diagnoses SET feedback = :feedback WHERE id = :id",
                               feedback=feedback, id=diagnosis_id)
                    except Exception as e:
                        print(f"[DiagnosisStore] Could not save feedback for {diagnosis_id}: {type(e).__name__}: {e}")
                else:
                    self.save()
                return True
        return False

    def get_all(self) -> list[DiagnosisRecord]:
        return list(self.records)


_store: DiagnosisStore | None = None


def get_diagnosis_store() -> DiagnosisStore:
    global _store
    if _store is None:
        _store = DiagnosisStore()
    return _store