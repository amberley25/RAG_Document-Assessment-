"""
Evaluation: measure how well retrieval and answers work on a small test set.

A test case is a question with the page(s) that hold its answer and a few
keywords a correct answer must contain (use "a|b" for alternatives). A case
can also be marked "answerable": false, meaning the document does not answer
it and the right reply is "I could not find the answer...".

For every case we embed the question once, then:

  Retrieval (for each mode: semantic, keyword, hybrid), answerable cases only
    hit_rate  share of questions with at least one right page in the top k
    mrr       mean reciprocal rank of the first chunk from a right page
    recall    share of the expected pages that appear in the top k

  Answers (optional, one Gemini call per case, using hybrid retrieval as the
  live app does)
    accuracy             share of all cases answered correctly
    answerable_accuracy  answer contains enough of the expected keywords
    refusal_accuracy     unanswerable questions answered "not found"
    citation_accuracy    answer cites at least one passage from a right page
    avg_seconds          average time to write an answer

The built-in benchmark is the sample networking lab PDF: its index ships in
eval/benchmark/ (already embedded), so only question embeddings and answers
cost Gemini calls. Results are saved next to the user's library so the
dashboard can show the last run and a short history.
"""

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from hybrid_search import MODES, embed_query, search
from llm import NO_ANSWER_RESPONSE, generate_grounded_answer
from vector_store import load_vector_store

BASE_DIR = Path(__file__).resolve().parent
BENCHMARK_DIR = BASE_DIR / "eval" / "benchmark"
BENCHMARK_CASES_PATH = BASE_DIR / "eval" / "benchmark_cases.json"

EVAL_MAX_WORKERS = max(1, int(os.getenv("EVAL_MAX_WORKERS", "3")))
# Share of answer keywords that must appear for an answer to count as correct.
KEYWORD_PASS_SHARE = 0.66
HISTORY_LIMIT = 20
RESULTS_FILENAME = "eval_runs.json"

_NO_ANSWER_MARKERS = (
    NO_ANSWER_RESPONSE.lower().rstrip("."),
    "could not find the answer",
    "not found in the document",
    "not enough information",
    "does not mention",
    "does not contain",
)
_FILE_LOCK = threading.Lock()


def load_benchmark() -> Dict[str, Any]:
    with open(BENCHMARK_CASES_PATH, "r", encoding="utf-8") as handle:
        return json.load(handle)


def load_benchmark_store():
    return load_vector_store(str(BENCHMARK_DIR / "index.faiss"), str(BENCHMARK_DIR / "metadata.pkl"))


