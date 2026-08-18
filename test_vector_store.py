"""
Test script for FAISS Vector Store with complete pipeline.

This script runs the complete RAG pipeline:
1. Extract text from PDF
2. Chunk the text with metadata
3. Generate embeddings using Google Gemini
4. Create FAISS index from embeddings
5. Save FAISS index and metadata
6. Load FAISS index and metadata
7. Verify consistency and statistics
"""

from pdf_processor import extract_text_from_pdf
from document_chunker import chunk_extracted_pages
from embeddings import generate_embeddings_for_chunks
from vector_store import (
    create_faiss_index,
    save_vector_store,
    load_vector_store,
    get_index_statistics,
    print_index_summary
)


def test_vector_store():
    """Test complete FAISS vector store pipeline."""
    pdf_path = "documents/sample.pdf"
    document_name = "sample.pdf"
    index_path = "vector_store/index.faiss"
    metadata_path = "vector_store/metadata.pkl"

    print("\n" + "=" * 70)
    print("FAISS VECTOR STORE TEST")
    print("=" * 70)
    print(f"Testing PDF: {pdf_path}\n")

    try:
        # Step 1: Extract text from PDF
        print("Step 1: Extracting PDF...")
        pages_data = extract_text_from_pdf(pdf_path)
        print(f"✓ {len(pages_data)} pages extracted\n")

        # Step 2: Chunk the extracted pages
        print("Step 2: Chunking text...")
        chunks_data = chunk_extracted_pages(
            pages_data,
            document_name,
            chunk_size=500,
            chunk_overlap=50
        )
        print(f"✓ {len(chunks_data)} chunks created\n")

        # Step 3: Generate embeddings with Gemini
        print("Step 3: Generating Gemini embeddings...")
        embedded_chunks = generate_embeddings_for_chunks(chunks_data)
        embedding_dim = len(embedded_chunks[0]['embedding'])
        print(f"✓ {len(embedded_chunks)} embeddings generated")
        print(f"✓ Dimension: {embedding_dim}\n")

        # Step 4: Create FAISS index
        print("Step 4: Creating FAISS index...")
        index, metadata = create_faiss_index(embedded_chunks)
        print(f"✓ Index created")
        print(f"✓ Dimension: {index.d}")
        print(f"✓ Vectors stored: {index.ntotal}\n")

        # Step 5: Save vector store
        print("Step 5: Saving vector store...")
        save_vector_store(index, metadata, index_path, metadata_path)
        print(f"✓ FAISS index saved")
        print(f"✓ Metadata saved\n")

        # Step 6: Load vector store
        print("Step 6: Loading vector store...")
        loaded_index, loaded_metadata = load_vector_store(index_path, metadata_path)
        print(f"✓ Index loaded")
        print(f"✓ Metadata loaded\n")

        # Step 7: Verification
        print("Step 7: Verification...")
        verification_passed = True

        # Check vector count
        if loaded_index.ntotal == len(embedded_chunks):
            print(f"✓ Vector count matches embedding count: {loaded_index.ntotal}")
        else:
            print(f"✗ Vector count mismatch: {loaded_index.ntotal} vs {len(embedded_chunks)}")
            verification_passed = False

        # Check metadata count
        if len(loaded_metadata) == len(embedded_chunks):
            print(f"✓ Metadata count matches embedding count: {len(loaded_metadata)}")
        else:
            print(f"✗ Metadata count mismatch: {len(loaded_metadata)} vs {len(embedded_chunks)}")
            verification_passed = False

        # Check dimension
        if loaded_index.d == embedding_dim:
            print(f"✓ Vector dimension correct: {loaded_index.d}")
        else:
            print(f"✗ Dimension mismatch: {loaded_index.d} vs {embedding_dim}")
            verification_passed = False

        # Verify metadata fields
        print(f"\nVerifying metadata fields...")
        required_fields = {'chunk_id', 'document', 'page_number', 'chunk_index', 'text'}
        all_valid = True

        for i, meta in enumerate(loaded_metadata[:3]):  # Check first 3
            missing_fields = required_fields - set(meta.keys())
            if missing_fields:
                print(f"✗ Metadata {i} missing fields: {missing_fields}")
                all_valid = False

        if all_valid:
            print(f"✓ All metadata entries have required fields")

        for i, meta in enumerate(loaded_metadata):
            missing_fields = required_fields - set(meta.keys())
            if missing_fields:
                print(f"✗ Metadata {i} missing fields: {missing_fields}")
                verification_passed = False
                break

        # Print sample metadata
        print(f"\nSample metadata (first chunk):")
        if loaded_metadata:
            sample = loaded_metadata[0]
            print(f"  Chunk ID: {sample['chunk_id']}")
            print(f"  Document: {sample['document']}")
            print(f"  Page: {sample['page_number']}")
            print(f"  Index: {sample['chunk_index']}")
            print(f"  Text preview: {sample['text'][:60]}...")

        # Print index statistics
        print_index_summary(loaded_index, loaded_metadata)

        # Final result
        print("\n" + "=" * 70)
        if verification_passed:
            print("MILESTONE 4: PASSED ✓")
        else:
            print("MILESTONE 4: FAILED ✗")
        print("=" * 70)

        return verification_passed

    except Exception as e:
        print(f"\n✗ Error: {e}")
        print("\n" + "=" * 70)
        print("MILESTONE 4: FAILED ✗")
        print("=" * 70)
        raise


if __name__ == "__main__":
    success = test_vector_store()
    exit(0 if success else 1)
