import json
import os

from storage.knowledge_base import KB_PATH, KnowledgeEntry

CATEGORIES = {"assertion_failure", "dependency_or_import", "build_or_compile", "runtime_exception",
              "environment_or_infra"}


def _entries():
    with open(KB_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_entries_are_complete_unique_and_categorised():
    entries = _entries()
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids))
    for e in entries:
        item = KnowledgeEntry(**e)  # fails on missing or unknown fields
        assert item.category in CATEGORIES, e["id"]
        assert item.title and item.root_cause and item.resolution and item.tags, e["id"]


def test_every_synthetic_log_points_to_an_existing_entry():
    ids = {e["id"] for e in _entries()}
    meta = os.path.join(os.path.dirname(KB_PATH), "synthetic_logs_metadata.json")
    with open(meta, encoding="utf-8") as f:
        for log in json.load(f):
            assert log.get("known_issue_id") in ids | {None}, log["id"]