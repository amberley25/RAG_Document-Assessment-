import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rag_pipeline import run_rag_pipeline


VALID_STATUSES = {"FOUND", "PARTIALLY_FOUND", "NOT_FOUND", "ERROR"}

# Criteria are independent, so they are answered in parallel instead of one
# after another. Keep this small to stay inside Gemini rate limits.
MAX_PARALLEL_CRITERIA = max(1, int(os.getenv("ASSESS_MAX_WORKERS", "4")))


def _validate_criteria(criteria: List[Dict[str, str]]) -> None:
    """Validate the assessment criteria input."""
    if criteria is None:
        raise ValueError("Criteria cannot be None.")

    if not isinstance(criteria, list):
        raise TypeError("Criteria must be a list of dictionaries.")

    if not criteria:
        raise ValueError("Criteria list cannot be empty.")

    for index, item in enumerate(criteria, start=1):
        if not isinstance(item, dict):
            raise TypeError(f"Criterion at index {index} must be a dictionary.")

        if "criterion" not in item or "question" not in item:
            raise ValueError(
                f"Criterion at index {index} must contain both 'criterion' and 'question' keys."
            )

        criterion = str(item["criterion"]).strip()
        question = str(item["question"]).strip()

        if not criterion:
            raise ValueError(f"Criterion at index {index} cannot be empty.")

        if not question:
            raise ValueError(f"Question for criterion '{criterion}' cannot be empty.")


def _classify_answer(answer: str, retrieved_chunks: List[Dict[str, Any]], sources: List[Dict[str, Any]]) -> str:
    """Simple deterministic classification based on answer content and evidence."""
    if not answer or not str(answer).strip():
        return "NOT_FOUND"

    normalized = str(answer).strip()
    no_answer_markers = [
        "i could not find the answer in the uploaded document",
        "could not find the answer",
        "not found in the document",
        "not enough information",
    ]

    if any(marker in normalized.lower() for marker in no_answer_markers):
        return "NOT_FOUND"

    has_sources = bool(sources)
    has_evidence = bool(retrieved_chunks)

    if has_sources and has_evidence:
        return "FOUND"

    if has_evidence or has_sources:
        return "PARTIALLY_FOUND"

    return "NOT_FOUND"


def _similarity(distance: Any) -> Optional[float]:
    """Turn a FAISS L2 distance into a 0-1 similarity.

    Gemini embeddings are unit length and IndexFlatL2 returns the squared L2
    distance, so cosine similarity = 1 - distance / 2.
    """
    try:
        value = 1.0 - float(distance) / 2.0
    except (TypeError, ValueError):
        return None
    return max(0.0, min(1.0, value))


def _confidence(
    status: str,
    answer: str,
    sources: List[Dict[str, Any]],
    evidence: List[Dict[str, Any]],
) -> Tuple[int, str]:
    """A 0-100 score for how strongly the cited evidence supports the answer.

    It is a heuristic, not a probability. It combines:
      * the verdict (FOUND starts higher than PARTIALLY_FOUND; NOT_FOUND and
        ERROR score 0 because no evidence supports an answer),
      * how close the cited passages are to the question (embedding similarity),
      * how many distinct passages the answer cites ([n] markers).
    Returns (score, label) where label is High (>= 75), Medium (>= 50) or Low.
    """
    if status not in {"FOUND", "PARTIALLY_FOUND"}:
        return 0, "Low"

    distance_by_chunk = {
        item.get("chunk_id"): item.get("distance") for item in evidence or [] if item.get("chunk_id")
    }
    cited_numbers = {
        int(n)
        for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer or "")
        for n in group.split(",")
    }
    cited_sources = [s for s in sources or [] if s.get("citation") in cited_numbers] or list(sources or [])

    similarities = [
        sim
        for sim in (_similarity(distance_by_chunk.get(s.get("chunk_id"))) for s in cited_sources)
        if sim is not None
    ]
    if not similarities:
        similarities = [
            sim for sim in (_similarity(item.get("distance")) for item in evidence or []) if sim is not None
        ]
    best = max(similarities) if similarities else 0.0
    # Similarity of 0.5 or less counts as no match, 0.85 or more as a full match.
    relevance = max(0.0, min(1.0, (best - 0.5) / 0.35))
    coverage = min(len(cited_sources), 3) / 3

    if status == "FOUND":
        score = 50 + 35 * relevance + 15 * coverage
    else:
        score = 20 + 25 * relevance + 5 * coverage
    score = int(round(max(0.0, min(100.0, score))))
    label = "High" if score >= 75 else "Medium" if score >= 50 else "Low"
    return score, label


