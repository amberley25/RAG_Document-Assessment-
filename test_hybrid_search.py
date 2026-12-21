"""Tests for hybrid (BM25 + FAISS) retrieval. No Gemini calls: vectors are made up.

Run with: python -m pytest test_hybrid_search.py
"""

import faiss
import numpy as np
import pytest

import hybrid_search
from hybrid_search import BM25Index, search, tokenize

TEXTS = [
    "RJ45 is an 8P8C modular connector used for Ethernet networking.",
    "CAT6 cables support 10 Gbps up to 55 meters and operate at 250 MHz.",
    "The tracert command shows every hop on the route to a host.",
    "Ping uses ICMP echo messages to test connectivity.",
    "The arp -a command displays the ARP cache.",
]


def unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


@pytest.fixture
def store():
    rng = np.random.default_rng(0)
    vectors = np.vstack([unit(rng.normal(size=8)) for _ in TEXTS]).astype(np.float32)
    index = faiss.IndexFlatL2(8)
    index.add(vectors)
    metadata = [
        {"chunk_id": f"c{i}", "document": "doc.pdf", "page_number": i + 1, "chunk_index": 0, "text": t}
        for i, t in enumerate(TEXTS)
    ]
    return index, metadata, vectors


def test_tokenize_keeps_codes_and_drops_stopwords():
    assert tokenize("What is the T568B and CAT6 wiring?") == ["t568b", "cat6", "wiring"]


def test_bm25_ranks_exact_term_first():
    scores = BM25Index(TEXTS).scores("which command shows the ARP cache")
    assert int(np.argmax(scores)) == 4
    assert BM25Index(TEXTS).scores("zzz unknown").sum() == 0


def test_semantic_mode_matches_faiss(store):
    index, metadata, vectors = store
    results = search("anything", index, metadata, top_k=3, mode="semantic", query_vector=vectors[2])
    assert results[0]["chunk_id"] == "c2"
    assert results[0]["distance"] == pytest.approx(0.0, abs=1e-5)
    assert [r["rank"] for r in results] == [1, 2, 3]


def test_keyword_mode_finds_term_semantic_misses(store):
    index, metadata, vectors = store
    # The query vector points at the RJ45 chunk, but the words point at tracert.
    results = search("tracert hop route", index, metadata, top_k=2, mode="keyword", query_vector=vectors[0])
    assert results[0]["chunk_id"] == "c2"
    assert results[0]["retrieval"]["keyword_rank"] == 1
    assert results[0]["distance"] > 0  # real distance, so llm.py's threshold still applies


def test_hybrid_combines_both_signals(store):
    index, metadata, vectors = store
    results = search("arp cache command", index, metadata, top_k=5, mode="hybrid", query_vector=vectors[4])
    assert results[0]["chunk_id"] == "c4"
    info = results[0]["retrieval"]
    assert info["mode"] == "hybrid" and info["semantic_rank"] == 1 and info["keyword_rank"] == 1
    # Every result has the fields the rest of the app reads.
    for r in results:
        assert {"chunk_id", "document", "page_number", "chunk_index", "text", "distance", "rank"} <= set(r)
    scores = [r["retrieval"]["rerank_score"] for r in results]
    assert scores == sorted(scores, reverse=True)


def test_hybrid_lifts_keyword_match_over_weak_semantic(store):
    index, metadata, vectors = store
    # Query vector halfway between ping and arp; the words say ICMP.
    query = unit(vectors[3] + vectors[4])
    results = search("ICMP echo", index, metadata, top_k=2, mode="hybrid", query_vector=query)
    assert results[0]["chunk_id"] == "c3"


def test_default_mode_and_embedding(monkeypatch, store):
    index, metadata, vectors = store
    monkeypatch.delenv("RETRIEVAL_MODE", raising=False)
    monkeypatch.setattr(hybrid_search, "embed_query", lambda q: vectors[1])
    results = search("CAT6 speed", index, metadata, top_k=1)
    assert results[0]["retrieval"]["mode"] == "hybrid"
    assert results[0]["chunk_id"] == "c1"
    monkeypatch.setenv("RETRIEVAL_MODE", "semantic")
    assert search("CAT6 speed", index, metadata, top_k=1)[0]["retrieval"]["mode"] == "semantic"


def test_errors(store):
    index, metadata, vectors = store
    with pytest.raises(ValueError):
        search("  ", index, metadata, query_vector=vectors[0])
    with pytest.raises(ValueError):
        search("q", index, metadata[:2], query_vector=vectors[0])
    with pytest.raises(ValueError):
        search("q", index, metadata, query_vector=np.ones(4, dtype=np.float32))
