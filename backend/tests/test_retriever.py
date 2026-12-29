from types import SimpleNamespace

from ingestion.log_parser import parse_log
from rag import retriever
from rag.ranking import dedupe


def _record(record_id, error="ValueError", message="x"):
    return SimpleNamespace(id=record_id, error_type=error, error_message=message)


def _patch(monkeypatch, failures, kb_entries):
    monkeypatch.setattr(retriever, "get_store", lambda: SimpleNamespace(search=lambda text, top_k: failures))
    monkeypatch.setattr(retriever, "get_kb", lambda: SimpleNamespace(search=lambda text, top_k: kb_entries))
    monkeypatch.setattr(retriever, "get_adjustments", lambda: SimpleNamespace(failures={}, kb={}))


def test_retrieve_applies_thresholds_and_picks_the_kb_entry(monkeypatch):
    kb_entry = SimpleNamespace(id="KB-1")
    _patch(monkeypatch, [(_record("A"), 0.9), (_record("B", message="y"), 0.1)], [(kb_entry, 0.95)])

    evidence = retriever.retrieve(parse_log("E   ValueError: x"))

    assert [record.id for record, _ in evidence.similar_failures] == ["A"]
    assert evidence.top_kb_entry is kb_entry
    assert evidence.top_similarity == 0.9


def test_retrieve_collapses_the_same_failure_seen_in_several_jobs(monkeypatch):
    _patch(monkeypatch, [(_record("A"), 0.95), (_record("B"), 0.94), (_record("C", message="other"), 0.9)], [])

    evidence = retriever.retrieve(parse_log("E   ValueError: x"))

    assert [record.id for record, _ in evidence.similar_failures] == ["A", "C"]


def test_dedupe_keeps_the_best_scoring_item_per_key():
    items = [(_record("A"), 0.9), (_record("B"), 0.8)]
    assert [item.id for item, _ in dedupe(items, lambda r: r.error_type)] == ["A"]