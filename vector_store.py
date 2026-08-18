"""
FAISS Vector Store module for storing and managing embeddings.

This module handles:
1. Creating a FAISS index from embedded chunks
2. Preserving metadata for each vector
3. Saving and loading the index and metadata
4. Verifying index consistency

The FAISS index maintains a 1-to-1 mapping with metadata:
  - FAISS vector at position i
  - Metadata at metadata[i]
  - Maps to original chunk with chunk_id, page_number, text, etc.
"""

import faiss
import numpy as np
import pickle
import os
from typing import List, Dict, Any, Tuple
from pathlib import Path


def create_faiss_index(embedded_chunks: List[Dict[str, Any]]) -> Tuple[faiss.IndexFlatL2, List[Dict[str, Any]]]:
    """
    Create a FAISS index from embedded chunks.

    Args:
        embedded_chunks (List[Dict]): Output from generate_embeddings_for_chunks().
            Each dict contains:
            - 'chunk_id' (str): Unique chunk identifier
            - 'document' (str): Document name
            - 'page_number' (int): Page number
            - 'chunk_index' (int): Chunk position within page
            - 'text' (str): Chunk text
            - 'embedding' (List[float]): Embedding vector from Gemini

    Returns:
        Tuple[faiss.IndexFlatL2, List[Dict]]: 
            - FAISS index with all vectors
            - List of metadata dicts (ordered to match FAISS vectors)

    Raises:
        ValueError: If embedded_chunks is empty or vectors have inconsistent dimensions
        TypeError: If embeddings are missing or malformed
    """
    print("\n" + "=" * 70)
    print("CREATING FAISS INDEX")
    print("=" * 70)

    # Validate input
    if not embedded_chunks:
        raise ValueError("embedded_chunks cannot be empty")

    print(f"\n1. Validating {len(embedded_chunks)} embedded chunks...")

    # Extract embeddings and verify structure
    embeddings_list = []
    metadata_list = []

    for i, chunk in enumerate(embedded_chunks):
        # Verify required fields
        required_fields = {'chunk_id', 'document', 'page_number', 'chunk_index', 'text', 'embedding'}
        missing_fields = required_fields - set(chunk.keys())
        if missing_fields:
            raise TypeError(f"Chunk {i} missing fields: {missing_fields}")

        # Extract embedding and convert to float32 numpy array
        embedding = np.array(chunk['embedding'], dtype=np.float32)
        embeddings_list.append(embedding)

        # Store metadata (excluding the embedding itself)
        metadata = {
            'chunk_id': chunk['chunk_id'],
            'document': chunk['document'],
            'page_number': chunk['page_number'],
            'chunk_index': chunk['chunk_index'],
            'text': chunk['text']
        }
        metadata_list.append(metadata)

    print(f"   [OK] Validated {len(embeddings_list)} chunks")

    # Verify all embeddings have the same dimension
    dimensions = [len(emb) for emb in embeddings_list]
    if len(set(dimensions)) > 1:
        raise ValueError(f"Inconsistent embedding dimensions: {set(dimensions)}")

    embedding_dim = dimensions[0]
    print(f"   [OK] Embedding dimension: {embedding_dim}")

    # Convert to numpy matrix (float32 for FAISS compatibility)
    vectors_matrix = np.vstack(embeddings_list)
    print(f"   [OK] Vectors matrix shape: {vectors_matrix.shape}")

    # Create FAISS index
    print(f"\n2. Creating FAISS IndexFlatL2...")
    index = faiss.IndexFlatL2(embedding_dim)
    print(f"   [OK] Index created with dimension: {embedding_dim}")

    # Add vectors to index
    print(f"\n3. Adding {len(embeddings_list)} vectors to index...")
    index.add(vectors_matrix)
    print(f"   [OK] Vectors added")
    print(f"   [OK] Total vectors in index: {index.ntotal}")

    # Verify
    if index.ntotal != len(metadata_list):
        raise ValueError(
            f"Vector count mismatch: FAISS has {index.ntotal} vectors, "
            f"but metadata has {len(metadata_list)} entries"
        )

    print(f"\n4. Verification complete!")
    print(f"   [OK] Index vectors: {index.ntotal}")
    print(f"   [OK] Metadata count: {len(metadata_list)}")

    return index, metadata_list


