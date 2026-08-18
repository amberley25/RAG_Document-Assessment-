"""
Semantic Retrieval module for retrieving relevant document chunks from FAISS.

This module accepts natural-language queries, generates embeddings,
searches the FAISS vector store, and returns the most relevant chunks
with their original metadata and source information.

Retrieval Pipeline:
  Query (natural language)
      ↓
  Gemini embedding
      ↓
  Query vector (float32)
      ↓
  FAISS similarity search
      ↓
  Top-k matches (indices + L2 distances)
      ↓
  Metadata lookup
      ↓
  Relevant chunks with source info
"""

import numpy as np
import faiss
from typing import List, Dict, Any
from embeddings import get_gemini_client


def retrieve_relevant_chunks(
    query: str,
    index: faiss.IndexFlatL2,
    metadata: List[Dict[str, Any]],
    top_k: int = 5
) -> List[Dict[str, Any]]:
    """
    Retrieve the most relevant document chunks for a query using FAISS semantic search.

    Args:
        query (str): Natural-language question or search term.
        index (faiss.IndexFlatL2): FAISS index containing embedded chunks.
        metadata (List[Dict]): Metadata list (1-to-1 mapping with FAISS vectors).
            Each dict contains: chunk_id, document, page_number, chunk_index, text
        top_k (int): Number of top results to return (default: 5).
            If index has fewer vectors than top_k, returns available vectors.

    Returns:
        List[Dict]: List of retrieved chunks, sorted by relevance (lowest L2 distance first).
            Each dict contains:
            - 'chunk_id' (str): Unique chunk identifier
            - 'document' (str): Source document name
            - 'page_number' (int): Page in source document
            - 'chunk_index' (int): Position within page
            - 'text' (str): Original chunk text
            - 'distance' (float): L2 distance from query (lower = more similar)

    Raises:
        ValueError: If query is empty, dimension mismatch, or search fails
        TypeError: If index or metadata is malformed
    """
    print("\n" + "=" * 70)
    print("SEMANTIC RETRIEVAL")
    print("=" * 70)

    # Validate inputs
    if not query or not query.strip():
        raise ValueError("Query cannot be empty")

    if not index or index.ntotal == 0:
        raise ValueError("FAISS index is empty")

    if not metadata:
        raise ValueError("Metadata list is empty")

    if index.ntotal != len(metadata):
        raise ValueError(
            f"Index-metadata mismatch: {index.ntotal} vectors but {len(metadata)} metadata entries"
        )

    print(f"\nQuery: \"{query}\"")
    print(f"Searching {index.ntotal} vectors (dimension: {index.d})...")

    # Step 1: Generate embedding for the query
    print(f"\n1. Generating query embedding...")
    try:
        client = get_gemini_client()
        result = client.models.embed_content(
            model="gemini-embedding-001",
            contents=query
        )
        query_embedding = np.array(result.embeddings[0].values, dtype=np.float32)
        print(f"   [OK] Query embedding generated")
        print(f"   [OK] Embedding dimension: {len(query_embedding)}")
    except Exception as e:
        raise ValueError(f"Failed to generate query embedding: {e}")

    # Step 2: Validate query embedding dimension
    print(f"\n2. Validating embedding dimension...")
    if len(query_embedding) != index.d:
        raise ValueError(
            f"Dimension mismatch: query embedding is {len(query_embedding)}D "
            f"but FAISS index is {index.d}D"
        )
    print(f"   [OK] Dimension matches FAISS index: {index.d}")

    # Step 3: Reshape query vector for FAISS
    # FAISS expects a 2D array (num_queries, dimension)
    query_vector = query_embedding.reshape(1, -1)

    # Step 4: Perform FAISS search
    print(f"\n3. Searching FAISS index...")
    actual_k = min(top_k, index.ntotal)
    try:
        distances, indices = index.search(query_vector, actual_k)
        print(f"   [OK] Search completed")
        print(f"   [OK] Retrieved {len(indices[0])} results (requested top-{top_k})")
    except Exception as e:
        raise ValueError(f"FAISS search failed: {e}")

    # Step 5: Map results to metadata
    print(f"\n4. Mapping results to metadata...")
    results = []

    for rank, (distance, vector_idx) in enumerate(zip(distances[0], indices[0])):
        # Validate index
        if vector_idx < 0 or vector_idx >= len(metadata):
            print(f"   ⚠ Warning: Invalid vector index {vector_idx}, skipping")
            continue

        # Get metadata for this vector
        chunk_metadata = metadata[vector_idx]

        # Verify required fields
        required_fields = {'chunk_id', 'document', 'page_number', 'chunk_index', 'text'}
        missing_fields = required_fields - set(chunk_metadata.keys())
        if missing_fields:
            print(f"   ⚠ Warning: Vector {vector_idx} missing fields {missing_fields}, skipping")
            continue

        # Build result
        result_dict = {
            'rank': rank + 1,
            'chunk_id': chunk_metadata['chunk_id'],
            'document': chunk_metadata['document'],
            'page_number': chunk_metadata['page_number'],
            'chunk_index': chunk_metadata['chunk_index'],
            'text': chunk_metadata['text'],
            'distance': float(distance)  # L2 distance (lower = more similar)
        }
        results.append(result_dict)

    print(f"   [OK] Mapped {len(results)} results to metadata")

    return results


def print_retrieval_results(
    query: str,
    results: List[Dict[str, Any]],
    show_full_text: bool = True
) -> None:
    """
    Print retrieval results in a formatted table.

    Args:
        query (str): The original query
        results (List[Dict]): Results from retrieve_relevant_chunks()
        show_full_text (bool): If True, show full chunk text; if False, show preview
    """
    print("\n" + "=" * 70)
    print(f"QUERY: {query}")
    print("=" * 70)

    if not results:
        print("\nNo results found.")
        return

    for result in results:
        print(f"\nResult {result['rank']}")
        print(f"  Chunk ID: {result['chunk_id']}")
        print(f"  Document: {result['document']}")
        print(f"  Page: {result['page_number']}")
        print(f"  Distance: {result['distance']:.4f}")
        print(f"  Text:")

        text = result['text']
        # Handle encoding with error replacement for special characters
        if show_full_text:
            # Print full text with indentation
            for line in text.split('\n'):
                # Replace problematic characters
                safe_line = line.encode('ascii', errors='replace').decode('ascii')
                print(f"    {safe_line}")
        else:
            # Print preview (first 200 characters)
            preview = text[:200] + ("..." if len(text) > 200 else "")
            safe_preview = preview.encode('ascii', errors='replace').decode('ascii')
            print(f"    {safe_preview}")

    print("\n" + "=" * 70)


def get_retrieval_statistics(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Get statistics about retrieval results.

    Args:
        results (List[Dict]): Results from retrieve_relevant_chunks()

    Returns:
        Dict: Statistics including:
            - num_results: Number of results returned
            - min_distance: Smallest L2 distance (most similar)
            - max_distance: Largest L2 distance
            - avg_distance: Average L2 distance
            - unique_pages: Number of unique pages in results
            - unique_documents: Number of unique documents in results
    """
    if not results:
        return {
            'num_results': 0,
            'min_distance': None,
            'max_distance': None,
            'avg_distance': None,
            'unique_pages': 0,
            'unique_documents': 0
        }

    distances = [r['distance'] for r in results]
    pages = set(r['page_number'] for r in results)
    docs = set(r['document'] for r in results)

    return {
        'num_results': len(results),
        'min_distance': min(distances),
        'max_distance': max(distances),
        'avg_distance': sum(distances) / len(distances),
        'unique_pages': len(pages),
        'unique_documents': len(docs)
    }
