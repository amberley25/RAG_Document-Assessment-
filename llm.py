import os
import time
from typing import Any, Dict, Iterator, List, Optional

from dotenv import load_dotenv
from google.genai import types

from embeddings import get_gemini_client


load_dotenv()

# Current model IDs change over time; keep this configurable via the environment
# while defaulting to a supported Gemini generation model for the active SDK.
DEFAULT_GENERATION_MODEL = os.getenv("GEMINI_GENERATION_MODEL", "gemini-3.6-flash")

# Application-level heuristic: FAISS L2 distance is a relative similarity score,
# not a probability. It is tuned for this document corpus and should remain
# configurable via the environment so we can adjust it without changing code.
# How much the model "thinks" before answering. Gemini 3.x Flash defaults to
# "medium", which made live answers take minutes. Grounded answers from a short
# context do not need deep reasoning, so default to "low". Set the env var to an
# empty string to fall back to the model's own default.
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low").strip()

RELEVANCE_THRESHOLD = float(os.getenv("RELEVANCE_THRESHOLD", "0.8"))
NO_ANSWER_RESPONSE = "I could not find the answer in the uploaded document."


def _resolve_relevance_threshold(relevance_threshold: Optional[float] = None) -> float:
    """Return the configured FAISS relevance threshold.

    This threshold is intentionally heuristic and corpus-specific: lower L2 distance
    means more similar, but the raw distance is not a probability. We therefore
    compare against a manually tuned cutoff rather than interpreting the value as a
    confidence score.
    """
    if relevance_threshold is not None:
        return float(relevance_threshold)

    env_value = os.getenv("RELEVANCE_THRESHOLD")
    if env_value is not None:
        return float(env_value)

    return RELEVANCE_THRESHOLD


def build_context_from_chunks(retrieval_results: List[Dict[str, Any]]) -> str:
    """Format retrieved chunks into a single grounded context block."""
    if not retrieval_results:
        return ""

    context_parts = []
    for index, result in enumerate(retrieval_results, start=1):
        context_parts.append(
            f"SOURCE {index}\n"
            f"Document: {result.get('document', 'unknown.pdf')}\n"
            f"Page: {result.get('page_number', 'unknown')}\n"
            f"Content:\n{result.get('text', '')}"
        )

    return "\n\n".join(context_parts)


def _extract_text_from_response(response: Any) -> str:
    """Normalize Gemini response content across SDK versions."""
    if response is None:
        return ""

    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        if content is None:
            continue

        parts = getattr(content, "parts", None) or []
        if not parts:
            continue

        combined_text = []
        for part in parts:
            part_text = getattr(part, "text", None)
            if part_text:
                combined_text.append(part_text)
        if combined_text:
            return "".join(combined_text).strip()

    return ""


