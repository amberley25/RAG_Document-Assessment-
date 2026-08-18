"""
Test script for PDF text extraction.

This script tests the extract_text_from_pdf function by reading
a sample PDF and printing the extracted text by page.
"""

from pdf_processor import extract_text_from_pdf


def test_pdf_extraction():
    """Test PDF extraction functionality."""
    pdf_path = "documents/sample.pdf"

    print("=" * 70)
    print("PDF TEXT EXTRACTION TEST")
    print("=" * 70)
    print(f"Testing PDF: {pdf_path}\n")

    try:
        # Extract text from PDF
        pages_data = extract_text_from_pdf(pdf_path)

        # Display results
        print(f"✓ Successfully extracted text from {len(pages_data)} page(s)\n")

        for page in pages_data:
            page_num = page['page_number']
            text = page['text']

            print(f"{'─' * 70}")
            print(f"PAGE {page_num}")
            print(f"{'─' * 70}")
            print(text)
            print()

    except FileNotFoundError as e:
        print(f"✗ Error: {e}")
        print("\nTo run this test, please place a real PDF file at: documents/sample.pdf")
    except ValueError as e:
        print(f"✗ Error: {e}")
        print("\nPlease ensure the file is a valid PDF.")
    except Exception as e:
        print(f"✗ Unexpected error: {e}")


if __name__ == "__main__":
    test_pdf_extraction()
