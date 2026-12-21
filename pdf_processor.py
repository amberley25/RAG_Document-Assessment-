"""
PDF processor module for extracting text from PDF documents.

This module provides functionality to extract text from PDFs
page by page while preserving page information for the RAG pipeline.
"""

import pymupdf
from typing import List, Dict, Any


def extract_text_from_pdf(pdf_path: str, use_ocr: bool = False) -> List[Dict[str, Any]]:
    """
    Extract text from a PDF file page by page.

    Args:
        pdf_path (str): Path to the PDF file.
        use_ocr (bool): When True, pages with no text layer (scanned pages)
            are transcribed with OCR (see ocr.py) and marked 'ocr': True.

    Returns:
        List[Dict]: A list of dictionaries, each containing:
            - 'page_number' (int): The page number (1-indexed)
            - 'text' (str): The extracted text from that page

    Raises:
        FileNotFoundError: If the PDF file does not exist.
        ValueError: If the file is not a valid PDF.
        Exception: For other PDF processing errors.

    Example:
        >>> pages = extract_text_from_pdf('documents/sample.pdf')
        >>> for page in pages:
        ...     print(f"Page {page['page_number']}: {page['text'][:100]}")
    """
    pages_data = []

    try:
        # Open the PDF file
        pdf_document = pymupdf.open(pdf_path)
    except FileNotFoundError:
        raise FileNotFoundError(f"PDF file not found at: {pdf_path}")
    except Exception as e:
        # Handle both invalid PDF and other errors
        error_msg = str(e).lower()
        if "no such file" in error_msg or "cannot find" in error_msg:
            raise FileNotFoundError(f"PDF file not found at: {pdf_path}")
        if "not a pdf" in error_msg or "invalid" in error_msg or "file is damaged" in error_msg:
            raise ValueError(f"Invalid or damaged PDF file: {pdf_path}")
        raise Exception(f"Error opening PDF file: {str(e)}")

    try:
        # Iterate through each page
        total_pages = pdf_document.page_count
        for page_number in range(total_pages):
            try:
                # Get the page (0-indexed in fitz, but we use 1-indexed for output)
                page = pdf_document[page_number]

                # Extract text from the page
                text = page.get_text()

                # Store the page data
                pages_data.append({
                    'page_number': page_number + 1,  # Convert to 1-indexed
                    'text': text
                })

            except Exception as e:
                # Log error but continue processing other pages
                print(f"Warning: Error extracting text from page {page_number + 1}: {str(e)}")
                pages_data.append({
                    'page_number': page_number + 1,
                    'text': f"[Error extracting text: {str(e)}]"
                })

    finally:
        # Ensure the PDF is closed properly
        pdf_document.close()

    if use_ocr:
        # Imported here so plain text extraction never needs the OCR setup.
        from ocr import ocr_pages

        ocr_pages(pdf_path, pages_data)

    return pages_data
