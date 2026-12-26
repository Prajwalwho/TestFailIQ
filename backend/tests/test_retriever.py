from types import SimpleNamespace

from ingestion.log_parser import parse_log
from rag import retriever


def test_retrieve_applies_thresholds_and_picks_the_kb_entry(monkeypatch):
    strong = SimpleNamespace(id="A")
    weak = SimpleNamespace(id="B")
    kb_entry = SimpleNamespace(id="KB-1")
    monkeypatch.setattr(
        retriever, "get_store",
        lambda: SimpleNamespace(search=lambda text, top_k: [(strong, 0.9), (weak, 0.1)]))
    monkeypatch.setattr(
        retriever, "get_kb",
        lambda: SimpleNamespace(search=lambda text, top_k: [(kb_entry, 0.95)]))
    monkeypatch.setattr(retriever, "get_adjustments", lambda: SimpleNamespace(failures={}, kb={}))

    evidence = retriever.retrieve(parse_log("E   ValueError: x"))

    assert [record.id for record, _ in evidence.similar_failures] == ["A"]
    assert evidence.top_kb_entry is kb_entry
    assert evidence.top_similarity == 0.9