def save_vector_store(
    index: faiss.IndexFlatL2,
    metadata: List[Dict[str, Any]],
    index_path: str = "vector_store/index.faiss",
    metadata_path: str = "vector_store/metadata.pkl"
) -> None:
    """
    Save FAISS index and metadata to disk.

    Args:
        index (faiss.IndexFlatL2): FAISS index to save
        metadata (List[Dict]): Metadata list to save
        index_path (str): Path to save FAISS index file
        metadata_path (str): Path to save metadata pickle file
    """
    print("\n" + "=" * 70)
    print("SAVING VECTOR STORE")
    print("=" * 70)

    # Create directory if it doesn't exist
    index_dir = os.path.dirname(index_path)
    if index_dir and not os.path.exists(index_dir):
        os.makedirs(index_dir, exist_ok=True)
        print(f"\n1. Created directory: {index_dir}")

    # Save FAISS index
    print(f"\n2. Saving FAISS index to {index_path}...")
    try:
        faiss.write_index(index, index_path)
        print(f"   [OK] Index saved")
    except Exception as e:
        raise Exception(f"Failed to save FAISS index: {e}")

    # Save metadata
    print(f"\n3. Saving metadata to {metadata_path}...")
    try:
        with open(metadata_path, 'wb') as f:
            pickle.dump(metadata, f)
        print(f"   [OK] Metadata saved ({len(metadata)} entries)")
    except Exception as e:
        raise Exception(f"Failed to save metadata: {e}")

    print(f"\n4. Save complete!")
    print(f"   [OK] FAISS index: {index_path}")
    print(f"   [OK] Metadata: {metadata_path}")


def load_vector_store(
    index_path: str = "vector_store/index.faiss",
    metadata_path: str = "vector_store/metadata.pkl"
) -> Tuple[faiss.IndexFlatL2, List[Dict[str, Any]]]:
    """
    Load FAISS index and metadata from disk.

    Args:
        index_path (str): Path to FAISS index file
        metadata_path (str): Path to metadata pickle file

    Returns:
        Tuple[faiss.IndexFlatL2, List[Dict]]:
            - Loaded FAISS index
            - Loaded metadata list

    Raises:
        FileNotFoundError: If either file does not exist
        Exception: If loading fails
    """
    print("\n" + "=" * 70)
    print("LOADING VECTOR STORE")
    print("=" * 70)

    # Check if files exist
    if not os.path.exists(index_path):
        raise FileNotFoundError(f"FAISS index file not found: {index_path}")
    if not os.path.exists(metadata_path):
        raise FileNotFoundError(f"Metadata file not found: {metadata_path}")

    # Load FAISS index
    print(f"\n1. Loading FAISS index from {index_path}...")
    try:
        index = faiss.read_index(index_path)
        print(f"   [OK] Index loaded")
        print(f"   [OK] Total vectors: {index.ntotal}")
    except Exception as e:
        raise Exception(f"Failed to load FAISS index: {e}")

    # Load metadata
    print(f"\n2. Loading metadata from {metadata_path}...")
    try:
        with open(metadata_path, 'rb') as f:
            metadata = pickle.load(f)
        print(f"   [OK] Metadata loaded ({len(metadata)} entries)")
    except Exception as e:
        raise Exception(f"Failed to load metadata: {e}")

    # Verify consistency
    print(f"\n3. Verifying consistency...")
    if index.ntotal != len(metadata):
        raise ValueError(
            f"Consistency check failed: FAISS has {index.ntotal} vectors, "
            f"but metadata has {len(metadata)} entries"
        )
    print(f"   [OK] Vector count matches metadata count: {index.ntotal}")

    return index, metadata


def get_index_statistics(index: faiss.IndexFlatL2, metadata: List[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Get statistics about a FAISS index.

    Args:
        index (faiss.IndexFlatL2): FAISS index
        metadata (List[Dict], optional): Metadata for additional stats

    Returns:
        Dict: Statistics including:
            - total_vectors: Number of vectors in index
            - dimension: Vector dimension
            - index_type: Type of index (e.g., "IndexFlatL2")
            - unique_documents: Number of unique documents (if metadata provided)
            - unique_pages: Number of unique pages (if metadata provided)
    """
    stats = {
        'total_vectors': index.ntotal,
        'dimension': index.d,
        'index_type': type(index).__name__
    }

    if metadata:
        if index.ntotal != len(metadata):
            raise ValueError("Index and metadata count mismatch")

        unique_docs = set(m['document'] for m in metadata)
        unique_pages = set(m['page_number'] for m in metadata)

        stats['unique_documents'] = len(unique_docs)
        stats['unique_pages'] = len(unique_pages)
        stats['documents'] = list(unique_docs)

    return stats


def print_index_summary(index: faiss.IndexFlatL2, metadata: List[Dict[str, Any]] = None) -> None:
    """
    Print a summary of index statistics.

    Args:
        index (faiss.IndexFlatL2): FAISS index
        metadata (List[Dict], optional): Metadata for additional stats
    """
    stats = get_index_statistics(index, metadata)

    print("\n" + "=" * 70)
    print("FAISS INDEX SUMMARY")
    print("=" * 70)
    print(f"\nTotal vectors: {stats['total_vectors']}")
    print(f"Vector dimension: {stats['dimension']}")
    print(f"Index type: {stats['index_type']}")

    if metadata:
        print(f"Unique documents: {stats['unique_documents']}")
        print(f"Unique pages: {stats['unique_pages']}")
        print(f"Documents: {', '.join(stats['documents'])}")
