"""
Document chunker module for splitting extracted text into meaningful chunks.

This module takes raw extracted text from PDFs and splits it into
chunks while preserving metadata (document name, page number, chunk ID).
Metadata is critical for source attribution in the RAG pipeline.
"""

from typing import List, Dict, Any
from langchain_text_splitters import RecursiveCharacterTextSplitter


def chunk_extracted_pages(
    pages_data: List[Dict[str, Any]],
    document_name: str,
    chunk_size: int = 500,
    chunk_overlap: int = 50
) -> List[Dict[str, Any]]:
    """
    Split extracted PDF pages into chunks while preserving metadata.

    Args:
        pages_data (List[Dict]): Output from extract_text_from_pdf().
            Each dict contains: {'page_number': int, 'text': str}
        
        document_name (str): Name of the document (for metadata).
            Example: "sample.pdf"
        
        chunk_size (int): Target characters per chunk (default: 500).
            Larger = fewer chunks, smaller = more chunks
        
        chunk_overlap (int): Characters to overlap between chunks (default: 50).
            Helps preserve context across chunk boundaries

    Returns:
        List[Dict]: List of chunk dicts, each containing:
            - 'chunk_id' (str): Unique chunk identifier
            - 'document' (str): Document name
            - 'page_number' (int): Page this chunk came from
            - 'text' (str): The chunk text
            - 'chunk_index' (int): Position within the page

    Example:
        >>> pages = extract_text_from_pdf('sample.pdf')
        >>> chunks = chunk_extracted_pages(pages, 'sample.pdf')
        >>> for chunk in chunks:
        ...     print(f"Chunk {chunk['chunk_id']} (Page {chunk['page_number']})")
    """

    # Initialize the text splitter
    # RecursiveCharacterTextSplitter is ideal for documents:
    # It tries to split on sentences, then paragraphs, then words
    # This keeps related text together
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", " ", ""]  # Split hierarchy
    )

    chunks_data = []
    global_chunk_id = 0

    # Process each page
    for page_data in pages_data:
        page_number = page_data['page_number']
        page_text = page_data['text']

        # Skip empty pages
        if not page_text.strip():
            continue

        # Split this page's text into chunks
        page_chunks = splitter.split_text(page_text)

        # Wrap each chunk with metadata
        for chunk_index, chunk_text in enumerate(page_chunks):
            chunk_id = f"{document_name.replace('.pdf', '')}_p{page_number}_c{chunk_index}"

            chunk_dict = {
                'chunk_id': chunk_id,
                'document': document_name,
                'page_number': page_number,
                'chunk_index': chunk_index,
                'text': chunk_text
            }

            chunks_data.append(chunk_dict)
            global_chunk_id += 1

    return chunks_data


def merge_chunks_by_page(chunks_data: List[Dict[str, Any]]) -> Dict[int, List[Dict[str, Any]]]:
    """
    Organize chunks by page number.

    Args:
        chunks_data: Output from chunk_extracted_pages()

    Returns:
        Dict mapping page_number -> list of chunks on that page

    Example:
        >>> chunks_by_page = merge_chunks_by_page(chunks)
        >>> page_1_chunks = chunks_by_page[1]
    """
    chunks_by_page = {}

    for chunk in chunks_data:
        page_num = chunk['page_number']
        if page_num not in chunks_by_page:
            chunks_by_page[page_num] = []
        chunks_by_page[page_num].append(chunk)

    return chunks_by_page


def print_chunks_summary(chunks_data: List[Dict[str, Any]]) -> None:
    """
    Print a summary of chunks for debugging.

    Args:
        chunks_data: Output from chunk_extracted_pages()
    """
    print("\n" + "=" * 70)
    print("CHUNKING SUMMARY")
    print("=" * 70)
    print(f"Total chunks created: {len(chunks_data)}\n")

    chunks_by_page = merge_chunks_by_page(chunks_data)

    for page_num in sorted(chunks_by_page.keys()):
        page_chunks = chunks_by_page[page_num]
        print(f"Page {page_num}: {len(page_chunks)} chunk(s)")

        for chunk in page_chunks:
            chunk_text_preview = chunk['text'][:60].replace('\n', ' ')
            print(f"  - {chunk['chunk_id']}")
            print(f"    Preview: {chunk_text_preview}...")
            print(f"    Size: {len(chunk['text'])} characters")
            print()