def _select_relevant_results(
    retrieval_results: List[Dict[str, Any]],
    relevance_threshold: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Pick the chunks to send to Gemini: those within the relevance threshold,
    or the closest chunks when none are (see the fallback note below)."""
    threshold = _resolve_relevance_threshold(relevance_threshold)
    relevant_results = []
    seen_chunk_ids = set()

    for result in retrieval_results or []:
        chunk_id = result.get("chunk_id")
        if not chunk_id:
            continue

        distance = float(result.get("distance", float("inf")))
        if distance <= threshold and chunk_id not in seen_chunk_ids:
            relevant_results.append(result)
            seen_chunk_ids.add(chunk_id)

    if not relevant_results:
        # Broad questions ("What is this document about?") rarely land close to
        # any single chunk, so the distance cutoff rejected them all. Instead of
        # answering "not found" without asking the model, pass the closest chunks
        # anyway; the prompt still tells Gemini to say "not found" when they do
        # not contain the answer.
        for result in retrieval_results or []:
            chunk_id = result.get("chunk_id")
            if chunk_id and chunk_id not in seen_chunk_ids:
                relevant_results.append(result)
                seen_chunk_ids.add(chunk_id)
        if relevant_results:
            print(
                f"[INFO] No chunk within relevance threshold {threshold}; "
                f"sending the {len(relevant_results)} closest chunk(s) to Gemini."
            )

    return relevant_results


def _build_prompt(question: str, relevant_results: List[Dict[str, Any]]) -> str:
    context = build_context_from_chunks(relevant_results)
    return (
        "You are a document question-answering assistant.\n\n"
        "Answer the user's question using ONLY the provided document context.\n"
        "Do not use outside knowledge.\n"
        "Do not invent information.\n"
        "If the answer cannot be found in the provided context, clearly say:\n"
        "'I could not find the answer in the uploaded document.'\n"
        "Keep the answer concise and clear.\n"
        "After each sentence that uses the context, cite the SOURCE number(s) it came from "
        "in square brackets, for example [1] or [1][3]. Only cite SOURCE numbers listed below.\n\n"
        "DOCUMENT CONTEXT:\n"
        f"{context}\n\n"
        "QUESTION:\n"
        f"{question.strip()}"
    )


def _generation_config():
    if not GEMINI_THINKING_LEVEL:
        return None
    return types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_level=GEMINI_THINKING_LEVEL)
    )


def _answer_payload(
    answer: str,
    relevant_results: List[Dict[str, Any]],
    retrieval_results: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build the final {answer, sources, retrieval_results} dict.

    Sources are left out when the model said it could not find the answer.
    """
    if NO_ANSWER_RESPONSE.lower().rstrip(".") in answer.lower():
        return {
            "answer": answer,
            "sources": [],
            "retrieval_results": retrieval_results,
        }

    deduped_sources = []
    seen_sources = set()
    # "citation" is the SOURCE number the prompt gave this chunk, so the [n]
    # markers in the answer can be matched to the passage they cite.
    for citation, result in enumerate(relevant_results, start=1):
        source_key = (
            result.get("chunk_id"),
            result.get("document"),
            int(result.get("page_number", -1)),
            result.get("text", "")
        )
        if source_key in seen_sources:
            continue
        seen_sources.add(source_key)
        deduped_sources.append(
            {
                "citation": citation,
                "chunk_id": result.get("chunk_id"),
                "document": result.get("document"),
                "page_number": int(result.get("page_number")),
                "text": result.get("text", ""),
            }
        )

    return {
        "answer": answer,
        "sources": deduped_sources,
        "retrieval_results": retrieval_results,
    }


def generate_grounded_answer(
    question: str,
    retrieval_results: List[Dict[str, Any]],
    relevance_threshold: Optional[float] = None,
) -> Dict[str, Any]:
    """Generate a grounded answer using only the retrieved document context.

    Returns a dict with:
      - answer: grounded answer text or a no-answer response
      - sources: deduplicated metadata-only source list
      - retrieval_results: original retrieval results for debugging
    """
    if not question or not question.strip():
        raise ValueError("Question cannot be empty")

    relevant_results = _select_relevant_results(retrieval_results, relevance_threshold)
    if not relevant_results:
        return {
            "answer": NO_ANSWER_RESPONSE,
            "sources": [],
            "retrieval_results": retrieval_results,
        }

    prompt = _build_prompt(question, relevant_results)

    try:
        client = get_gemini_client()
        started = time.perf_counter()
        response = client.models.generate_content(
            model=DEFAULT_GENERATION_MODEL,
            contents=prompt,
            config=_generation_config(),
        )
        print(
            f"[TIMING] Gemini generation ({DEFAULT_GENERATION_MODEL}, thinking="
            f"{GEMINI_THINKING_LEVEL or 'model default'}) took {time.perf_counter() - started:.1f}s"
        )
        answer = _extract_text_from_response(response)
    except Exception as exc:
        raise ValueError(f"Gemini answer generation failed: {exc}") from exc

    if not answer:
        raise ValueError("Gemini returned an empty answer")

    return _answer_payload(answer, relevant_results, retrieval_results)


def stream_grounded_answer(
    question: str,
    retrieval_results: List[Dict[str, Any]],
    relevance_threshold: Optional[float] = None,
) -> Iterator[Dict[str, Any]]:
    """Same answer as generate_grounded_answer, but yielded piece by piece.

    Yields {"type": "token", "text": ...} for each piece of text Gemini sends,
    then one {"type": "done", "answer", "sources", "retrieval_results"} with the
    same fields generate_grounded_answer returns.
    """
    if not question or not question.strip():
        raise ValueError("Question cannot be empty")

    relevant_results = _select_relevant_results(retrieval_results, relevance_threshold)
    if not relevant_results:
        yield {"type": "token", "text": NO_ANSWER_RESPONSE}
        yield {"type": "done", "answer": NO_ANSWER_RESPONSE, "sources": [], "retrieval_results": retrieval_results}
        return

    prompt = _build_prompt(question, relevant_results)
    pieces: List[str] = []
    try:
        client = get_gemini_client()
        started = time.perf_counter()
        first_token_at = None
        for chunk in client.models.generate_content_stream(
            model=DEFAULT_GENERATION_MODEL,
            contents=prompt,
            config=_generation_config(),
        ):
            text = _extract_chunk_text(chunk)
            if not text:
                continue
            if first_token_at is None:
                first_token_at = time.perf_counter()
            pieces.append(text)
            yield {"type": "token", "text": text}
        print(
            f"[TIMING] Gemini streaming ({DEFAULT_GENERATION_MODEL}, thinking="
            f"{GEMINI_THINKING_LEVEL or 'model default'}): first text after "
            f"{(first_token_at or time.perf_counter()) - started:.1f}s, "
            f"done after {time.perf_counter() - started:.1f}s"
        )
    except Exception as exc:
        raise ValueError(f"Gemini answer generation failed: {exc}") from exc

    answer = "".join(pieces).strip()
    if not answer:
        raise ValueError("Gemini returned an empty answer")

    yield {"type": "done", **_answer_payload(answer, relevant_results, retrieval_results)}


def _extract_chunk_text(chunk: Any) -> str:
    """Text of one streamed chunk, without stripping (spaces between pieces matter)."""
    parts = []
    for candidate in getattr(chunk, "candidates", None) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", None) or []:
            # Skip the model's thinking, if it is ever included.
            if getattr(part, "thought", False):
                continue
            if getattr(part, "text", None):
                parts.append(part.text)
        if parts:
            return "".join(parts)
    return ""
