"""Tests for assessment confidence scores and PDF/CSV report export.

Run with: python -m pytest test_report_export.py
No network or Gemini calls.
"""

import csv
import io

import pymupdf
from fastapi.testclient import TestClient

import main
from document_assessor import _confidence
from report_export import CSV_COLUMNS, build_csv, build_pdf


REPORT = {
    "total_criteria": 2,
    "found": 1,
    "partially_found": 0,
    "not_found": 1,
    "errors": 0,
    "assessment_results": [
        {
            "criterion": "Purpose",
            "question": "What is the purpose?",
            "answer": "It sets the refund policy [1][2].",
            "status": "FOUND",
            "confidence": 88,
            "confidence_label": "High",
            "sources": [
                {"citation": 1, "document": "policy.pdf", "page_number": 3, "text": "Refunds are given within 30 days."},
                {"citation": 2, "document": "terms.pdf", "page_number": 1, "text": "This policy covers refunds."},
            ],
        },
        {
            "criterion": "=HYPERLINK(\"x\")",
            "question": "Who signs it?",
            "answer": "I could not find the answer in the uploaded document.",
            "status": "NOT_FOUND",
            "confidence": 0,
            "confidence_label": "Low",
            "sources": [],
        },
    ],
}


def test_confidence_scores():
    evidence = [{"chunk_id": "a", "distance": 0.3}, {"chunk_id": "b", "distance": 0.9}]
    sources = [{"citation": 1, "chunk_id": "a"}, {"citation": 2, "chunk_id": "b"}]

    found, label = _confidence("FOUND", "Yes [1].", sources, evidence)
    partial, _ = _confidence("PARTIALLY_FOUND", "Maybe [1].", sources, evidence)
    weak, _ = _confidence("FOUND", "Yes [2].", sources, evidence)

    assert 0 < partial < found <= 100 and label in {"High", "Medium"}
    assert weak < found  # citing a less similar passage lowers the score
    assert _confidence("NOT_FOUND", "", [], evidence) == (0, "Low")
    assert _confidence("ERROR", "", [], []) == (0, "Low")


def test_csv_has_one_row_per_criterion_with_citations():
    rows = list(csv.DictReader(io.StringIO(build_csv(REPORT).decode("utf-8-sig"))))

    assert list(rows[0].keys()) == CSV_COLUMNS
    assert rows[0]["status"] == "Found"
    assert rows[0]["confidence"] == "88"
    assert rows[0]["citations"] == "[1] policy.pdf, page 3; [2] terms.pdf, page 1"
    assert "Refunds are given" in rows[0]["evidence"]
    assert rows[1]["criterion"].startswith("'=")  # no spreadsheet formulas


def test_pdf_contains_scores_and_page_citations():
    data = build_pdf(REPORT, title="Vendor check", documents=["policy.pdf", "terms.pdf"])
    with pymupdf.open("pdf", data) as document:
        text = "".join(page.get_text() for page in document)

    assert "Vendor check" in text
    assert "88/100 (High)" in text
    assert "[1] policy.pdf, page 3" in text
    assert "[2] terms.pdf, page 1" in text
    assert "Not found" in text
    assert "Page 1 of" in text


def test_long_report_spans_pages():
    long_report = dict(REPORT, assessment_results=REPORT["assessment_results"] * 40)
    with pymupdf.open("pdf", build_pdf(long_report)) as document:
        assert document.page_count > 1


def test_export_endpoint(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    client = TestClient(main.app)

    pdf = client.post("/assess/export", json={"format": "pdf", "report": REPORT})
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert "attachment" in pdf.headers["content-disposition"]

    csv_response = client.post("/assess/export", json={"format": "csv", "report": REPORT})
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")

    bad = client.post("/assess/export", json={"format": "pdf", "report": {}})
    assert bad.status_code == 422
