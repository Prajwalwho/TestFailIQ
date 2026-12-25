"""
Embedding engine using fastembed (ONNX runtime, no PyTorch).
Same model as before: all-MiniLM-L6-v2 (384 dimensions), mean pooled and normalised.
Much smaller memory footprint, so it fits in a 512MB container.
"""

import os

for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
            "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"

import numpy as np
from fastembed import TextEmbedding

_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".fastembed_cache")
_model = None


def get_model() -> TextEmbedding:
    global _model
    if _model is None:
        print(f"[Embedder] Loading model: {_MODEL_NAME}")
        _model = TextEmbedding(model_name=_MODEL_NAME, cache_dir=_CACHE_DIR, threads=1)
        print("[Embedder] Model loaded.")
    return _model


def _normalise(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return (vectors / np.maximum(norms, 1e-12)).astype("float32")


def embed_text(text: str) -> np.ndarray:
    """Embed a single string. Returns shape (384,)."""
    vec = np.array(list(get_model().embed([text])))[0]
    return _normalise(vec)


def embed_batch(texts: list[str]) -> np.ndarray:
    """Embed a list of strings. Returns shape (n, 384)."""
    vecs = np.array(list(get_model().embed(texts, batch_size=8)))
    return _normalise(vecs)