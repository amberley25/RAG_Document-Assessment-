"""
Hybrid retrieval: keyword (BM25) + semantic (FAISS) search, then a rerank.

Semantic search finds passages that *mean* the same thing as the question, but
can miss exact terms such as command names ("tracert"), codes ("T568B") or
numbers. Keyword search finds those exact terms but misses paraphrases. Hybrid
search runs both and combines them:

    question
       |-- Gemini query embedding --> FAISS top-N  (semantic candidates)
       |-- BM25 over chunk text  ----> top-N       (keyword candidates)
       v
    Reciprocal Rank Fusion (merges the two ranked lists)
       v
    Rerank the fused candidates with a weighted score:
       semantic similarity + BM25 score + share of question terms in the chunk
       v
    top_k chunks (same fields as retriever.retrieve_relevant_chunks)

Everything here is plain Python + numpy + the FAISS index we already have: no
extra model, no extra download, so it fits a small Render instance. The only
network call is the one query embedding semantic search already needed.

Every returned chunk keeps a real FAISS L2 `distance` (also for chunks found
only by keyword), so llm.py's relevance threshold and the assessment
confidence score keep working unchanged.

Modes (env RETRIEVAL_MODE, default "hybrid"): "hybrid", "semantic", "keyword".
"""

import math
import os
import re
import threading
from collections import Counter, OrderedDict
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from embeddings import get_gemini_client

EMBEDDING_MODEL = "gemini-embedding-001"
MODES = ("semantic", "keyword", "hybrid")

# BM25 parameters (the usual defaults).
BM25_K1 = 1.5
BM25_B = 0.75

# Reciprocal Rank Fusion constant (60 is the value from the original paper).
RRF_K = 60

def _weight(name: str, default: float) -> float:
    try:
        return max(0.0, float(os.getenv(name, default)))
    except ValueError:
        return default


# Rerank weights. Semantic meaning still leads; keyword and term coverage lift
# chunks that contain the exact words of the question.
RERANK_SEMANTIC_WEIGHT = _weight("RERANK_SEMANTIC_WEIGHT", 0.55)
RERANK_KEYWORD_WEIGHT = _weight("RERANK_KEYWORD_WEIGHT", 0.30)
RERANK_COVERAGE_WEIGHT = _weight("RERANK_COVERAGE_WEIGHT", 0.15)

