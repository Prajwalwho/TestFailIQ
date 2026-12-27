"""
Merge data/kb_additions.json into data/knowledge_base.json (upsert by id) and validate the result.
Entries with an existing id replace the old entry, new ids are added. The cached KB embeddings are
deleted so they are recomputed on the next run.

Run from the backend folder:  python merge_kb.py
"""

import json
import os
import re
import sys

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BACKEND_DIR, "data")
KB_PATH = os.path.join(DATA_DIR, "knowledge_base.json")
ADDITIONS_PATH = os.path.join(DATA_DIR, "kb_additions.json")
EMBEDDINGS_PATH = os.path.join(DATA_DIR, "kb_embeddings.npy")

FIELDS = {"id", "title", "error_type", "module", "description", "root_cause", "resolution",
          "fix_snippet", "tags", "category"}
CATEGORIES = {"assertion_failure", "dependency_or_import", "build_or_compile", "runtime_exception",
              "environment_or_infra"}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def validate(entry):
    problems = []
    if set(entry) != FIELDS:
        problems.append(f"fields differ (missing {sorted(FIELDS - set(entry))}, extra {sorted(set(entry) - FIELDS)})")
    if not re.fullmatch(r"KB-\d{3}", str(entry.get("id", ""))):
        problems.append("id must look like KB-012")
    if entry.get("category") not in CATEGORIES:
        problems.append(f"category must be one of {sorted(CATEGORIES)}")
    for key in FIELDS - {"tags"}:
        if not str(entry.get(key, "")).strip():
            problems.append(f"{key} is empty")
    tags = entry.get("tags")
    if not (isinstance(tags, list) and tags and all(isinstance(t, str) and t for t in tags)):
        problems.append("tags must be a non-empty list of strings")
    return problems


def main():
    base = load(KB_PATH)
    additions = load(ADDITIONS_PATH)

    seen, failed = set(), False
    for entry in additions:
        problems = validate(entry)
        if entry.get("id") in seen:
            problems.append("duplicate id inside kb_additions.json")
        seen.add(entry.get("id"))
        if problems:
            failed = True
            print(f"{entry.get('id', '?')}: " + "; ".join(problems))
    if failed:
        sys.exit("Nothing was changed. Fix the problems above and run again.")

    by_id = {e["id"]: e for e in base}
    updated = sum(1 for e in additions if e["id"] in by_id)
    added = len(additions) - updated
    for entry in additions:
        by_id[entry["id"]] = entry
    merged = sorted(by_id.values(), key=lambda e: int(e["id"].split("-")[1]))

    with open(KB_PATH, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if os.path.exists(EMBEDDINGS_PATH):
        os.remove(EMBEDDINGS_PATH)

    print(f"Updated {updated} entries, added {added}. Knowledge base now has {len(merged)} entries.")


if __name__ == "__main__":
    main()