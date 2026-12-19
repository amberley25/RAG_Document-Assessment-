"""
Embeddings module for generating vector embeddings from text chunks.

This module converts text chunks into numerical embeddings using Google Gemini's
embedding API. Embeddings enable semantic similarity search in the FAISS
vector database for RAG retrieval.

Critical: This module preserves all chunk metadata through the embedding process.
"""

from typing import List, Dict, Any, Optional
from google import genai
import os
import json
from dotenv import load_dotenv


# Load environment variables from .env
load_dotenv()


def get_gemini_client() -> genai.Client:
    """
    Initialize and return Google Gemini client.

    Args:
        None (uses GEMINI_API_KEY from environment)

    Returns:
        genai.Client: Google GenAI client

    Raises:
        ValueError: If GEMINI_API_KEY is not found in environment
    """
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY not found.\n"
            "Please set GEMINI_API_KEY in your .env file:\n"
            "  GEMINI_API_KEY=your-google-api-key-here\n"
            "Get your key from: https://ai.google.dev/api/keys"
        )

    # Initialize Google Gemini client
    client = genai.Client(api_key=api_key)
    return client


def generate_embeddings_for_chunks(
    chunks_data: List[Dict[str, Any]],
    batch_size: int = 100
) -> List[Dict[str, Any]]:
    """
    Generate embeddings for all chunks using Google Gemini while preserving metadata.

    Args:
        chunks_data (List[Dict]): Output from chunk_extracted_pages().
            Each dict contains: chunk_id, document, page_number, chunk_index, text
        
        batch_size (int): Number of chunks to embed per API call (default: 100).

    Returns:
        List[Dict]: Each chunk dict now includes:
            - All original metadata (chunk_id, document, page_number, chunk_index, text)
            - 'embedding' (List[float]): The embedding vector from Gemini

    Example:
        >>> chunks = chunk_extracted_pages(pages, 'sample.pdf')
        >>> embedded_chunks = generate_embeddings_for_chunks(chunks)
        >>> for chunk in embedded_chunks:
        ...     print(f"Chunk {chunk['chunk_id']} embedding dims: {len(chunk['embedding'])}")
    """

    print("\n" + "=" * 70)
    print("GENERATING EMBEDDINGS WITH GOOGLE GEMINI")
    print("=" * 70)

    # Initialize Gemini client
    print(f"\n1. Initializing Google Gemini client...")
    try:
        client = get_gemini_client()
        print("   ✓ Client initialized")
    except ValueError as e:
        print(f"   ✗ Error: {e}")
        raise

    # Process chunks in batches
    print(f"\n2. Preparing {len(chunks_data)} chunks for embedding...")
    print(f"   ✓ Total characters to embed: {sum(len(c['text']) for c in chunks_data)}")

    embedded_chunks = []
    embedding_dim = None

    # Process in batches for efficiency
    for batch_start in range(0, len(chunks_data), batch_size):
        batch_end = min(batch_start + batch_size, len(chunks_data))
        batch_chunks = chunks_data[batch_start:batch_end]

        print(f"\n3. Processing batch {batch_start // batch_size + 1} ({batch_start}-{batch_end})...")

        try:
            # Embed the whole batch in one API call (batchEmbedContents) instead
            # of one call per chunk, which made uploads slow. The response holds
            # one embedding per input text, in the same order.
            batch_result = client.models.embed_content(
                model="gemini-embedding-001",
                contents=[chunk['text'] for chunk in batch_chunks]
            )
            batch_vectors = [item.values for item in (batch_result.embeddings or [])]
            if len(batch_vectors) != len(batch_chunks):
                raise ValueError(
                    f"Batch embedding returned {len(batch_vectors)} vectors "
                    f"for {len(batch_chunks)} chunks"
                )

            for chunk, embedding_vector in zip(batch_chunks, batch_vectors):
                # Detect embedding dimension from first result
                if embedding_dim is None:
                    embedding_dim = len(embedding_vector)
                    print(f"   ✓ Detected embedding dimension: {embedding_dim}")

                # Create chunk with embedding
                chunk_with_embedding = chunk.copy()
                chunk_with_embedding['embedding'] = embedding_vector
                embedded_chunks.append(chunk_with_embedding)

            print(f"   ✓ Embedded {len(batch_chunks)} chunks (total: {len(embedded_chunks)})")

        except Exception as e:
            print(f"   ✗ Error embedding batch: {e}")
            raise

    print(f"\n4. Embedding complete!")
    print(f"   ✓ Total embedded chunks: {len(embedded_chunks)}")
    print(f"   ✓ Embedding dimension: {embedding_dim}")

    return embedded_chunks


