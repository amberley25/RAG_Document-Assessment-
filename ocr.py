"""
OCR for scanned or image-only PDF pages.

A scanned PDF page is a picture with no text layer, so PyMuPDF's get_text()
returns nothing for it. For those pages we render the page to a PNG with
PyMuPDF and ask Gemini (the same API key the app already uses) to transcribe
it. This needs no system package such as Tesseract, so it runs on Render's
native Python runtime without a Dockerfile or build script.

Settings (all optional):
    OCR_ENABLED       "true" (default) / "false"
    OCR_MAX_PAGES     most pages OCR'd per upload (default 30)
    OCR_MIN_CHARS     a page with fewer extracted characters is OCR'd (default 20)
    OCR_DPI           render resolution sent to Gemini (default 150)
    OCR_MAX_WORKERS   pages OCR'd in parallel (default 4)
    GEMINI_OCR_MODEL  model used for OCR (default: GEMINI_GENERATION_MODEL)
"""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

import pymupdf
from google.genai import types


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


OCR_ENABLED = _env_bool("OCR_ENABLED", True)
OCR_MAX_PAGES = max(0, int(os.getenv("OCR_MAX_PAGES", "30")))
OCR_MIN_CHARS = max(0, int(os.getenv("OCR_MIN_CHARS", "20")))
OCR_DPI = max(72, int(os.getenv("OCR_DPI", "150")))
OCR_MAX_WORKERS = max(1, int(os.getenv("OCR_MAX_WORKERS", "4")))

OCR_PROMPT = (
    "This image is one page of a scanned document. Transcribe all of the text on "
    "the page exactly as written, in normal reading order. Keep headings, list items "
    "and table rows on their own lines. Do not summarise, translate, explain or add "
    "anything. If the page has no readable text, reply with nothing."
)


def _ocr_model() -> str:
    return (
        os.getenv("GEMINI_OCR_MODEL")
        or os.getenv("GEMINI_GENERATION_MODEL")
        or "gemini-3.6-flash"
    )


def page_needs_ocr(text: str) -> bool:
    """True when a page's own text layer is (almost) empty."""
    return len((text or "").strip()) < OCR_MIN_CHARS


def render_page_png(pdf_path: str, page_number: int, dpi: int = OCR_DPI) -> bytes:
    """Render one page (1-indexed) to PNG bytes. Grayscale keeps the image small."""
    with pymupdf.open(pdf_path) as document:
        page = document[page_number - 1]
        pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        return pixmap.tobytes("png")


def ocr_image(png_bytes: bytes) -> str:
    """Send one page image to Gemini and return the transcribed text."""
    # Imported here so the module (and pdf_processor) loads without an API key.
    from embeddings import get_gemini_client
    from llm import _extract_text_from_response

    client = get_gemini_client()
    response = client.models.generate_content(
        model=_ocr_model(),
        contents=[
            types.Part.from_bytes(data=png_bytes, mime_type="image/png"),
            OCR_PROMPT,
        ],
    )
    return _extract_text_from_response(response)


def ocr_pages(pdf_path: str, pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Fill in text for pages that have no text layer.

    pages is the list from extract_text_from_pdf. Pages that need OCR get their
    "text" replaced with the OCR result and "ocr": True. Pages after
    OCR_MAX_PAGES are left as they are (empty) and marked "ocr_skipped": True.
    A page whose OCR call fails keeps its empty text and gets "ocr_error".
    Returns the same list.
    """
    if not OCR_ENABLED:
        return pages

    targets = [page for page in pages if page_needs_ocr(str(page.get("text", "")))]
    if not targets:
        return pages

    to_run = targets[:OCR_MAX_PAGES]
    for page in targets[OCR_MAX_PAGES:]:
        page["ocr_skipped"] = True

    def _run(page: Dict[str, Any]) -> None:
        number = int(page["page_number"])
        try:
            text = ocr_image(render_page_png(pdf_path, number))
            page["text"] = text or ""
            page["ocr"] = True
        except Exception as exc:  # keep going with the other pages
            print(f"[OCR] Page {number} failed: {exc}")
            page["ocr_error"] = str(exc)

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=min(OCR_MAX_WORKERS, len(to_run))) as executor:
        list(executor.map(_run, to_run))
    print(
        f"[OCR] {len(to_run)} page(s) of {os.path.basename(pdf_path)} OCR'd with "
        f"{_ocr_model()} in {time.perf_counter() - started:.1f}s"
        + (f"; {len(targets) - len(to_run)} skipped (OCR_MAX_PAGES)" if len(targets) > len(to_run) else "")
    )
    return pages


__all__ = ["OCR_ENABLED", "page_needs_ocr", "render_page_png", "ocr_image", "ocr_pages"]
