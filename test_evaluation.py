"""Tests for the evaluation module and the /eval API. No Gemini calls.

Question embeddings are faked with the stored vector of a chunk on the right
page, and answers are faked, so the numbers are predictable.
Run with: python -m pytest test_evaluation.py
"""

import time

import jwt
import numpy as np
import pytest
from fastapi.testclient import TestClient

import evaluation
import main

SUPABASE_URL = "https://example-project.supabase.co"
SECRET = "test-legacy-secret-that-is-long-enough-32b"
ALICE = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


def headers():
    token = jwt.encode(
        {"sub": ALICE, "aud": "authenticated", "iss": f"{SUPABASE_URL}/auth/v1", "exp": int(time.time()) + 3600},
        SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def fakes(monkeypatch):
    index, metadata = evaluation.load_benchmark_store()
    cases = {c["question"]: c for c in evaluation.load_benchmark()["cases"]}
    rng = np.random.default_rng(1)

    def fake_embed(question):
        pages = cases.get(question, {}).get("expected_pages") or []
        for position, item in enumerate(metadata):
            if pages and item["page_number"] == pages[0]:
                return index.reconstruct(position)
        vector = rng.normal(size=index.d).astype(np.float32)
        return vector / np.linalg.norm(vector)

    def fake_answer(question, retrieval_results, **_):
        case = cases[question]
        if not case.get("answerable", True):
            return {"answer": "I could not find the answer in the uploaded document.", "sources": []}
        words = " ".join(k.split("|")[0] for k in case["answer_keywords"])
        top = retrieval_results[0]
        return {
            "answer": f"{words} [1]",
            "sources": [{"citation": 1, "document": top["document"], "page_number": top["page_number"]}],
        }

    monkeypatch.setattr(evaluation, "embed_query", fake_embed)
    monkeypatch.setattr(evaluation, "generate_grounded_answer", fake_answer)
    return index, metadata


def test_benchmark_files_match():
    index, metadata = evaluation.load_benchmark_store()
    benchmark = evaluation.load_benchmark()
    pages = {m["page_number"] for m in metadata}
    assert index.ntotal == len(metadata) > 0
    for case in benchmark["cases"]:
        assert set(case["expected_pages"]) <= pages, case["id"]


def test_keyword_match_and_not_found():
    result = evaluation.keyword_match("Ping uses ICMP over 1 Gbps", ["icmp", "1 Gbps|1Gbps", "udp"])
    assert result["matched"] == ["icmp", "1 Gbps|1Gbps"] and result["missing"] == ["udp"]
    assert evaluation.said_not_found("I could not find the answer in the uploaded document.")
    assert not evaluation.said_not_found("CAT6 runs at 250 MHz.")


def test_normalize_cases_rejects_empty():
    with pytest.raises(ValueError):
        evaluation.normalize_cases([])
    with pytest.raises(ValueError):
        evaluation.normalize_cases([{"question": "x"}])
    assert evaluation.normalize_cases([{"question": "x", "answerable": False}])[0]["expected_pages"] == []


def test_run_benchmark_scores(fakes):
    index, metadata = fakes
    benchmark = evaluation.load_benchmark()
    report = evaluation.run_evaluation(benchmark["cases"], index, metadata, top_k=5)
    summary = report["summary"]
    assert summary["cases"] == len(benchmark["cases"]) and summary["errors"] == 0
    for mode in ("semantic", "keyword", "hybrid"):
        stats = summary["retrieval"][mode]
        assert 0 <= stats["hit_rate"] <= 1 and 0 <= stats["mrr"] <= 1 and 0 <= stats["recall"] <= 1
    # The fake embedding points at a right page, so semantic always hits.
    assert summary["retrieval"]["semantic"]["hit_rate"] == 1.0
    assert summary["retrieval"]["hybrid"]["hit_rate"] >= 0.9
    answers = summary["answers"]
    assert answers["refusal_accuracy"] == 1.0
    assert answers["answerable_accuracy"] == 1.0
    assert answers["cases"] == len(benchmark["cases"])


def test_failed_case_is_reported_not_raised(fakes, monkeypatch):
    index, metadata = fakes

    def broken(question):
        raise ValueError("quota exceeded")

    monkeypatch.setattr(evaluation, "embed_query", broken)
    report = evaluation.run_evaluation([{"question": "q", "expected_pages": [1]}], index, metadata, include_answers=False)
    assert report["summary"]["errors"] == 1 and "quota" in report["results"][0]["error"]
    assert report["summary"]["answers"] is None


def test_eval_api_saves_runs(fakes, monkeypatch, tmp_path):
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    client = TestClient(main.app)

    assert client.get("/eval/benchmark").json()["cases"]
    assert client.get("/eval/results", headers=headers()).json() == {"latest": None, "history": []}
    assert client.post("/eval/run", json={}).status_code == 401

    response = client.post("/eval/run", json={"include_answers": False}, headers=headers())
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["answers"] is None
    client.post("/eval/run", json={}, headers=headers())

    saved = client.get("/eval/results", headers=headers()).json()
    assert saved["latest"]["include_answers"] is True
    assert len(saved["history"]) == 2 and "results" not in saved["history"][0]
    assert (tmp_path / "users" / ALICE / "eval_runs.json").exists()

    # A custom test set needs documents in the library.
    custom = client.post(
        "/eval/run",
        json={"test_set": "custom", "cases": [{"question": "q", "expected_pages": [1]}]},
        headers=headers(),
    )
    assert custom.status_code == 404
