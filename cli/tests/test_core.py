import io
import json
import urllib.error

import pytest

from testfailiq import core

SAMPLE = {
    "parsed_log": {"error_type": "ModuleNotFoundError", "module": "dali", "test_name": "test_x",
                   "error_message": "No module named 'x'"},
    "diagnosis": {"root_cause": "Missing package", "confidence": 0.56, "explanation": "It is not installed.",
                  "next_steps": ["pip install x"], "fix_snippet": "```\npip install x\n```", "model_used": "fake"},
    "evidence": {"similar_failures": [{"test_name": "test_y", "similarity": 1.0, "resolution": "source: u"}]},
}


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(code, detail):
    body = io.BytesIO(json.dumps({"detail": detail}).encode())
    return urllib.error.HTTPError("http://x", code, "err", {}, body)


def test_excerpt_keeps_failure_context_and_drops_noise():
    lines = [f"noise {i}" for i in range(100)]
    lines.append("E   ModuleNotFoundError: No module named 'x'")
    lines += [f"after {i}" for i in range(100)]
    out = core.excerpt(lines)
    assert any("ModuleNotFoundError" in line for line in out)
    assert "noise 0" not in out
    assert len(out) < 40


def test_prepare_log_strips_colours_and_timestamps():
    raw = "2026-12-26T10:00:00.1234567Z \x1b[31mE   ValueError: bad\x1b[0m"
    assert core.prepare_log(raw) == "E   ValueError: bad"


def test_prepare_log_is_capped():
    raw = ("E   ValueError: " + "x" * 1000 + "\n") * 500
    assert len(core.prepare_log(raw)) <= core.MAX_LOG_CHARS


def test_confidence_labels():
    assert core.confidence_label(0.7)[0] == "High"
    assert core.confidence_label(0.4)[0] == "Medium"
    assert core.confidence_label(0.39)[0] == "Low"


def test_markdown_has_the_key_fields_and_a_safe_code_fence():
    md = core.to_markdown(SAMPLE, job_name="build (3.12)")
    assert "Missing package" in md
    assert "Medium (56%)" in md
    assert "pip install x" in md
    assert "````" in md  # fence is longer than the backticks inside the snippet
    assert "Similar past failures (1)" in md


def test_text_output_has_the_key_fields():
    text = core.to_text(SAMPLE)
    assert "ModuleNotFoundError" in text
    assert "Missing package" in text
    assert "Next steps:" in text


def test_diagnose_returns_the_json(monkeypatch):
    monkeypatch.setattr(core.urllib.request, "urlopen", lambda request, timeout=None: FakeResponse(SAMPLE))
    assert core.diagnose("E   ValueError: x")["diagnosis"]["root_cause"] == "Missing package"


def test_rate_limit_is_reported_and_not_retried(monkeypatch):
    calls = []

    def fake(request, timeout=None):
        calls.append(1)
        raise _http_error(429, "Rate limit reached.")

    monkeypatch.setattr(core.urllib.request, "urlopen", fake)
    with pytest.raises(core.DiagnoseError, match="Rate limit"):
        core.diagnose("E   ValueError: x")
    assert len(calls) == 1


def test_server_errors_are_retried(monkeypatch):
    calls = []

    def fake(request, timeout=None):
        calls.append(1)
        if len(calls) == 1:
            raise _http_error(502, "bad gateway")
        return FakeResponse(SAMPLE)

    monkeypatch.setattr(core.urllib.request, "urlopen", fake)
    monkeypatch.setattr(core.time, "sleep", lambda seconds: None)
    assert core.diagnose("E   ValueError: x")["diagnosis"]["model_used"] == "fake"
    assert len(calls) == 2