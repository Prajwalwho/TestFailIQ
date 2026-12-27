"""
RAG ablation with a hosted model (Groq) instead of a local Ollama model.
Same design as run_rag_ablation.py: same prompts, evidence and scoring, temperature 0, fixed seed.
Results are cached in data/ablation_runs_groq.jsonl, so the run can be stopped and resumed. Calls that
fail (for example a rate limit) are not cached, so they are retried next time.

Needs GROQ_API_KEY in the environment. Run from the backend folder:
    python evaluation/run_rag_ablation_groq.py --limit 5     # quick test
    python evaluation/run_rag_ablation_groq.py               # all labeled failures
"""

import argparse
import json
import os
import sys
import time

import httpx

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from evaluation import run_rag_ablation as ablation
from evaluation.run_real_eval import load_documents
from ingestion.embedder import embed_batch
from rag import generator
from storage.knowledge_base import get_kb

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
ablation.RUNS_PATH = os.path.join(ablation.DATA_DIR, "ablation_runs_groq.jsonl")
ablation.RATINGS_PATH = os.path.join(ablation.DATA_DIR, "ablation_ratings_groq.json")


def groq_call(prompt, num_predict=600, temperature=0.0, seed=None):
    """Drop-in replacement for generator.call_llm that uses Groq and waits out short rate limits."""
    payload = {
        "model": generator.GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
        "temperature": temperature,
        "max_completion_tokens": 2000,
    }
    if seed is not None:
        payload["seed"] = seed
    headers = {"Authorization": f"Bearer {generator.GROQ_API_KEY}", "Content-Type": "application/json"}
    for _ in range(6):
        response = httpx.post(GROQ_URL, headers=headers, json=payload, timeout=generator.TIMEOUT)
        if response.status_code == 429:
            wait = float(response.headers.get("retry-after", 20))
            if wait > 120:
                raise RuntimeError(f"rate limit: Groq asks to wait {wait:.0f}s (daily limit?)")
            print(f"   rate limited, waiting {wait:.0f}s")
            time.sleep(wait + 1)
            continue
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return generator.LLMDiagnosis.model_validate(json.loads(content)).model_dump()
    raise RuntimeError("rate limit did not clear after several retries")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="only the first N failures (fixed order)")
    args = parser.parse_args()

    if not generator.GROQ_API_KEY:
        raise SystemExit("GROQ_API_KEY is not set in this terminal.")

    generator.call_llm = groq_call
    generator.OLLAMA_MODEL = generator.GROQ_MODEL  # the results file records the model name

    docs = load_documents()
    queries = ablation.ordered_queries(docs, args.limit)
    cache = ablation.load_cache()
    E = embed_batch([d["parsed"].to_search_text() for d in docs])
    kb = get_kb()
    print(f"{len(queries)} failures x 2 conditions with {generator.GROQ_MODEL}. Cached, so you can stop and resume.\n")

    stop = False
    for n, q in enumerate(queries, 1):
        d = docs[q]
        evidence = ablation.build_evidence(q, docs, E, kb)
        for condition, ev in (("none", ablation.EMPTY), ("rag", evidence)):
            if (d["id"], condition) in cache:
                continue
            if condition == "rag" and not ablation.has_evidence(evidence):
                rec = {**cache[(d["id"], "none")], "condition": "rag", "reused": True}  # identical prompt
            else:
                rec = ablation.run_one(d, ev, condition)
            if rec["error"]:
                print(f"[{n}/{len(queries)}] {d['id']} {condition:<5}error: {rec['error']}")
                if "rate limit" in rec["error"]:
                    stop = True
                    break
                continue  # not cached, so it is retried on the next run
            ablation.append_cache(rec)
            cache[(d["id"], condition)] = rec
            print(f"[{n}/{len(queries)}] {d['id']} {condition:<5}{'reused' if rec['reused'] else str(rec['seconds']) + 's'}")
        if stop:
            print("\nStopping because of the rate limit. Run the same command later to resume.")
            break

    ablation.report(docs, queries, cache)


if __name__ == "__main__":
    main()