def normalize_cases(cases: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Validate and fill defaults. Raises ValueError with a readable message."""
    if not cases:
        raise ValueError("The test set has no questions.")
    normalized = []
    for number, case in enumerate(cases, start=1):
        question = str(case.get("question") or "").strip()
        if not question:
            raise ValueError(f"Test case {number} has no question.")
        pages = sorted({int(p) for p in case.get("expected_pages") or []})
        keywords = [str(k).strip() for k in case.get("answer_keywords") or [] if str(k).strip()]
        answerable = bool(case.get("answerable", True))
        if answerable and not pages and not keywords:
            raise ValueError(
                f"Test case {number} needs expected pages or answer keywords (or answerable: false)."
            )
        normalized.append(
            {
                "id": str(case.get("id") or f"q{number:02d}"),
                "question": question,
                "expected_pages": pages if answerable else [],
                "expected_document": (str(case.get("expected_document")).strip() or None)
                if case.get("expected_document")
                else None,
                "answer_keywords": keywords if answerable else [],
                "answerable": answerable,
            }
        )
    return normalized


def _is_relevant(chunk: Dict[str, Any], case: Dict[str, Any]) -> bool:
    if case["expected_document"] and chunk.get("document") != case["expected_document"]:
        return False
    try:
        return int(chunk.get("page_number")) in case["expected_pages"]
    except (TypeError, ValueError):
        return False


def _retrieval_scores(results: List[Dict[str, Any]], case: Dict[str, Any]) -> Dict[str, Any]:
    first_rank = next((i for i, chunk in enumerate(results, start=1) if _is_relevant(chunk, case)), None)
    found_pages = {int(c["page_number"]) for c in results if _is_relevant(c, case)}
    return {
        "hit": first_rank is not None,
        "reciprocal_rank": 1.0 / first_rank if first_rank else 0.0,
        "recall": len(found_pages) / len(case["expected_pages"]) if case["expected_pages"] else 0.0,
        "pages": [int(c["page_number"]) for c in results],
    }


def keyword_match(answer: str, keywords: List[str]) -> Dict[str, Any]:
    text = (answer or "").lower()
    matched, missing = [], []
    for keyword in keywords:
        options = [o.strip().lower() for o in keyword.split("|") if o.strip()]
        (matched if any(o in text for o in options) else missing).append(keyword)
    share = len(matched) / len(keywords) if keywords else 1.0
    return {"matched": matched, "missing": missing, "share": share}


def said_not_found(answer: str) -> bool:
    text = (answer or "").lower()
    return any(marker in text for marker in _NO_ANSWER_MARKERS)


def _cited_sources(answer: str, sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    numbers = {
        int(n) for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer or "") for n in group.split(",")
    }
    return [s for s in sources or [] if s.get("citation") in numbers]


def _evaluate_case(case, index, metadata, top_k: int, include_answers: bool) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "id": case["id"],
        "question": case["question"],
        "expected_pages": case["expected_pages"],
        "answerable": case["answerable"],
        "retrieval": {},
    }
    try:
        started = time.perf_counter()
        query_vector = embed_query(case["question"])
        row["embed_ms"] = round((time.perf_counter() - started) * 1000)

        hybrid_results = None
        for mode in MODES:
            started = time.perf_counter()
            results = search(case["question"], index, metadata, top_k=top_k, mode=mode, query_vector=query_vector)
            scores = _retrieval_scores(results, case)
            scores["ms"] = round((time.perf_counter() - started) * 1000, 1)
            row["retrieval"][mode] = scores
            if mode == "hybrid":
                hybrid_results = results

        if include_answers:
            started = time.perf_counter()
            generated = generate_grounded_answer(question=case["question"], retrieval_results=hybrid_results)
            seconds = time.perf_counter() - started
            answer = generated.get("answer", "")
            not_found = said_not_found(answer)
            keywords = keyword_match(answer, case["answer_keywords"])
            cited = _cited_sources(answer, generated.get("sources", []))
            if case["answerable"]:
                correct = not not_found and keywords["share"] >= KEYWORD_PASS_SHARE
                citation_ok = bool(cited) and any(_is_relevant(s, case) for s in cited) if case["expected_pages"] else None
            else:
                correct = not_found
                citation_ok = None
            row["answer"] = {
                "text": answer,
                "correct": correct,
                "said_not_found": not_found,
                "keywords_matched": keywords["matched"],
                "keywords_missing": keywords["missing"],
                "cited_pages": sorted({int(s["page_number"]) for s in cited}),
                "citation_correct": citation_ok,
                "seconds": round(seconds, 2),
            }
    except Exception as exc:  # one failing case should not sink the run
        row["error"] = str(exc)
    return row


def _mean(values: List[float]) -> Optional[float]:
    return round(sum(values) / len(values), 4) if values else None


def summarize(rows: List[Dict[str, Any]], include_answers: bool) -> Dict[str, Any]:
    ok_rows = [r for r in rows if "error" not in r]
    answerable = [r for r in ok_rows if r["answerable"] and r["expected_pages"]]
    retrieval = {}
    for mode in MODES:
        scored = [r["retrieval"][mode] for r in answerable if mode in r["retrieval"]]
        retrieval[mode] = {
            "hit_rate": _mean([1.0 if s["hit"] else 0.0 for s in scored]),
            "mrr": _mean([s["reciprocal_rank"] for s in scored]),
            "recall": _mean([s["recall"] for s in scored]),
            "avg_ms": _mean([s["ms"] for s in scored]),
            "cases": len(scored),
        }

    answers = None
    if include_answers:
        answered = [r for r in ok_rows if "answer" in r]
        pos = [r for r in answered if r["answerable"]]
        neg = [r for r in answered if not r["answerable"]]
        cite = [r for r in pos if r["answer"]["citation_correct"] is not None]
        answers = {
            "accuracy": _mean([1.0 if r["answer"]["correct"] else 0.0 for r in answered]),
            "answerable_accuracy": _mean([1.0 if r["answer"]["correct"] else 0.0 for r in pos]),
            "refusal_accuracy": _mean([1.0 if r["answer"]["correct"] else 0.0 for r in neg]),
            "citation_accuracy": _mean([1.0 if r["answer"]["citation_correct"] else 0.0 for r in cite]),
            "avg_seconds": _mean([r["answer"]["seconds"] for r in answered]),
            "cases": len(answered),
        }

    return {
        "cases": len(rows),
        "errors": len(rows) - len(ok_rows),
        "retrieval": retrieval,
        "answers": answers,
    }


def run_evaluation(
    cases: List[Dict[str, Any]],
    index: Any,
    metadata: List[Dict[str, Any]],
    top_k: int = 5,
    include_answers: bool = True,
    name: str = "Custom test set",
) -> Dict[str, Any]:
    cases = normalize_cases(cases)
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=EVAL_MAX_WORKERS) as pool:
        rows = list(pool.map(lambda c: _evaluate_case(c, index, metadata, top_k, include_answers), cases))
    return {
        "name": name,
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "top_k": top_k,
        "include_answers": include_answers,
        "duration_seconds": round(time.perf_counter() - started, 1),
        "summary": summarize(rows, include_answers),
        "results": rows,
    }


# ---------------------------------------------------------------- saved runs
def _results_path(folder: Path) -> Path:
    return Path(folder) / RESULTS_FILENAME


def load_runs(folder: Path) -> Dict[str, Any]:
    path = _results_path(folder)
    if not path.exists():
        return {"latest": None, "history": []}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return {"latest": data.get("latest"), "history": data.get("history", [])}
    except (OSError, ValueError):
        return {"latest": None, "history": []}


def save_run(folder: Path, report: Dict[str, Any]) -> Dict[str, Any]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with _FILE_LOCK:
        data = load_runs(folder)
        entry = {k: report[k] for k in ("name", "run_at", "top_k", "include_answers", "duration_seconds", "summary")}
        history = [entry] + list(data["history"])
        data = {"latest": report, "history": history[:HISTORY_LIMIT]}
        temp = _results_path(folder).with_suffix(".tmp")
        temp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(temp, _results_path(folder))
    return data


__all__ = [
    "keyword_match",
    "load_benchmark",
    "load_benchmark_store",
    "load_runs",
    "normalize_cases",
    "run_evaluation",
    "said_not_found",
    "save_run",
    "summarize",
]
