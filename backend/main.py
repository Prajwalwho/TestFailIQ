"""
FastAPI application — Test Failure Investigation Assistant backend.
"""

import os
# Prevent multi-threading memory explosion on multi-core host nodes (Render 512MB RAM)
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"

import json
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Add backend dir to path so imports work
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ingestion.log_parser import parse_log
from ingestion.redact import redact
from rag.generator import generate_diagnosis
from rag.retriever import retrieve
from routes_eval import router as eval_router
from security import diagnosis_slot, ingest_enabled, limit_diagnose, require_admin
from storage.diagnosis_store import get_diagnosis_store
from storage.faiss_store import FailureRecord, get_store
from storage.knowledge_base import get_kb
from storage.user_failures import restore_user_failures, save_user_failure

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
MAX_LOG_CHARS = 200_000

cors_origins_env = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").strip()
if cors_origins_env == "*":
    ALLOWED_ORIGINS = ["*"]
    ALLOW_CREDENTIALS = False
else:
    ALLOWED_ORIGINS = [o.strip() for o in cors_origins_env.split(",") if o.strip()]
    ALLOW_CREDENTIALS = True


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Startup ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Pre-load models, index synthetic logs on first run, and restore user-added failures."""
    store = get_store()
    get_kb()
    if store.size == 0:
        _ingest_synthetic_logs(store)
    restore_user_failures(store)
    yield


app = FastAPI(
    title="Test Failure Investigation Assistant",
    description="RAG-based CI/test log analysis and root-cause diagnosis.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=ALLOW_CREDENTIALS,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(eval_router)


def _ingest_synthetic_logs(store):
    """Ingest all synthetic logs from the metadata index."""
    meta_path = os.path.join(DATA_DIR, "synthetic_logs_metadata.json")
    if not os.path.exists(meta_path):
        print("[Startup] No synthetic logs found. Run data/generate_synthetic_logs.py first.")
        return

    with open(meta_path, encoding="utf-8") as f:
        logs = json.load(f)

    for log_data in logs:
        parsed = parse_log(
            log_data["log_text"],
            test_name=log_data.get("test_name"),
            module=log_data.get("module"),
        )
        record = FailureRecord(
            id=log_data["id"],
            test_name=parsed.test_name,
            module=parsed.module,
            error_type=parsed.error_type,
            error_message=parsed.error_message,
            stacktrace=parsed.stacktrace,
            log_text=log_data["log_text"],
            timestamp=log_data.get("timestamp", _now()),
            known_issue_id=log_data.get("known_issue_id"),
            resolution=log_data.get("resolution"),
        )
        store.add(record, parsed.to_search_text())

    store.save()
    print(f"[Startup] Indexed {len(logs)} synthetic logs.")


# ── Schemas ──────────────────────────────────────────────────────────────────
class IngestRequest(BaseModel):
    log_text: str = Field(min_length=1, max_length=MAX_LOG_CHARS)
    test_name: Optional[str] = None
    module: Optional[str] = None
    known_issue_id: Optional[str] = None
    resolution: Optional[str] = None


class DiagnoseRequest(BaseModel):
    log_text: str = Field(min_length=1, max_length=MAX_LOG_CHARS)
    test_name: Optional[str] = None
    module: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)


class FeedbackRequest(BaseModel):
    diagnosis_id: str
    feedback: str  # "correct" | "incorrect"


# ── Routes ───────────────────────────────────────────────────────────────────
def _peak_memory_mb():
    """Peak resident memory of this process in MB (Linux only; None elsewhere)."""
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except Exception:
        return None


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "indexed_failures": get_store().size,
        "ingest_enabled": ingest_enabled(),
        "peak_memory_mb": _peak_memory_mb(),
    }


@app.post("/api/ingest", dependencies=[Depends(require_admin)])
def ingest(req: IngestRequest):
    """Ingest a new CI log into the vector store (admin only; secrets are masked first)."""
    log_text, _ = redact(req.log_text)
    parsed = parse_log(log_text, test_name=req.test_name, module=req.module)
    record = FailureRecord(
        id=f"LOG-{uuid.uuid4().hex[:8].upper()}",
        test_name=parsed.test_name,
        module=parsed.module,
        error_type=parsed.error_type,
        error_message=parsed.error_message,
        stacktrace=parsed.stacktrace,
        log_text=log_text,
        timestamp=_now(),
        known_issue_id=req.known_issue_id,
        resolution=req.resolution,
    )
    store = get_store()
    store.add(record, parsed.to_search_text())
    store.save()
    save_user_failure(record, parsed.to_search_text())
    return {"success": True, "id": record.id, "parsed": {
        "test_name": parsed.test_name,
        "module": parsed.module,
        "error_type": parsed.error_type,
        "error_message": parsed.error_message,
    }}


@app.post("/api/diagnose", dependencies=[Depends(limit_diagnose)])
def diagnose(req: DiagnoseRequest):
    """Run full RAG pipeline: mask secrets → parse → retrieve → generate diagnosis."""
    log_text, redactions = redact(req.log_text)
    with diagnosis_slot():
        parsed = parse_log(log_text, test_name=req.test_name, module=req.module)
        evidence = retrieve(parsed, top_k=req.top_k)
        result = generate_diagnosis(parsed, evidence)

    top_match_id = evidence.similar_failures[0][0].id if evidence.similar_failures else None
    dx = get_diagnosis_store().add(
        test_name=parsed.test_name,
        module=parsed.module,
        error_type=parsed.error_type,
        root_cause=result.root_cause,
        confidence=result.confidence,
        model_used=result.model_used,
        top_match_id=top_match_id,
        kb_entry_used=result.kb_entry_used,
    )

    return {
        "diagnosis_id": dx.id,
        "redactions": redactions,
        "parsed_log": {
            "test_name": parsed.test_name,
            "module": parsed.module,
            "error_type": parsed.error_type,
            "error_message": parsed.error_message,
            "framework": parsed.framework,
        },
        "diagnosis": {
            "root_cause": result.root_cause,
            "confidence": result.confidence,
            "explanation": result.explanation,
            "next_steps": result.next_steps,
            "fix_snippet": result.fix_snippet,
            "model_used": result.model_used,
        },
        "evidence": {
            "similar_failures": [
                {
                    "id": r.id,
                    "test_name": r.test_name,
                    "module": r.module,
                    "error_type": r.error_type,
                    "error_message": r.error_message,
                    "similarity": round(s, 3),
                    "timestamp": r.timestamp,
                    "resolution": r.resolution,
                }
                for r, s in evidence.similar_failures
            ],
            "kb_matches": [
                {
                    "id": e.id,
                    "title": e.title,
                    "error_type": e.error_type,
                    "root_cause": e.root_cause,
                    "resolution": e.resolution,
                    "fix_snippet": e.fix_snippet,
                    "similarity": round(s, 3),
                }
                for e, s in evidence.kb_matches
            ],
        },
    }


@app.get("/api/failures")
def list_failures():
    """Return all indexed failures."""
    store = get_store()
    return {
        "total": store.size,
        "failures": [
            {
                "id": r.id,
                "test_name": r.test_name,
                "module": r.module,
                "error_type": r.error_type,
                "error_message": r.error_message,
                "timestamp": r.timestamp,
                "resolution": r.resolution,
            }
            for r in store.get_all()
        ],
    }


@app.get("/api/failures/{failure_id}")
def get_failure(failure_id: str):
    record = get_store().get_by_id(failure_id)
    if not record:
        raise HTTPException(status_code=404, detail="Failure not found")
    return {
        "id": record.id,
        "test_name": record.test_name,
        "module": record.module,
        "error_type": record.error_type,
        "error_message": record.error_message,
        "stacktrace": record.stacktrace,
        "log_text": record.log_text,
        "timestamp": record.timestamp,
        "known_issue_id": record.known_issue_id,
        "resolution": record.resolution,
    }


@app.get("/api/knowledge")
def list_knowledge():
    """Return all knowledge base entries."""
    kb = get_kb()
    return {
        "total": len(kb.entries),
        "entries": [
            {
                "id": e.id,
                "title": e.title,
                "error_type": e.error_type,
                "module": e.module,
                "description": e.description,
                "root_cause": e.root_cause,
                "resolution": e.resolution,
                "fix_snippet": e.fix_snippet,
                "tags": e.tags,
                "category": e.category,
            }
            for e in kb.get_all()
        ],
    }


@app.post("/api/feedback")
def submit_feedback(req: FeedbackRequest):
    """Mark a diagnosis as correct or incorrect."""
    if req.feedback not in ("correct", "incorrect"):
        raise HTTPException(status_code=400, detail="feedback must be 'correct' or 'incorrect'")
    if not get_diagnosis_store().update_feedback(req.diagnosis_id, req.feedback):
        raise HTTPException(status_code=404, detail="Diagnosis not found")
    return {"success": True, "diagnosis_id": req.diagnosis_id, "feedback": req.feedback}


@app.get("/api/metrics")
def get_metrics():
    """Feedback counts. (The old self-retrieval score was removed: it measured the parser, not retrieval.)"""
    diagnoses = get_diagnosis_store().get_all()
    correct = sum(1 for d in diagnoses if d.feedback == "correct")
    incorrect = sum(1 for d in diagnoses if d.feedback == "incorrect")
    pending = sum(1 for d in diagnoses if d.feedback is None)
    rated = correct + incorrect
    return {
        "total_indexed": get_store().size,
        "total_diagnoses": len(diagnoses),
        "feedback_correct": correct,
        "feedback_incorrect": incorrect,
        "feedback_pending": pending,
        "resolution_rate": round(correct / rated, 3) if rated else 0.0,
    }


STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
if os.path.isdir(STATIC_DIR):
    assets_dir = os.path.join(STATIC_DIR, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        file_path = os.path.join(STATIC_DIR, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)