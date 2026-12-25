
"""
LLM generator — calls local Ollama or Groq to produce a root-cause diagnosis.

The prompt contains the failing log, similar past failures and (only when strong enough) a known
issue. Evidence is marked as possibly unrelated so the model uses it only when it clearly fits.
If the LLM is unavailable or returns invalid output, the diagnosis falls back to the KB entry.

call_llm() and _build_prompt(ask_category=True) are also used by evaluation/run_rag_ablation.py.
"""

import json
import os
from dataclasses import dataclass
from typing import Optional

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from ingestion.log_parser import ParsedLog
from rag.confidence import confidence_from_similarity
from rag.retriever import RetrievedEvidence


OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")

FALLBACK_MODE_MSG = "(KB fallback — Ollama/LLM unavailable)"
FALLBACK_BAD_OUTPUT_MSG = "(KB fallback — invalid LLM output)"
FALLBACK_GROQ_MSG = "(KB fallback — Groq unavailable)"

TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "120"))
LOG_EXCERPT_CHARS = 1500


CATEGORIES = [
    "assertion_failure",
    "dependency_or_import",
    "build_or_compile",
    "runtime_exception",
    "environment_or_infra",
    "other",
]

CATEGORY_LEGEND = """Categories:
- assertion_failure: a test compared an expected value with an actual value and they differed
- dependency_or_import: a package, module, class or library version is missing or conflicting
- build_or_compile: the code failed to compile, type-check or build
- runtime_exception: the code raised an unexpected exception (null, type, value, index errors)
- environment_or_infra: timeout, network, file path, memory or disk, configuration, flaky or race problems, CI runner issues
- other: none of the above"""


@dataclass
class DiagnosisResult:
    root_cause: str
    confidence: float
    explanation: str
    next_steps: list[str]
    fix_snippet: Optional[str]
    model_used: str
    similar_failures_used: int
    kb_entry_used: Optional[str]


class LLMDiagnosis(BaseModel):
    """Schema the LLM's JSON must satisfy; anything else triggers the KB fallback."""

    root_cause: str = Field(min_length=1)
    explanation: Optional[str] = ""
    next_steps: list[str] = Field(default_factory=list)
    fix_snippet: Optional[str] = None
    category: Optional[str] = None

    @field_validator("next_steps", mode="before")
    @classmethod
    def _coerce_steps(cls, v):
        if isinstance(v, str):
            return [v]
        if isinstance(v, list):
            return [str(s) for s in v]
        return []

    @field_validator("fix_snippet", mode="before")
    @classmethod
    def _coerce_snippet(cls, v):
        if v is None or isinstance(v, str):
            return v or None
        return str(v)


def _build_prompt(
    parsed_log: ParsedLog,
    evidence: RetrievedEvidence,
    ask_category: bool = False
) -> str:

    similar_ctx = ""

    for i, (rec, score) in enumerate(evidence.similar_failures[:3], 1):
        similar_ctx += (
            f"\n[Past failure {i}] (similarity {score:.2f})\n"
            f"  Test: {rec.test_name}\n"
            f"  Error: {rec.error_type} — {rec.error_message}\n"
            f"  Module: {rec.module}\n"
        )

        if rec.resolution:
            similar_ctx += f"  Resolution: {rec.resolution}\n"

    kb_ctx = ""

    if evidence.top_kb_entry:
        kb = evidence.top_kb_entry

        kb_ctx = (
            f"\n[{kb.id}] {kb.title}\n"
            f"  Typical root cause: {kb.root_cause}\n"
            f"  Typical fix: {kb.resolution}\n"
            f"  Example: {kb.fix_snippet}\n"
        )

    category_block = f"\n{CATEGORY_LEGEND}\n" if ask_category else ""

    category_field = (
        f'  "category": "exactly one of: {", ".join(CATEGORIES)}",\n'
        if ask_category else ""
    )

    excerpt = parsed_log.raw_log[:LOG_EXCERPT_CHARS]

    return f"""You are an expert at diagnosing failing CI tests.

=== FAILING TEST ===
Framework: {parsed_log.framework}
Test: {parsed_log.test_name}
Module: {parsed_log.module}
Error: {parsed_log.error_type}: {parsed_log.error_message}

=== LOG EXCERPT (truncated) ===
{excerpt}

=== SIMILAR PAST FAILURES (retrieved automatically, may be unrelated) ==={similar_ctx if similar_ctx else " (none)"}

=== POSSIBLY RELATED KNOWN ISSUE (retrieved automatically, often wrong) ==={kb_ctx if kb_ctx else " (none)"}

=== INSTRUCTIONS ===
Diagnose THIS failure from the log. Use a past failure or the known issue only if it clearly matches the
error above; if it does not match, ignore it. Do not invent details that are not in the log.
{category_block}Return valid JSON with exactly this schema:
{{
  "root_cause": "1-2 sentences",
{category_field}  "explanation": "2-4 sentences",
  "next_steps": ["step 1", "step 2", "step 3"],
  "fix_snippet": "short code or command, or an empty string"
}}
Only output the JSON object."""


