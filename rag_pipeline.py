import os
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from llm import generate_grounded_answer, stream_grounded_answer
from retriever import retrieve_relevant_chunks
from vector_store import load_vector_store


BASE_DIR = Path(__file__).resolve().parent
INDEX_PATH = BASE_DIR / "vector_store" / "index.faiss"
METADATA_PATH = BASE_DIR / "vector_store" / "metadata.pkl"


def _load_rag_store(
    index_path: Optional[Path] = None,
    metadata_path: Optional[Path] = None,
) -> tuple[Any, List[Dict[str, Any]]]:
    """Load the FAISS index and metadata for the document corpus.

    Defaults to the shared vector_store/ files; the API passes a user's own paths.
    """
    index_path = Path(index_path) if index_path else INDEX_PATH
    metadata_path = Path(metadata_path) if metadata_path else METADATA_PATH
    print("\n" + "=" * 70)
    print("LOADING RAG VECTOR STORE")
    print("=" * 70)
    try:
        index, metadata = load_vector_store(str(index_path), str(metadata_path))
        print(f"[OK] Loaded FAISS index from: {index_path}")
        print(f"[OK] Loaded metadata from: {metadata_path}")
        return index, metadata
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Vector store files were not found. Run the embedding/vector store build step first. "
            f"Expected index at {index_path} and metadata at {metadata_path}."
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"Failed to load the vector store: {exc}") from exc


def run_rag_pipeline(
    question: str,
    top_k: int = 5,
    index_path: Optional[Path] = None,
    metadata_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run the end-to-end retrieval and grounded generation workflow.

    Args:
        question (str): User question to answer from the document corpus.
        top_k (int): Number of relevant chunks to retrieve.
        index_path / metadata_path: Which vector store to search. Defaults to
            the shared vector_store/ files.

    Returns:
        Dict[str, Any]: Structured response containing the original question,
        grounded answer text, deduplicated source metadata, and retrieved chunks.
    """
    print("\n" + "=" * 70)
    print("STARTING RAG PIPELINE")
    print("=" * 70)

    if question is None or not str(question).strip():
        raise ValueError("Question cannot be empty.")

    normalized_question = str(question).strip()
    print(f"[INFO] Question: {normalized_question}")
    print(f"[INFO] Requested top_k: {top_k}")

    if top_k <= 0:
        raise ValueError("top_k must be greater than 0.")

    try:
        print("\n[STEP 1/4] Loading vector store...")
        index, metadata = _load_rag_store(index_path, metadata_path)

        print("\n[STEP 2/4] Performing semantic retrieval...")
        retrieval_results = retrieve_relevant_chunks(
            query=normalized_question,
            index=index,
            metadata=metadata,
            top_k=top_k,
        )

        print(f"[INFO] Retrieved {len(retrieval_results)} chunk(s).")

        print("\n[STEP 3/4] Generating grounded answer...")
        generation_result = generate_grounded_answer(
            question=normalized_question,
            retrieval_results=retrieval_results,
        )

        answer = generation_result.get("answer", "")
        sources = generation_result.get("sources", [])

        response = {
            "question": normalized_question,
            "answer": answer,
            "sources": sources,
            "retrieved_chunks": retrieval_results,
        }

        print("\n[STEP 4/4] Pipeline complete.")
        print(f"[OK] Final answer length: {len(answer)} characters")
        print(f"[OK] Sources returned: {len(sources)}")
        print(f"[OK] Retrieved chunks returned: {len(retrieval_results)}")
        print("=" * 70)

        return response

    except ValueError as exc:
        print(f"[ERROR] Validation error: {exc}")
        raise
    except FileNotFoundError as exc:
        print(f"[ERROR] Missing vector store: {exc}")
        raise
    except RuntimeError as exc:
        print(f"[ERROR] Runtime failure in RAG pipeline: {exc}")
        raise
    except Exception as exc:
        print(f"[ERROR] Unexpected pipeline failure: {exc}")
        raise RuntimeError(f"RAG pipeline failed: {exc}") from exc


def stream_rag_pipeline(
    question: str,
    top_k: int = 5,
    index_path: Optional[Path] = None,
    metadata_path: Optional[Path] = None,
) -> Iterator[Dict[str, Any]]:
    """Streaming version of run_rag_pipeline.

    Loads the store and retrieves chunks exactly like run_rag_pipeline, then
    yields {"type": "token", "text": ...} events as Gemini writes the answer,
    and finally one {"type": "done", ...} event whose other fields match the
    /ask response (question, answer, sources, retrieved_chunks).
    """
    if question is None or not str(question).strip():
        raise ValueError("Question cannot be empty.")
    if top_k <= 0:
        raise ValueError("top_k must be greater than 0.")

    normalized_question = str(question).strip()
    print(f"[INFO] Streaming question: {normalized_question} (top_k={top_k})")

    index, metadata = _load_rag_store(index_path, metadata_path)
    retrieval_results = retrieve_relevant_chunks(
        query=normalized_question,
        index=index,
        metadata=metadata,
        top_k=top_k,
    )
    print(f"[INFO] Retrieved {len(retrieval_results)} chunk(s); streaming answer...")

    for event in stream_grounded_answer(
        question=normalized_question,
        retrieval_results=retrieval_results,
    ):
        if event.get("type") == "done":
            yield {
                "type": "done",
                "question": normalized_question,
                "answer": event.get("answer", ""),
                "sources": event.get("sources", []),
                "retrieved_chunks": retrieval_results,
            }
        else:
            yield event


__all__ = ["run_rag_pipeline", "stream_rag_pipeline"]
