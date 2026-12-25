"""
Build the PUBLIC demo index: synthetic logs + hand-labeled real failures.

Real log text is NOT stored (third-party content). Only the parsed error line, the hand label and
the source run URL are kept. Embeddings are computed from the same search text as before.

Stop the server first, run from the backend folder:  python build_public_index.py
"""

import csv
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

from evaluation.run_real_eval import COARSE
from ingestion.log_parser import parse_log
from storage.faiss_store import FAISSStore, FailureRecord, INDEX_PATH, META_PATH

DATA_DIR = BACKEND_DIR / "data"
SYNTHETIC_PATH = DATA_DIR / "synthetic_logs_metadata.json"
CSV_PATH = DATA_DIR / "real_logs" / "labels.csv"
LOG_DIR = DATA_DIR / "real_logs" / "logs"


def now():
    return datetime.now(timezone.utc).isoformat()


def add_synthetic(store):
    with open(SYNTHETIC_PATH, encoding="utf-8") as f:
        logs = json.load(f)
    for item in logs:
        parsed = parse_log(item["log_text"], test_name=item.get("test_name"), module=item.get("module"))
        store.add(FailureRecord(
            id=item["id"], test_name=parsed.test_name, module=parsed.module,
            error_type=parsed.error_type, error_message=parsed.error_message,
            stacktrace=parsed.stacktrace, log_text=item["log_text"],
            timestamp=item.get("timestamp", now()), known_issue_id=item.get("known_issue_id"),
            resolution=item.get("resolution"),
        ), parsed.to_search_text())
    return len(logs)


def add_real(store):
    added = missing = 0
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            category = row["category"].strip()
            if row.get("reviewed") != "yes" or category in ("", "skip"):
                continue
            path = LOG_DIR / f"{row['id']}.log"
            if not path.exists():
                missing += 1
                continue
            label = "other" if category == "other" else COARSE.get(category)
            parsed = parse_log(path.read_text(encoding="utf-8"))
            parts = []
            if label and label != "other":
                parts.append(f"hand-labeled category: {label}")
            parts.append(f"source: {row['run_url']}")
            store.add(FailureRecord(
                id=row["id"], test_name=parsed.test_name, module=parsed.module,
                error_type=parsed.error_type, error_message=parsed.error_message,
                stacktrace="",                                    # not stored
                log_text=f"{parsed.to_search_text()}\nSource run: {row['run_url']}",  # error line only
                timestamp=now(), known_issue_id=None, resolution="; ".join(parts),
            ), parsed.to_search_text())
            added += 1
    return added, missing


def main():
    index_path, meta_path = Path(INDEX_PATH), Path(META_PATH)
    if index_path.exists() and meta_path.exists():
        backup = index_path.parent / "rebuild_backup"
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(index_path, backup / index_path.name)
        shutil.copy2(meta_path, backup / meta_path.name)

    store = FAISSStore()
    n_syn = add_synthetic(store)
    n_real, n_missing = add_real(store)
    store.save()
    print(f"Synthetic: {n_syn}  Real: {n_real}  (log files missing: {n_missing})  Total: {store.size}")


if __name__ == "__main__":
    main()