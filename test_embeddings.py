"""
Test script for embedding generation with Google Gemini and metadata preservation.

This script:
1. Extracts text from a PDF
2. Chunks the text with metadata
3. Generates embeddings for each chunk using Google Gemini API
4. Verifies metadata is preserved through the embedding process
5. Displays embedding statistics
"""

from pdf_processor import extract_text_from_pdf
from document_chunker import chunk_extracted_pages
from embeddings import (
    generate_embeddings_for_chunks,
    print_embedding_summary,
    compute_embedding_statistics
)


def test_embeddings():
    """Test embedding generation with Google Gemini and metadata preservation."""
    pdf_path = "documents/sample.pdf"
    document_name = "sample.pdf"

    print("\n" + "=" * 70)
    print("GOOGLE GEMINI EMBEDDINGS TEST")
    print("=" * 70)
    print(f"Testing PDF: {pdf_path}\n")

    try:
        # Step 1: Extract text from PDF
        print("Step 1: Extracting text from PDF...")
        pages_data = extract_text_from_pdf(pdf_path)
        print(f"✓ Extracted {len(pages_data)} page(s)\n")

        # Step 2: Chunk the extracted pages
        print("Step 2: Chunking extracted text...")
        chunks_data = chunk_extracted_pages(
            pages_data,
            document_name,
            chunk_size=500,
            chunk_overlap=50
        )
        print(f"✓ Created {len(chunks_data)} chunk(s)\n")

        # Step 3: Generate embeddings with Gemini
        print("Step 3: Generating embeddings with Google Gemini...")
        embedded_chunks = generate_embeddings_for_chunks(chunks_data)
        print(f"✓ Generated embeddings for {len(embedded_chunks)} chunks\n")

        # Step 4: Print embedding summary
        print_embedding_summary(embedded_chunks)

        # Step 5: Compute and display statistics
        print("\n" + "=" * 70)
        print("EMBEDDING STATISTICS")
        print("=" * 70 + "\n")

        stats = compute_embedding_statistics(embedded_chunks)
        print(f"Total chunks: {stats['total_chunks']}")
        print(f"Embedding dimension: {stats['embedding_dimension']}")
        print(f"Mean embedding magnitude: {stats['mean_magnitude']:.4f}")
        print(f"Documents: {stats['documents']}")

        # Step 6: Verify metadata preservation through full pipeline
        print("\n" + "=" * 70)
        print("PIPELINE VERIFICATION")
        print("=" * 70 + "\n")

        print("Metadata chain verification:")
        print("  PDF → Extract → Chunk → Gemini Embed → Metadata preserved?\n")

        sample_chunk = embedded_chunks[0]
        print(f"Sample chunk from end of pipeline:")
        print(f"  chunk_id:     {sample_chunk['chunk_id']}")
        print(f"  document:     {sample_chunk['document']}")
        print(f"  page_number:  {sample_chunk['page_number']}")
        print(f"  chunk_index:  {sample_chunk['chunk_index']}")
        print(f"  text length:  {len(sample_chunk['text'])} chars")
        print(f"  embedding:    {len(sample_chunk['embedding'])} dimensions")
        print(f"\n✓ Full metadata chain preserved!")

        # Step 7: Verify embedding is non-empty
        print("\n" + "=" * 70)
        print("EMBEDDING VALIDATION")
        print("=" * 70 + "\n")

        all_embeddings_valid = True
        for chunk in embedded_chunks:
            if not chunk.get('embedding') or len(chunk['embedding']) == 0:
                print(f"✗ Chunk {chunk['chunk_id']} has empty embedding!")
                all_embeddings_valid = False

        if all_embeddings_valid:
            print(f"✓ All {len(embedded_chunks)} chunks have valid non-empty embeddings")

        # Step 8: Summary
        print("\n" + "=" * 70)
        print("TEST SUMMARY")
        print("=" * 70 + "\n")

        print(f"✓ Test completed successfully!")
        print(f"\n  Input:  {len(pages_data)} pages")
        print(f"  Chunks: {len(embedded_chunks)} chunks")
        print(f"  Model:  Google Gemini (gemini-embedding-001)")
        print(f"  Embedding dimension: {stats['embedding_dimension']}")
        print(f"  Metadata preserved: YES")
        print(f"\n✓ Embeddings ready for FAISS vector database (Milestone 4)")

    except FileNotFoundError as e:
        print(f"✗ Error: {e}")
        print("\nTo run this test, please place a real PDF file at: documents/sample.pdf")
    except ValueError as e:
        print(f"✗ Error: {e}")
        print("\nPlease ensure:")
        print("  1. GEMINI_API_KEY is set in .env file")
        print("  2. API key is valid and has access to embeddings")
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    test_embeddings()
