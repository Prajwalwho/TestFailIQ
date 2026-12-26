import json

import httpx

from ingestion.log_parser import parse_log
from rag import generator
from rag.retriever import RetrievedEvidence

EMPTY = RetrievedEvidence([], [], None, 0.0)
GOOD = {"root_cause": "Missing module", "explanation": "x", "next_steps": ["pip install x"], "fix_snippet": None}


def _parsed():
    return parse_log("E   ModuleNotFoundError: No module named 'x'")


def _status_error(status):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError("boom", request=request, response=response)


def test_groq_success_reports_the_model(monkeypatch):
    monkeypatch.setattr(generator, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(generator, "call_groq", lambda prompt: dict(GOOD))
    result = generator.generate_diagnosis(_parsed(), EMPTY)
    assert result.model_used == f"Groq ({generator.GROQ_MODEL})"
    assert result.root_cause == "Missing module"


def test_groq_http_error_falls_back_with_groq_message(monkeypatch):
    def boom(prompt):
        raise _status_error(404)

    monkeypatch.setattr(generator, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(generator, "call_groq", boom)
    result = generator.generate_diagnosis(_parsed(), EMPTY)
    assert result.model_used == generator.FALLBACK_GROQ_MSG
    assert result.next_steps


def test_groq_invalid_json_falls_back(monkeypatch):
    def bad(prompt):
        raise json.JSONDecodeError("bad", "doc", 0)

    monkeypatch.setattr(generator, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(generator, "call_groq", bad)
    result = generator.generate_diagnosis(_parsed(), EMPTY)
    assert result.model_used == generator.FALLBACK_BAD_OUTPUT_MSG


def test_ollama_unreachable_falls_back(monkeypatch):
    def refused(prompt):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(generator, "GROQ_API_KEY", "")
    monkeypatch.setattr(generator, "call_llm", refused)
    result = generator.generate_diagnosis(_parsed(), EMPTY)
    assert result.model_used == generator.FALLBACK_MODE_MSG