def save_embeddings_to_json(
    embedded_chunks: List[Dict[str, Any]],
    output_path: str = "embeddings_cache.json"
) -> None:
    """
    Save embedded chunks to JSON file for debugging/backup.

    Args:
        embedded_chunks: Output from generate_embeddings_for_chunks()
        output_path (str): Path to save JSON file
    """
    print(f"\n5. Saving embeddings to {output_path}...")

    try:
        with open(output_path, 'w') as f:
            json.dump(embedded_chunks, f, indent=2)
        print(f"   ✓ Saved {len(embedded_chunks)} embedded chunks")
    except Exception as e:
        print(f"   ✗ Error saving embeddings: {e}")
        raise


def print_embedding_summary(embedded_chunks: List[Dict[str, Any]]) -> None:
    """
    Print summary of embeddings for debugging.

    Args:
        embedded_chunks: Output from generate_embeddings_for_chunks()
    """
    print("\n" + "=" * 70)
    print("EMBEDDING SUMMARY")
    print("=" * 70)

    if not embedded_chunks:
        print("No embedded chunks to summarize.")
        return

    # Statistics
    total_chunks = len(embedded_chunks)
    embedding_dim = len(embedded_chunks[0]['embedding'])

    print(f"\nTotal embedded chunks: {total_chunks}")
    print(f"Embedding dimension: {embedding_dim}")

    # Sample embeddings
    print(f"\nSample embeddings (first 3 chunks):\n")

    for chunk in embedded_chunks[:3]:
        emb = chunk['embedding']
        print(f"  Chunk ID: {chunk['chunk_id']}")
        print(f"  Page: {chunk['page_number']}")
        print(f"  Text preview: {chunk['text'][:60]}...")
        print(f"  Embedding (first 5 dimensions): {emb[:5]}")
        print(f"  Embedding magnitude: {sum(x**2 for x in emb)**0.5:.4f}")
        print()

    # Metadata check
    print("=" * 70)
    print("METADATA CHECK")
    print("=" * 70 + "\n")

    required_fields = {'chunk_id', 'document', 'page_number', 'chunk_index', 'text', 'embedding'}
    all_valid = True

    for i, chunk in enumerate(embedded_chunks):
        missing_fields = required_fields - set(chunk.keys())
        if missing_fields:
            print(f"✗ Chunk {i} missing fields: {missing_fields}")
            all_valid = False

    if all_valid:
        print(f"✓ All {len(embedded_chunks)} chunks have required metadata + embeddings")
        print(f"  Fields: {', '.join(sorted(required_fields))}\n")


def compute_embedding_statistics(embedded_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Compute statistics about embeddings.

    Args:
        embedded_chunks: Output from generate_embeddings_for_chunks()

    Returns:
        Dict with statistics
    """
    if not embedded_chunks:
        return {}

    embeddings = [c['embedding'] for c in embedded_chunks]
    dim = len(embeddings[0])

    # Compute mean and std for each dimension
    import statistics

    stats = {
        'total_chunks': len(embeddings),
        'embedding_dimension': dim,
        'mean_magnitude': statistics.mean([sum(e**2 for e in emb)**0.5 for emb in embeddings]),
        'documents': len(set(c['document'] for c in embedded_chunks))
    }

    return stats