def assess_document(
    criteria: List[Dict[str, str]],
    top_k: int = 5,
    index_path: Optional[Path] = None,
    metadata_path: Optional[Path] = None,
    stores: Optional[List[Tuple[Path, Path]]] = None,
) -> Dict[str, Any]:
    """Assess a document against a list of criteria using the RAG pipeline.

    index_path / metadata_path choose which vector store to search (defaults to
    the shared vector_store/ files). stores, if given, is a list of
    (index_path, metadata_path) pairs searched together.
    """
    print("\n" + "=" * 90)
    print("DOCUMENT ASSESSMENT")
    print("=" * 90)

    try:
        _validate_criteria(criteria)
    except Exception as exc:
        print(f"[ERROR] Invalid criteria input: {exc}")
        raise

    if top_k <= 0:
        raise ValueError("top_k must be greater than 0.")

    assessment_results: List[Dict[str, Any]] = []
    found = 0
    partially_found = 0
    not_found = 0
    errors = 0

    total = len(criteria)

    def _assess_one(index: int, item: Dict[str, str]) -> Dict[str, Any]:
        criterion = str(item["criterion"]).strip()
        question = str(item["question"]).strip()

        result = {
            "criterion": criterion,
            "question": question,
            "answer": "",
            "status": "ERROR",
            "sources": [],
            "evidence": [],
            "error": None,
            "confidence": 0,
            "confidence_label": "Low",
        }

        print(f"\n[ASSESSMENT {index}/{total}] Criterion: {criterion}")
        print(f"[ASSESSMENT {index}/{total}] Question: {question}")

        try:
            print(f"[ASSESSMENT {index}/{total}] Calling run_rag_pipeline(...)")
            pipeline_result = run_rag_pipeline(
                question=question,
                top_k=top_k,
                index_path=index_path,
                metadata_path=metadata_path,
                stores=stores,
            )

            answer = pipeline_result.get("answer", "")
            sources = pipeline_result.get("sources", []) or []
            evidence = pipeline_result.get("retrieved_chunks", []) or []

            result["answer"] = answer
            result["sources"] = sources
            result["evidence"] = evidence
            result["status"] = _classify_answer(answer, evidence, sources)
            result["error"] = None
            result["confidence"], result["confidence_label"] = _confidence(
                result["status"], answer, sources, evidence
            )

            print(f"[ASSESSMENT {index}/{total}] Status: {result['status']}")
            print(f"[ASSESSMENT {index}/{total}] Evidence chunks: {len(evidence)}")
            print(f"[ASSESSMENT {index}/{total}] Sources: {len(sources)}")

        except Exception as exc:
            result["answer"] = ""
            result["status"] = "ERROR"
            result["sources"] = []
            result["evidence"] = []
            result["error"] = str(exc)

            print(f"[ERROR] Criterion '{criterion}' failed: {exc}")
            print(f"[ERROR] Continuing to next criterion...")

        return result

    workers = min(MAX_PARALLEL_CRITERIA, total)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        # map() returns results in the original criteria order.
        assessment_results = list(
            executor.map(_assess_one, range(1, total + 1), criteria)
        )

    for result in assessment_results:
        if result["status"] == "FOUND":
            found += 1
        elif result["status"] == "PARTIALLY_FOUND":
            partially_found += 1
        elif result["status"] == "NOT_FOUND":
            not_found += 1
        elif result["status"] == "ERROR":
            errors += 1

    final_result = {
        "total_criteria": len(criteria),
        "found": found,
        "partially_found": partially_found,
        "not_found": not_found,
        "errors": errors,
        "assessment_results": assessment_results,
    }

    print("\n" + "=" * 90)
    print("ASSESSMENT SUMMARY")
    print("=" * 90)
    print(f"Total criteria: {final_result['total_criteria']}")
    print(f"FOUND: {final_result['found']}")
    print(f"PARTIALLY_FOUND: {final_result['partially_found']}")
    print(f"NOT_FOUND: {final_result['not_found']}")
    print(f"ERRORS: {final_result['errors']}")
    print("=" * 90)

    return final_result


__all__ = ["assess_document"]
