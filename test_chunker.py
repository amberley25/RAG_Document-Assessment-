"""
Test script for document chunking and metadata preservation.

This script:
1. Extracts text from a PDF using pdf_processor
2. Chunks the text using document_chunker
3. Verifies metadata is preserved
4. Displays chunks organized by page
"""

from pdf_processor import extract_text_from_pdf
from document_chunker import chunk_extracted_pages, print_chunks_summary


def test_document_chunking():
    """Test document chunking with metadata preservation."""
    pdf_path = "documents/sample.pdf"
    document_name = "sample.pdf"

    print("\n" + "=" * 70)
    print("DOCUMENT CHUNKING TEST")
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

        # Step 3: Display chunking summary
        print_chunks_summary(chunks_data)

        # Step 4: Verify metadata preservation
        print("\n" + "=" * 70)
        print("METADATA VERIFICATION")
        print("=" * 70)

        # Check all chunks have required metadata
        required_fields = {'chunk_id', 'document', 'page_number', 'chunk_index', 'text'}
        all_valid = True

        for i, chunk in enumerate(chunks_data):
            missing_fields = required_fields - set(chunk.keys())
            if missing_fields:
                print(f"✗ Chunk {i} missing fields: {missing_fields}")
                all_valid = False

        if all_valid:
            print(f"✓ All {len(chunks_data)} chunks have required metadata fields")
            print(f"  Required fields: {', '.join(sorted(required_fields))}\n")

        # Display sample chunks with full metadata
        print("=" * 70)
        print("SAMPLE CHUNKS (First 3)")
        print("=" * 70 + "\n")

        for chunk in chunks_data[:3]:
            print(f"Chunk ID: {chunk['chunk_id']}")
            print(f"Document: {chunk['document']}")
            print(f"Page: {chunk['page_number']}")
            print(f"Chunk Index: {chunk['chunk_index']}")
            print(f"Text Length: {len(chunk['text'])} characters")
            print(f"Text Preview:")
            print(f"  {chunk['text'][:200]}...")
            print("\n" + "─" * 70 + "\n")

        print("\n✓ Test completed successfully!")
        print(f"  Total pages: {len(pages_data)}")
        print(f"  Total chunks: {len(chunks_data)}")
        print(f"  Average chunk size: {sum(len(c['text']) for c in chunks_data) // len(chunks_data)} characters")

    except FileNotFoundError as e:
        print(f"✗ Error: {e}")
        print("\nTo run this test, please place a real PDF file at: documents/sample.pdf")
    except ValueError as e:
        print(f"✗ Error: {e}")
        print("\nPlease ensure the file is a valid PDF.")
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    test_document_chunking()