def call_llm(
    prompt: str,
    num_predict: int = 800,
    temperature: float = 0.2,
    seed: Optional[int] = None
) -> dict:
    """Call Ollama and return the validated diagnosis as a dict."""

    options = {
        "temperature": temperature,
        "num_predict": num_predict
    }

    if seed is not None:
        options["seed"] = seed

    response = httpx.post(
        OLLAMA_URL,
        json={
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "keep_alive": "30m",
            "options": options,
        },
        timeout=TIMEOUT,
    )

    response.raise_for_status()

    return LLMDiagnosis.model_validate(
        json.loads(response.json()["response"])
    ).model_dump()


def call_groq(prompt: str) -> dict:
    """Call Groq API using its OpenAI-compatible endpoint."""

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
    }

    response = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers=headers,
        json=payload,
        timeout=TIMEOUT,
    )

    response.raise_for_status()

    raw_content = response.json()["choices"][0]["message"]["content"]

    return LLMDiagnosis.model_validate(
        json.loads(raw_content)
    ).model_dump()


def _confidence(evidence: RetrievedEvidence) -> float:
    return confidence_from_similarity(evidence.top_similarity)


def generate_diagnosis(
    parsed_log: ParsedLog,
    evidence: RetrievedEvidence
) -> DiagnosisResult:
    """Ask Groq or Ollama for a diagnosis; fall back to KB data if anything goes wrong."""

    prompt = _build_prompt(parsed_log, evidence)

    if GROQ_API_KEY:
        try:
            data = call_groq(prompt)
            model_used = f"Groq ({GROQ_MODEL})"

        except httpx.HTTPError as e:
            body = getattr(
                getattr(e, "response", None),
                "text",
                ""
            )[:300]

            print(
                f"[Generator] Groq request failed: "
                f"{type(e).__name__}: {e} {body}"
            )

            data = _fallback_from_evidence(evidence)
            model_used = FALLBACK_GROQ_MSG

        except (json.JSONDecodeError, KeyError, ValidationError) as e:
            print(
                f"[Generator] Invalid Groq output: "
                f"{type(e).__name__}: {e}"
            )

            data = _fallback_from_evidence(evidence)
            model_used = FALLBACK_BAD_OUTPUT_MSG

    else:
        model_used = OLLAMA_MODEL

        try:
            data = call_llm(prompt)

        except httpx.HTTPError as e:
            print(
                f"[Generator] Ollama request failed: "
                f"{type(e).__name__}: {e}"
            )

            data = _fallback_from_evidence(evidence)
            model_used = FALLBACK_MODE_MSG

        except (json.JSONDecodeError, KeyError, ValidationError) as e:
            print(
                f"[Generator] Invalid LLM output: "
                f"{type(e).__name__}: {e}"
            )

            data = _fallback_from_evidence(evidence)
            model_used = FALLBACK_BAD_OUTPUT_MSG

    return DiagnosisResult(
        root_cause=data.get("root_cause") or "Unable to determine root cause.",
        confidence=_confidence(evidence),
        explanation=data.get("explanation") or "",
        next_steps=data.get("next_steps", []),
        fix_snippet=data.get("fix_snippet"),
        model_used=model_used,
        similar_failures_used=len(evidence.similar_failures),
        kb_entry_used=(
            evidence.top_kb_entry.id
            if evidence.top_kb_entry else None
        ),
    )


def _fallback_from_evidence(evidence: RetrievedEvidence) -> dict:
    """Structured fallback when the LLM is unavailable."""

    if evidence.top_kb_entry:
        kb = evidence.top_kb_entry

        return {
            "root_cause": kb.root_cause,
            "explanation": kb.description,
            "next_steps": [kb.resolution],
            "fix_snippet": kb.fix_snippet,
        }

    return {
        "root_cause": "No similar failures or known issues found.",
        "explanation": "The retrieval system found no matching evidence for this failure.",
        "next_steps": [
            "Review the stacktrace manually.",
            "Check recent code changes in the affected module.",
            "Search the codebase for the failing method.",
        ],
        "fix_snippet": None,
    }
