"""
Build downloadable assessment reports (CSV and PDF) from an /assess result.

The report is made from the result the user already has on screen, so
exporting does not run the assessment (and Gemini) again. The PDF is drawn with
PyMuPDF, which the backend already installs, so no new package is needed.
"""

import csv
import html
import io
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pymupdf


STATUS_LABELS = {
    "FOUND": "Found",
    "PARTIALLY_FOUND": "Partially found",
    "NOT_FOUND": "Not found",
    "ERROR": "Error",
}

CSV_COLUMNS = [
    "criterion",
    "question",
    "status",
    "confidence",
    "confidence_label",
    "answer",
    "citations",
    "evidence",
]

EXCERPT_CHARS = 300


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _excerpt(text: Any, limit: int = EXCERPT_CHARS) -> str:
    cleaned = re.sub(r"\s+", " ", _text(text))
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def _source_ref(source: Dict[str, Any], position: int) -> str:
    number = source.get("citation") or position
    document = _text(source.get("document")) or "document"
    page = source.get("page_number")
    return f"[{number}] {document}, page {page}" if page not in (None, "") else f"[{number}] {document}"


def _rows(report: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for item in report.get("assessment_results") or []:
        if not isinstance(item, dict):
            continue
        sources = [s for s in item.get("sources") or [] if isinstance(s, dict)]
        status = _text(item.get("status")) or "ERROR"
        rows.append(
            {
                "criterion": _text(item.get("criterion")),
                "question": _text(item.get("question")),
                "status": status,
                "status_label": STATUS_LABELS.get(status, status),
                "confidence": item.get("confidence"),
                "confidence_label": _text(item.get("confidence_label")),
                "answer": _text(item.get("answer")) or _text(item.get("error")),
                "sources": [
                    {"ref": _source_ref(source, index), "excerpt": _excerpt(source.get("text"))}
                    for index, source in enumerate(sources, start=1)
                ],
            }
        )
    return rows


def _csv_safe(value: Any) -> Any:
    """Stop spreadsheet apps from running a cell as a formula."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def build_csv(report: Dict[str, Any]) -> bytes:
    """One row per criterion. Returns UTF-8 bytes with a BOM so Excel reads accents."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for row in _rows(report):
        writer.writerow(
            {
                "criterion": _csv_safe(row["criterion"]),
                "question": _csv_safe(row["question"]),
                "status": row["status_label"],
                "confidence": "" if row["confidence"] is None else row["confidence"],
                "confidence_label": row["confidence_label"],
                "answer": _csv_safe(row["answer"]),
                "citations": "; ".join(source["ref"] for source in row["sources"]),
                "evidence": _csv_safe(
                    "\n\n".join(f"{source['ref']}: {source['excerpt']}" for source in row["sources"])
                ),
            }
        )
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


PDF_CSS = """
* { font-family: sans-serif; }
body { font-size: 10pt; color: #1f2937; }
h1 { font-size: 18pt; margin: 0 0 4pt 0; color: #111827; }
h2 { font-size: 13pt; margin: 14pt 0 2pt 0; color: #111827; }
p { margin: 3pt 0; }
.meta { color: #6b7280; font-size: 9pt; }
.label { color: #6b7280; font-size: 9pt; }
.status { font-weight: bold; }
.found { color: #047857; }
.partially_found { color: #b45309; }
.not_found { color: #b91c1c; }
.error { color: #6b7280; }
.evidence { margin: 2pt 0 2pt 10pt; font-size: 9pt; color: #374151; }
.ref { font-weight: bold; }
.note { color: #6b7280; font-size: 8pt; margin-top: 16pt; }
"""


def _pdf_html(report: Dict[str, Any], title: str, documents: List[str]) -> str:
    esc = html.escape
    rows = _rows(report)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    parts = [f"<h1>{esc(title)}</h1>", f"<p class='meta'>Generated {generated}</p>"]
    if documents:
        parts.append(f"<p class='meta'>Documents: {esc(', '.join(documents))}</p>")

    counts = [
        ("Criteria", report.get("total_criteria", len(rows))),
        ("Found", report.get("found", 0)),
        ("Partially found", report.get("partially_found", 0)),
        ("Not found", report.get("not_found", 0)),
    ]
    if report.get("errors"):
        counts.append(("Errors", report.get("errors")))
    parts.append(
        "<p>"
        + " &#160;&#160;|&#160;&#160; ".join(f"<b>{esc(str(value))}</b> {esc(name)}" for name, value in counts)
        + "</p>"
    )

    for index, row in enumerate(rows, start=1):
        status_class = row["status"].lower()
        confidence = (
            f"{row['confidence']}/100 ({esc(row['confidence_label'])})"
            if row["confidence"] is not None
            else "n/a"
        )
        parts.append(f"<h2>{index}. {esc(row['criterion'])}</h2>")
        parts.append(f"<p class='label'>Question: {esc(row['question'])}</p>")
        parts.append(
            f"<p><span class='status {status_class}'>{esc(row['status_label'])}</span>"
            f" &#160;·&#160; Confidence: <b>{confidence}</b></p>"
        )
        if row["answer"]:
            parts.append(f"<p>{esc(row['answer'])}</p>")
        if row["sources"]:
            parts.append("<p class='label'>Supporting evidence</p>")
            for source in row["sources"]:
                parts.append(
                    f"<p class='evidence'><span class='ref'>{esc(source['ref'])}</span>"
                    f" &#8212; {esc(source['excerpt'])}</p>"
                )
        else:
            parts.append("<p class='evidence'>No supporting evidence in the selected documents.</p>")

    parts.append(
        "<p class='note'>Confidence is a 0-100 heuristic based on the verdict, how closely the "
        "cited passages match the question, and how many passages the answer cites. It is not "
        "a probability. Answers were generated by AI from the documents listed above.</p>"
    )
    return "<body>" + "".join(parts) + "</body>"


def build_pdf(
    report: Dict[str, Any],
    title: str = "Assessment report",
    documents: Optional[List[str]] = None,
) -> bytes:
    """Render the report as an A4 PDF and return its bytes."""
    story = pymupdf.Story(html=_pdf_html(report, title, documents or []), user_css=PDF_CSS)
    buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(buffer)
    page_rect = pymupdf.paper_rect("a4")
    content_rect = page_rect + (40, 40, -40, -50)

    page_number = 0
    more = True
    while more:
        page_number += 1
        device = writer.begin_page(page_rect)
        more, _ = story.place(content_rect)
        story.draw(device)
        writer.end_page()
    writer.close()

    # Add page numbers in the footer.
    with pymupdf.open("pdf", buffer.getvalue()) as document:
        total = document.page_count
        for page in document:
            page.insert_text(
                (page_rect.width - 110, page_rect.height - 25),
                f"Page {page.number + 1} of {total}",
                fontsize=8,
                color=(0.42, 0.45, 0.5),
            )
        return document.tobytes(garbage=3, deflate=True)


__all__ = ["build_csv", "build_pdf", "CSV_COLUMNS"]
