import os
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
