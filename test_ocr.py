"""Tests for OCR of scanned (image-only) PDF pages.

Run with: python -m pytest test_ocr.py
No network or Gemini calls: the Gemini client is replaced with a stub.
"""

from types import SimpleNamespace

import pymupdf
import pytest

import ocr
from pdf_processor import extract_text_from_pdf


def make_pdf(path, scanned_pages=1, text_pages=1):
    """A PDF with real-text pages followed by image-only (scanned) pages."""
    document = pymupdf.open()
    for index in range(text_pages):
        page = document.new_page()
        page.insert_text((72, 72), f"Typed page {index + 1} with a real text layer.")
    for index in range(scanned_pages):
        # Draw text, turn the page into a picture, and place only the picture.
        source = pymupdf.open()
        source.new_page().insert_text((72, 72), f"Scanned page {index + 1}")
        pixmap = source[0].get_pixmap(dpi=72)
        page = document.new_page()
        page.insert_image(page.rect, pixmap=pixmap)
    document.save(str(path))
    return str(path)


class FakeModels:
    def __init__(self, fail_pages=()):
        self.calls = []
        self.fail_pages = fail_pages

    def generate_content(self, model, contents, config=None):
        self.calls.append(contents)
        image = contents[0]
        assert image.inline_data.mime_type == "image/png"
        assert image.inline_data.data[:8] == b"\x89PNG\r\n\x1a\n"
        if len(self.calls) in self.fail_pages:
            raise RuntimeError("quota exceeded")
        return SimpleNamespace(text=f"OCR text {len(self.calls)}")


@pytest.fixture
def fake_gemini(monkeypatch):
    import embeddings

    models = FakeModels()
    monkeypatch.setattr(embeddings, "get_gemini_client", lambda: SimpleNamespace(models=models))
    monkeypatch.setattr(ocr, "OCR_ENABLED", True)
    monkeypatch.setattr(ocr, "OCR_MAX_WORKERS", 1)
    return models


def test_scanned_pages_are_read_with_ocr(tmp_path, fake_gemini):
    pdf = make_pdf(tmp_path / "mixed.pdf", scanned_pages=2, text_pages=1)

    pages = extract_text_from_pdf(pdf, use_ocr=True)

    assert "Typed page 1" in pages[0]["text"]
    assert not pages[0].get("ocr")
    assert [p["text"] for p in pages[1:]] == ["OCR text 1", "OCR text 2"]
    assert all(p["ocr"] for p in pages[1:])
    assert len(fake_gemini.calls) == 2  # the typed page was not sent


def test_ocr_is_off_unless_asked(tmp_path, fake_gemini):
    pdf = make_pdf(tmp_path / "scan.pdf")
    pages = extract_text_from_pdf(pdf)
    assert pages[1]["text"].strip() == ""
    assert fake_gemini.calls == []


def test_page_limit_and_failures(tmp_path, fake_gemini, monkeypatch):
    monkeypatch.setattr(ocr, "OCR_MAX_PAGES", 2)
    fake_gemini.fail_pages = (2,)
    pdf = make_pdf(tmp_path / "long.pdf", scanned_pages=3, text_pages=0)

    pages = extract_text_from_pdf(pdf, use_ocr=True)

    assert pages[0]["text"] == "OCR text 1"
    assert pages[1]["text"].strip() == "" and "quota" in pages[1]["ocr_error"]
    assert pages[2].get("ocr_skipped") is True
    assert len(fake_gemini.calls) == 2


def test_ocr_disabled(tmp_path, fake_gemini, monkeypatch):
    monkeypatch.setattr(ocr, "OCR_ENABLED", False)
    pdf = make_pdf(tmp_path / "scan.pdf")
    extract_text_from_pdf(pdf, use_ocr=True)
    assert fake_gemini.calls == []


def test_upload_of_scanned_pdf_is_searchable(tmp_path, fake_gemini, monkeypatch):
    """A scanned-only PDF goes through /upload and reports its OCR'd pages."""
    from fastapi.testclient import TestClient

    import main
    from test_user_store import ALICE, SECRET, SUPABASE_URL, headers_for

    # Sign in as a test user so the upload goes to a temp library, not the
    # project's shared vector_store/ folder.
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(
        main,
        "generate_embeddings_for_chunks",
        lambda chunks: [dict(c, embedding=[1.0, 0.0, 0.0]) for c in chunks],
    )
    pdf = make_pdf(tmp_path / "scan.pdf", scanned_pages=2, text_pages=0)

    with open(pdf, "rb") as handle:
        response = TestClient(main.app).post(
            "/upload",
            files={"file": ("scan.pdf", handle.read(), "application/pdf")},
            headers=headers_for(ALICE),
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ocr_pages"] == 2
    assert "OCR" in body["message"]