_STOPWORDS = frozenset(
    """a about above after again against all am an and any are as at be because been
    before being below between both but by can could did do does doing down during each
    few for from further had has have having he her here hers him his how i if in into is
    it its itself just me more most my no nor not of off on once only or other our ours out
    over own same she should so some such than that the their theirs them then there these
    they this those through to too under until up very was we were what when where which
    while who whom why will with would you your yours explain describe tell give list
    document documents mentioned according""".split()
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> List[str]:
    """Lower-case word tokens without stopwords. Keeps codes like 'cat6', 't568b'."""
    return [
        token
        for token in _TOKEN_RE.findall(str(text or "").lower())
        if token not in _STOPWORDS and (len(token) > 1 or token.isdigit())
    ]


class BM25Index:
    """Okapi BM25 over the text of each chunk (same order as the metadata)."""

    def __init__(self, texts: Sequence[str]):
        self.doc_tokens = [tokenize(text) for text in texts]
        self.term_freqs = [Counter(tokens) for tokens in self.doc_tokens]
        self.doc_lengths = np.array([len(tokens) for tokens in self.doc_tokens], dtype=np.float32)
        self.avg_length = float(self.doc_lengths.mean()) if len(self.doc_lengths) else 0.0
        document_freq: Counter = Counter()
        for freqs in self.term_freqs:
            document_freq.update(freqs.keys())
        total = len(self.doc_tokens)
        self.idf = {
            term: math.log(1 + (total - df + 0.5) / (df + 0.5)) for term, df in document_freq.items()
        }

    def scores(self, query: str) -> np.ndarray:
        terms = [term for term in dict.fromkeys(tokenize(query)) if term in self.idf]
        result = np.zeros(len(self.doc_tokens), dtype=np.float32)
        if not terms or not self.avg_length:
            return result
        norm = BM25_K1 * (1 - BM25_B + BM25_B * self.doc_lengths / self.avg_length)
        for term in terms:
            tf = np.array([freqs.get(term, 0) for freqs in self.term_freqs], dtype=np.float32)
            result += self.idf[term] * tf * (BM25_K1 + 1) / (tf + norm)
        return result


# BM25 indexes are rebuilt only when the set of chunks changes.
_BM25_CACHE: "OrderedDict[tuple, BM25Index]" = OrderedDict()
_BM25_CACHE_SIZE = 16
_BM25_LOCK = threading.Lock()


def get_bm25(metadata: List[Dict[str, Any]]) -> BM25Index:
    key = (len(metadata), hash(tuple(str(item.get("chunk_id")) for item in metadata)))
    with _BM25_LOCK:
        cached = _BM25_CACHE.get(key)
        if cached is not None:
            _BM25_CACHE.move_to_end(key)
            return cached
    bm25 = BM25Index([item.get("text", "") for item in metadata])
    with _BM25_LOCK:
        _BM25_CACHE[key] = bm25
        while len(_BM25_CACHE) > _BM25_CACHE_SIZE:
            _BM25_CACHE.popitem(last=False)
    return bm25


def resolve_mode(mode: Optional[str] = None) -> str:
    value = (mode or os.getenv("RETRIEVAL_MODE", "hybrid")).strip().lower()
    return value if value in MODES else "hybrid"


def embed_query(query: str) -> np.ndarray:
    """One Gemini embedding for the question (float32 vector)."""
    try:
        # Keep the client in a variable: google-genai closes a Client when it is
        # garbage collected, so a temporary one can close mid-request.
        client = get_gemini_client()
        result = client.models.embed_content(model=EMBEDDING_MODEL, contents=query)
        return np.array(result.embeddings[0].values, dtype=np.float32)
    except Exception as exc:
        raise ValueError(f"Failed to generate query embedding: {exc}") from exc


def _validate(query: str, index: Any, metadata: List[Dict[str, Any]]) -> None:
    if not query or not str(query).strip():
        raise ValueError("Query cannot be empty")
    if index is None or index.ntotal == 0:
        raise ValueError("FAISS index is empty")
    if not metadata:
        raise ValueError("Metadata list is empty")
    if index.ntotal != len(metadata):
        raise ValueError(
            f"Index-metadata mismatch: {index.ntotal} vectors but {len(metadata)} metadata entries"
        )


def _distances_for(index: Any, query_vector: np.ndarray, positions: Sequence[int]) -> Dict[int, float]:
    """Exact squared L2 distance (what IndexFlatL2 returns) for chosen chunks."""
    if not positions:
        return {}
    vectors = np.vstack([index.reconstruct(int(i)) for i in positions])
    diffs = vectors - query_vector.reshape(1, -1)
    values = np.einsum("ij,ij->i", diffs, diffs)
    return {int(i): float(v) for i, v in zip(positions, values)}


def _semantic_ranking(index: Any, query_vector: np.ndarray, limit: int) -> List[int]:
    k = min(limit, index.ntotal)
    _, indices = index.search(query_vector.reshape(1, -1), k)
    return [int(i) for i in indices[0] if i >= 0]


def _keyword_ranking(scores: np.ndarray, limit: int) -> List[int]:
    order = np.argsort(-scores, kind="stable")
    return [int(i) for i in order[:limit] if scores[i] > 0]


def _coverage(query_terms: List[str], text_tokens: List[str]) -> float:
    if not query_terms:
        return 0.0
    present = set(text_tokens)
    return sum(1 for term in query_terms if term in present) / len(query_terms)


def _min_max(values: Dict[int, float]) -> Dict[int, float]:
    if not values:
        return {}
    low, high = min(values.values()), max(values.values())
    if high - low < 1e-9:
        return {key: (1.0 if high > 0 else 0.0) for key in values}
    return {key: (value - low) / (high - low) for key, value in values.items()}


def _result(rank: int, position: int, metadata: List[Dict[str, Any]], distance: float, info: Dict[str, Any]):
    item = metadata[position]
    return {
        "rank": rank,
        "chunk_id": item["chunk_id"],
        "document": item["document"],
        "page_number": item["page_number"],
        "chunk_index": item["chunk_index"],
        "text": item["text"],
        "distance": float(distance),
        "retrieval": info,
    }


def search(
    query: str,
    index: Any,
    metadata: List[Dict[str, Any]],
    top_k: int = 5,
    mode: Optional[str] = None,
    query_vector: Optional[np.ndarray] = None,
) -> List[Dict[str, Any]]:
    """Return the top_k chunks for the query using the chosen retrieval mode.

    query_vector can be passed in to reuse one embedding across modes (the
    evaluation does this); otherwise it is computed here.
    """
    _validate(query, index, metadata)
    mode = resolve_mode(mode)
    top_k = max(1, int(top_k))

    if query_vector is None:
        query_vector = embed_query(str(query).strip())
    query_vector = np.asarray(query_vector, dtype=np.float32).reshape(-1)
    if query_vector.shape[0] != index.d:
        raise ValueError(
            f"Dimension mismatch: query embedding is {query_vector.shape[0]}D but FAISS index is {index.d}D"
        )

    if mode == "semantic":
        ranking = _semantic_ranking(index, query_vector, top_k)
        distances = _distances_for(index, query_vector, ranking)
        return [
            _result(rank, pos, metadata, distances[pos], {"mode": mode, "semantic_rank": rank})
            for rank, pos in enumerate(ranking, start=1)
        ]

    bm25 = get_bm25(metadata)
    keyword_scores = bm25.scores(query)

    if mode == "keyword":
        ranking = _keyword_ranking(keyword_scores, top_k)
        distances = _distances_for(index, query_vector, ranking)
        return [
            _result(
                rank, pos, metadata, distances[pos],
                {"mode": mode, "keyword_rank": rank, "keyword_score": round(float(keyword_scores[pos]), 4)},
            )
            for rank, pos in enumerate(ranking, start=1)
        ]

    # Hybrid: gather candidates from both, fuse ranks, then rerank.
    pool = max(top_k * 4, 20)
    semantic_ranking = _semantic_ranking(index, query_vector, pool)
    keyword_ranking = _keyword_ranking(keyword_scores, pool)
    semantic_rank = {pos: r for r, pos in enumerate(semantic_ranking, start=1)}
    keyword_rank = {pos: r for r, pos in enumerate(keyword_ranking, start=1)}

    fused: Dict[int, float] = {}
    for ranks in (semantic_rank, keyword_rank):
        for pos, r in ranks.items():
            fused[pos] = fused.get(pos, 0.0) + 1.0 / (RRF_K + r)
    candidates = sorted(fused, key=lambda pos: -fused[pos])[: max(top_k * 3, 15)]

    distances = _distances_for(index, query_vector, candidates)
    # Gemini embeddings are unit length, so cosine similarity = 1 - d / 2.
    semantic_norm = _min_max({pos: 1.0 - distances[pos] / 2.0 for pos in candidates})
    keyword_norm = _min_max({pos: float(keyword_scores[pos]) for pos in candidates})
    query_terms = list(dict.fromkeys(tokenize(query)))
    rerank = {}
    for pos in candidates:
        coverage = _coverage(query_terms, bm25.doc_tokens[pos])
        rerank[pos] = (
            RERANK_SEMANTIC_WEIGHT * semantic_norm[pos]
            + RERANK_KEYWORD_WEIGHT * keyword_norm[pos]
            + RERANK_COVERAGE_WEIGHT * coverage
        )

    ordered = sorted(candidates, key=lambda pos: (-rerank[pos], distances[pos]))[:top_k]
    results = []
    for rank, pos in enumerate(ordered, start=1):
        results.append(
            _result(
                rank, pos, metadata, distances[pos],
                {
                    "mode": mode,
                    "semantic_rank": semantic_rank.get(pos),
                    "keyword_rank": keyword_rank.get(pos),
                    "keyword_score": round(float(keyword_scores[pos]), 4),
                    "rerank_score": round(float(rerank[pos]), 4),
                },
            )
        )
    print(
        f"[INFO] Hybrid retrieval: {len(semantic_ranking)} semantic + {len(keyword_ranking)} keyword "
        f"candidates -> {len(candidates)} fused -> top {len(results)} after rerank"
    )
    return results


__all__ = ["BM25Index", "MODES", "embed_query", "resolve_mode", "search", "tokenize"]
