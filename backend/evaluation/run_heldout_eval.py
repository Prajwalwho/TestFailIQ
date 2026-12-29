"""
Held-out evaluation. Logs REAL-082 and later were collected and labeled AFTER the retrieval variant, the
knowledge base and the thresholds were frozen, so nothing was tuned on them.

Similar-failure retrieval searches an index made only of the earlier logs (REAL-001 to REAL-081), with the
same leave-one-run-out and near-duplicate rules as run_real_eval.py. The knowledge base is scored the same way
as in run_real_kb_eval.py. Thresholds are read from data/thresholds.json and are NOT re-tuned here.

Run from the backend folder:  python evaluation/run_heldout_eval.py
"""

import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone

import numpy as np

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from evaluation.run_real_eval import (allowed_indices, bm25_system, label_ranking, load_documents, safe,
                                      summarize, tokenize)
from evaluation.run_real_kb_eval import category_ranking
from ingestion.embedder import embed_batch
from ingestion.log_parser import DEFAULT_VARIANT
from rag.retriever import KB_MIN_SCORE, SIMILAR_MIN_SCORE
from storage.knowledge_base import get_kb

FIRST_NEW = 82
OUT_PATH = os.path.join(BACKEND_DIR, "data", "eval_heldout_results.json")


def number(doc):
    return int(doc["id"].split("-")[1])


def at_threshold(pos, neg, threshold):
    """pos: [(is_correct, top1_score)] for labeled logs; neg: [top1_score] for 'other' logs (always a mistake)."""
    correct = sum(1 for ok, s in pos if s >= threshold and ok)
    wrong = sum(1 for ok, s in pos if s >= threshold and not ok)
    unknown = sum(1 for s in neg if s >= threshold)
    answered = correct + wrong + unknown
    return {
        "threshold": threshold, "answered": answered,
        "precision": round(correct / answered, 3) if answered else None,
        "recall": round(correct / len(pos), 3) if pos else None,
    }


def show(title, results):
    print(f"\n{title}")
    print(f"{'system':<34}{'Hit@1 (95% CI)':>22}{'Hit@3':>8}{'MRR':>7}")
    for name, r in results.items():
        ci = f"{r['hit_at_1']:.0%} ({r['hit1_ci'][0]:.0%}-{r['hit1_ci'][1]:.0%})"
        print(f"{name:<34}{ci:>22}{r['hit_at_3']:>8.0%}{r['mrr']:>7.2f}")


def main():
    docs = load_documents()
    old = [i for i, d in enumerate(docs) if number(d) < FIRST_NEW]
    old_set = set(old)
    new_q = [i for i, d in enumerate(docs) if number(d) >= FIRST_NEW and d["label"] != "other"]
    new_other = [i for i, d in enumerate(docs) if number(d) >= FIRST_NEW and d["label"] == "other"]
    if len(new_q) < 20:
        print(f"Only {len(new_q)} labeled new logs (REAL-{FIRST_NEW:03d} and later). Label more first.")
        return
    counts = Counter(docs[i]["label"] for i in new_q)
    print(f"Variant {DEFAULT_VARIANT}. {len(old)} earlier logs form the index, {len(new_q)} new labeled logs are "
          f"queries, {len(new_other)} new 'other' logs act as unknowns.")
    for label, count in counts.most_common():
        print(f"   {label:<24}{count:>3}")

    E = embed_batch([d["parsed"].to_search_text() for d in docs])
    tokens = [tokenize(d["parsed"].to_search_text("no_names")) for d in docs]
    bm25 = bm25_system(tokens, docs)
    majority = [label for label, _ in Counter(docs[i]["label"] for i in old if docs[i]["label"] != "other").most_common()]

    def allowed_old(q):
        return np.array([j for j in allowed_indices(docs, q) if j in old_set], dtype=int)

    # Similar-failure retrieval
    sim_outcome, sim_pos, sim_neg, misses = [], [], [], []
    bm25_outcome, majority_outcome = [], []
    for q in new_q + new_other:
        allowed = allowed_old(q)
        if len(allowed) == 0:
            continue
        scores = E[allowed] @ E[q]
        top_score = float(scores.max())
        top = int(allowed[int(np.argmax(scores))])
        if docs[q]["label"] == "other":
            sim_neg.append(top_score)
            continue
        gold = docs[q]["label"]
        sim_outcome.append((gold, label_ranking(allowed[np.argsort(-scores, kind="stable")], docs)))
        bm25_outcome.append((gold, bm25(q, allowed)))
        majority_outcome.append((gold, majority))
        correct = docs[top]["label"] == gold
        sim_pos.append((correct, top_score))
        if not correct:
            misses.append((docs[q]["id"], gold, docs[top]["label"], round(top_score, 3), docs[q]["key_line"]))

    similar = {
        f"embedding / {DEFAULT_VARIANT}": summarize(sim_outcome),
        "bm25 / no_names": summarize(bm25_outcome),
        "majority class (baseline)": summarize(majority_outcome),
    }
    show("Similar-failure retrieval on held-out logs", similar)
    similar_threshold = at_threshold(sim_pos, sim_neg, SIMILAR_MIN_SCORE)
    print(f"\nAt the frozen threshold {SIMILAR_MIN_SCORE}: answered {similar_threshold['answered']}, "
          f"precision {similar_threshold['precision']}, recall {similar_threshold['recall']}")

    # Knowledge base
    kb = get_kb()
    n_entries = len(kb.get_all())
    kb_outcome, kb_pos, kb_neg = [], [], []
    for q in new_q + new_other:
        ranking = category_ranking(kb.search(docs[q]["parsed"].to_search_text(), top_k=n_entries))
        if not ranking:
            continue
        if docs[q]["label"] == "other":
            kb_neg.append(ranking[0][1])
            continue
        kb_outcome.append((docs[q]["label"], [c for c, _ in ranking]))
        kb_pos.append((ranking[0][0] == docs[q]["label"], ranking[0][1]))
    kb_results = {
        f"kb embedding / {DEFAULT_VARIANT}": summarize(kb_outcome),
        "majority class (baseline)": summarize([(g, majority) for g, _ in kb_outcome]),
    }
    show("Knowledge-base retrieval on held-out logs", kb_results)
    kb_threshold = at_threshold(kb_pos, kb_neg, KB_MIN_SCORE)
    print(f"\nAt the frozen threshold {KB_MIN_SCORE}: answered {kb_threshold['answered']}, "
          f"precision {kb_threshold['precision']}, recall {kb_threshold['recall']}")

    print(f"\nTop-1 misses for similar-failure retrieval ({len(misses)}):")
    for log_id, gold, predicted, score, key in misses[:20]:
        print(safe(f"   {log_id}: expected {gold}, got {predicted} (score {score})  {key[:80]}"))

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump({
            "generated_at": datetime.now(timezone.utc).isoformat(), "variant": DEFAULT_VARIANT,
            "index_logs": len(old), "queries": len(sim_outcome), "unknowns": len(sim_neg),
            "label_counts": dict(counts), "similar": similar, "similar_at_threshold": similar_threshold,
            "kb": kb_results, "kb_at_threshold": kb_threshold,
        }, f, indent=2)
    print(f"\nSaved -> {OUT_PATH}")


if __name__ == "__main__":
    main()