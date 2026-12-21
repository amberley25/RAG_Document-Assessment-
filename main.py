import json
import os
import shutil
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from auth import auth_enabled, get_current_user
from document_assessor import assess_document
from document_chunker import chunk_extracted_pages
from embeddings import generate_embeddings_for_chunks
from evaluation import (
    load_benchmark,
    load_benchmark_store,
    load_runs,
    run_evaluation,
    save_run,
)
from ocr import OCR_ENABLED
from pdf_processor import extract_text_from_pdf
from report_export import build_csv, build_pdf
from rag_pipeline import _load_for_question, run_rag_pipeline, stream_rag_pipeline
from user_store import (
    delete_document,
    document_paths,
    library_dir,
    list_documents,
    new_document,
    store_paths,
    write_document_info,
)
from vector_store import create_faiss_index, save_vector_store


app = FastAPI(
    title="RAG Document Assessment API",
    version="1.0.0",
)

# Browser origins allowed to call this API. Override on Render with a
# comma-separated ALLOWED_ORIGINS env var (no trailing slashes).
DEFAULT_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://rag-document-assessment-frontend.onrender.com",
]


def _get_allowed_origins() -> List[str]:
    raw = os.getenv("ALLOWED_ORIGINS", "")
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or DEFAULT_ALLOWED_ORIGINS


app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["POST", "GET", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


BASE_DIR = Path(__file__).resolve().parent
# Shared store used when sign-in is off. Signed-in users get their own folder
# (see user_store.py).
INDEX_PATH, METADATA_PATH = store_paths(None)

# Largest PDF accepted by /upload, in megabytes. Configurable via MAX_UPLOAD_MB.
MAX_UPLOAD_MB = float(os.getenv("MAX_UPLOAD_MB", "10"))
MAX_UPLOAD_BYTES = int(MAX_UPLOAD_MB * 1024 * 1024)
UPLOAD_READ_CHUNK_BYTES = 1024 * 1024

# Most PDFs one user may keep in their library. Configurable via MAX_DOCUMENTS.
MAX_DOCUMENTS = int(os.getenv("MAX_DOCUMENTS", "20"))

# Most questions in one custom evaluation run.
MAX_EVAL_CASES = 30

# Users with an evaluation running (one at a time per user, it is Gemini-heavy).
_EVAL_RUNNING: set = set()
_EVAL_RUNNING_LOCK = threading.Lock()

# Most criteria (and document names) one exported report may hold.
MAX_EXPORT_ITEMS = 200

# Uploads now run in worker threads, so two could finish at once. This lock keeps
# the index and metadata files from being swapped in by different uploads.
_VECTOR_STORE_WRITE_LOCK = threading.Lock()


def _safe_process_upload_result(
    *,
    success: bool,
    document_name: str,
    chunks_created: Optional[int] = None,
    status: str = "error",
    message: str = "Processing failed.",
) -> Dict[str, Any]:
    """Return a consistent result payload for upload-processing outcomes."""
    return {
        "success": success,
        "document_name": document_name,
        "chunks_created": chunks_created,
        "status": status,
        "message": message,
    }


def _process_uploaded_pdf_file(
    pdf_path: str,
    document_name: Optional[str] = None,
    index_path: Optional[Path] = None,
    metadata_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Process a saved PDF using the existing extraction, chunking, embedding, and FAISS pipeline.

    The active vector store is only replaced after extraction, chunking, embedding, and index
    creation all succeed. This keeps the current index usable if a new upload fails.
    index_path / metadata_path choose whose store is replaced (default: the shared one).
    """
    index_path = Path(index_path) if index_path else INDEX_PATH
    metadata_path = Path(metadata_path) if metadata_path else METADATA_PATH
    if not pdf_path:
        return _safe_process_upload_result(
            success=False,
            document_name=document_name or "unknown.pdf",
            chunks_created=None,
            status="error",
            message="No PDF path was provided.",
        )

    file_path = Path(pdf_path)
    resolved_document_name = document_name or file_path.name

    if not file_path.exists():
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=None,
            status="error",
            message=f"PDF file not found: {pdf_path}",
        )

    try:
        # Scanned pages (no text layer) are OCR'd; see ocr.py.
        pages_data = extract_text_from_pdf(str(file_path), use_ocr=True)
        if not pages_data:
            raise ValueError("The uploaded PDF did not produce any pages for extraction.")

        meaningful_pages = [page for page in pages_data if str(page.get("text", "")).strip()]
        if not meaningful_pages:
            raise ValueError(
                "The uploaded PDF did not contain readable text, and OCR found none either."
                if OCR_ENABLED
                else "The uploaded PDF did not contain readable extracted text (OCR is turned off)."
            )
        ocr_page_count = sum(1 for page in meaningful_pages if page.get("ocr"))
        ocr_skipped_count = sum(1 for page in pages_data if page.get("ocr_skipped"))
    except FileNotFoundError as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=None,
            status="error",
            message=f"PDF file not found: {str(exc)}",
        )
    except ValueError as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=None,
            status="error",
            message=f"Extraction failed: {str(exc)}",
        )
    except Exception as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=None,
            status="error",
            message=f"Extraction failed: {str(exc)}",
        )

    try:
        chunks_data = chunk_extracted_pages(meaningful_pages, resolved_document_name)
        if not chunks_data:
            raise ValueError("No chunks were created from the extracted PDF text.")
    except ValueError as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=None,
            status="error",
            message=f"Chunking failed: {str(exc)}",
        )
    except Exception as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=None,
            status="error",
            message=f"Chunking failed: {str(exc)}",
        )

    try:
        embedded_chunks = generate_embeddings_for_chunks(chunks_data)
        if not embedded_chunks:
            raise ValueError("Embedding generation did not produce any vectors.")
        if len(embedded_chunks) != len(chunks_data):
            raise ValueError(
                "Embedding generation produced an incomplete result: "
                f"expected {len(chunks_data)} embeddings, got {len(embedded_chunks)}."
            )
    except ValueError as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=len(chunks_data),
            status="error",
            message=f"Embedding failed: {str(exc)}",
        )
    except Exception as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=len(chunks_data),
            status="error",
            message=f"Embedding failed: {str(exc)}",
        )

    try:
        index, metadata = create_faiss_index(embedded_chunks)
    except ValueError as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=len(chunks_data),
            status="error",
            message=f"Vector store creation failed: {str(exc)}",
        )
    except Exception as exc:
        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=len(chunks_data),
            status="error",
            message=f"Vector store creation failed: {str(exc)}",
        )

    target_dir = index_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)

    temp_index_path = None
    temp_metadata_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=str(target_dir),
            prefix="index_",
            suffix=".faiss",
            delete=False,
        ) as temp_index:
            temp_index_path = temp_index.name

        with tempfile.NamedTemporaryFile(
            dir=str(target_dir),
            prefix="metadata_",
            suffix=".pkl",
            delete=False,
        ) as temp_metadata:
            temp_metadata_path = temp_metadata.name

        save_vector_store(index, metadata, temp_index_path, temp_metadata_path)

        with _VECTOR_STORE_WRITE_LOCK:
            os.replace(temp_index_path, str(index_path))
            os.replace(temp_metadata_path, str(metadata_path))

        result = _safe_process_upload_result(
            success=True,
            document_name=resolved_document_name,
            chunks_created=len(chunks_data),
            status="ready",
            message="PDF processed successfully and the active vector store was updated.",
        )
        result["pages"] = len(meaningful_pages)
        result["ocr_pages"] = ocr_page_count
        if ocr_skipped_count:
            result["ocr_skipped_pages"] = ocr_skipped_count
        return result
    except Exception as exc:
        for temp_path in (temp_index_path, temp_metadata_path):
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

        return _safe_process_upload_result(
            success=False,
            document_name=resolved_document_name,
            chunks_created=len(chunks_data),
            status="error",
            message=f"Vector store save failed: {str(exc)}",
        )


def _user_store_paths(user: Optional[Dict[str, Any]]):
    """Return the user's (index_path, metadata_path); 401 if the token has no usable user id."""
    try:
        return store_paths(user)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid sign-in token. Please sign in again.",
        ) from exc


def _library_documents(user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The user's documents; 401 if the token has no usable user id."""
    _user_store_paths(user)
    return list_documents(user)


def _selected_stores(user: Optional[Dict[str, Any]], document_ids: Optional[List[str]]):
    """(index_path, metadata_path) for each document to search.

    No document_ids (or an empty list) means every document in the library.
    A clear 404 if the library is empty or an id isn't in it.
    """
    documents = _library_documents(user)
    if not documents:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You have not uploaded a document yet. Upload a PDF on the Documents page first.",
        )

    ids = list(dict.fromkeys(document_ids or [])) or [doc["id"] for doc in documents]
    stores = []
    for document_id in ids:
        try:
            stores.append(document_paths(user, document_id))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One of the chosen documents is no longer in your library. Refresh the page and pick again.",
            ) from exc
    return stores


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Question to ask the RAG pipeline")
    top_k: int = Field(default=5, gt=0, description="Number of retrieved chunks to use")
    document_ids: Optional[List[str]] = Field(
        default=None,
        description="Library documents to search. Leave out to search all of them.",
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        if value is None or not value.strip():
            raise ValueError("Question cannot be empty.")
        return value.strip()


class AssessmentCriterion(BaseModel):
    criterion: str = Field(..., min_length=1, description="Description of the assessment criterion")
    question: str = Field(..., min_length=1, description="Question to ask the RAG pipeline")

    @field_validator("criterion", "question")
    @classmethod
    def validate_text(cls, value: str, info) -> str:
        if value is None or not value.strip():
            raise ValueError(f"{info.field_name} cannot be empty.")
        return value.strip()


class AssessRequest(BaseModel):
    criteria: List[AssessmentCriterion] = Field(..., min_length=1, description="List of assessment criteria")
    top_k: int = Field(default=5, gt=0, description="Number of retrieved chunks to use per criterion")
    document_ids: Optional[List[str]] = Field(
        default=None,
        description="Library documents to search. Leave out to search all of them.",
    )


class AssessExportRequest(BaseModel):
    format: Literal["pdf", "csv"] = Field(default="pdf", description="Report file type")
    report: Dict[str, Any] = Field(..., description="The response body of POST /assess")
    title: str = Field(default="Assessment report", max_length=200)
    documents: List[str] = Field(default_factory=list, max_length=MAX_EXPORT_ITEMS)

    @field_validator("report")
    @classmethod
    def validate_report(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        results = value.get("assessment_results")
        if not isinstance(results, list) or not results:
            raise ValueError("report must contain assessment_results from POST /assess.")
        if len(results) > MAX_EXPORT_ITEMS:
            raise ValueError(f"A report can hold at most {MAX_EXPORT_ITEMS} criteria.")
        return value


class EvalCase(BaseModel):
    id: Optional[str] = Field(default=None, max_length=40)
    question: str = Field(..., min_length=1, max_length=1000)
    expected_pages: List[int] = Field(default_factory=list, max_length=50)
    expected_document: Optional[str] = Field(default=None, max_length=300)
    answer_keywords: List[str] = Field(default_factory=list, max_length=20)
    answerable: bool = True


class EvalRunRequest(BaseModel):
    test_set: Literal["benchmark", "custom"] = Field(
        default="benchmark",
        description="'benchmark' runs the built-in test set; 'custom' runs `cases` on your library.",
    )
    cases: List[EvalCase] = Field(default_factory=list, max_length=MAX_EVAL_CASES)
    document_ids: Optional[List[str]] = None
    top_k: int = Field(default=5, gt=0, le=20)
    include_answers: bool = Field(default=True, description="Also generate and grade answers (slower).")


@app.get("/")
def root() -> dict:
    """Return a welcome message and available API endpoints."""
    return {
        "message": "Welcome to the RAG Document Assessment API",
        "service": "RAG Document Assessment API",
        "endpoints": {
            "health": "/health",
            "ask": "/ask",
            "ask_stream": "/ask/stream",
            "assess": "/assess",
            "upload": "/upload",
            "documents": "/documents",
            "evaluation": "/eval/results",
            "me": "/me",
        },
    }


@app.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    user: Optional[Dict[str, Any]] = Depends(get_current_user),
) -> dict:
    """Upload a PDF, add it to the user's library, and return processing status."""
    if file is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "document_name": "unknown.pdf",
                "chunks_created": None,
                "status": "error",
                "message": "No file was uploaded.",
            },
        )

    original_name = file.filename or "uploaded.pdf"
    safe_name = Path(original_name).name
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "document_name": safe_name,
                "chunks_created": None,
                "status": "error",
                "message": "Only PDF files are allowed.",
            },
        )

    # Reject obvious non-PDF uploads even if the extension is not trustworthy.
    content_type = (file.content_type or "").lower()
    if content_type and content_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "document_name": safe_name,
                "chunks_created": None,
                "status": "error",
                "message": "Only PDF files are allowed.",
            },
        )

    # Each upload becomes a new document in this user's library. It is built in
    # a ".partial" folder and only renamed into place once fully processed, so
    # a failed upload never shows up and never touches other documents.
    if len(_library_documents(user)) >= MAX_DOCUMENTS:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "success": False,
                "document_name": safe_name,
                "chunks_created": None,
                "status": "error",
                "message": f"Your library already has {MAX_DOCUMENTS} documents. Delete one before adding another.",
            },
        )
    document_id, document_dir = new_document(user)
    staging_dir = document_dir.with_name(document_dir.name + ".partial")
    index_path = staging_dir / "index.faiss"
    metadata_path = staging_dir / "metadata.pkl"

    temp_dir = Path(tempfile.gettempdir()) / "rag_document_uploads"
    temp_dir.mkdir(parents=True, exist_ok=True)

    saved_path = None
    try:
        unique_name = f"{uuid.uuid4().hex}.pdf"
        saved_path = temp_dir / unique_name

        # Stream the upload to disk in pieces so an oversized file is rejected
        # without being held in memory.
        total_bytes = 0
        with open(saved_path, "wb") as upload_file:
            while True:
                piece = await file.read(UPLOAD_READ_CHUNK_BYTES)
                if not piece:
                    break
                total_bytes += len(piece)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail={
                            "success": False,
                            "document_name": safe_name,
                            "chunks_created": None,
                            "status": "error",
                            "message": f"PDF is larger than the {MAX_UPLOAD_MB:g} MB upload limit.",
                        },
                    )
                upload_file.write(piece)

        if total_bytes == 0:
            raise ValueError("Uploaded PDF is empty.")

        # Extraction, embedding and indexing are blocking work. Run them in a
        # worker thread so /health and other requests keep responding.
        result = await run_in_threadpool(
            _process_uploaded_pdf_file,
            str(saved_path),
            document_name=safe_name,
            index_path=index_path,
            metadata_path=metadata_path,
        )

        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result,
            )

        write_document_info(
            staging_dir,
            {
                "id": document_id,
                "name": safe_name,
                "pages": result.get("pages"),
                "chunks": result.get("chunks_created"),
                "ocr_pages": result.get("ocr_pages", 0),
            },
        )
        os.replace(staging_dir, document_dir)
        result["document_id"] = document_id
        result["message"] = "PDF processed successfully and added to your library."
        if result.get("ocr_pages"):
            result["message"] += f" {result['ocr_pages']} scanned page(s) were read with OCR."
        if result.get("ocr_skipped_pages"):
            result["message"] += (
                f" {result['ocr_skipped_pages']} more scanned page(s) were skipped (OCR page limit)."
            )
        return result
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "document_name": safe_name,
                "chunks_created": None,
                "status": "error",
                "message": f"Invalid PDF: {str(exc)}",
            },
        ) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "document_name": safe_name,
                "chunks_created": None,
                "status": "error",
                "message": f"Processing failed: {str(exc)}",
            },
        ) from exc
    finally:
        if saved_path and saved_path.exists():
            try:
                saved_path.unlink()
            except OSError:
                pass
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


@app.get("/documents")
def get_documents(user: Optional[Dict[str, Any]] = Depends(get_current_user)) -> dict:
    """List the PDFs in the user's library: id, name, pages, chunks, uploaded_at."""
    return {"documents": _library_documents(user), "max_documents": MAX_DOCUMENTS}


@app.delete("/documents/{document_id}")
def remove_document(
    document_id: str,
    user: Optional[Dict[str, Any]] = Depends(get_current_user),
) -> dict:
    """Delete one PDF (its index and metadata) from the user's library."""
    _user_store_paths(user)
    if not delete_document(user, document_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="That document is not in your library.",
        )
    return {"deleted": document_id, "documents": list_documents(user)}


@app.get("/health")
def health_check() -> dict:
    """Return service health status."""
    return {
        "status": "healthy",
        "service": "RAG Document Assessment API",
        "auth_enabled": auth_enabled(),
    }


@app.get("/me")
def read_current_user(user: Optional[Dict[str, Any]] = Depends(get_current_user)) -> dict:
    """Return the signed-in user, so the frontend can confirm its session with the backend."""
    return {"auth_enabled": auth_enabled(), "user": user}


@app.post("/ask")
def ask_question(
    payload: AskRequest,
    user: Optional[Dict[str, Any]] = Depends(get_current_user),
) -> dict:
    """Ask a grounded question through the existing RAG pipeline."""
    stores = _selected_stores(user, payload.document_ids)
    try:
        result = run_rag_pipeline(
            question=payload.question,
            top_k=payload.top_k,
            stores=stores,
        )
        return result
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid question: {str(exc)}",
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Vector store is unavailable: {str(exc)}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG pipeline failed: {str(exc)}",
        ) from exc


@app.post("/ask/stream")
def ask_question_stream(
    payload: AskRequest,
    user: Optional[Dict[str, Any]] = Depends(get_current_user),
) -> StreamingResponse:
    """Like /ask, but sends the answer as it is written.

    The body is newline-delimited JSON, one event per line:
      {"type": "token", "text": "..."}   a piece of the answer
      {"type": "done", "question", "answer", "sources", "retrieved_chunks"}
      {"type": "error", "message": "..."}   if something fails mid-way
    Sign-in and the "no document yet" check happen before streaming starts, so
    those still come back as normal 401/404 responses.
    """
    stores = _selected_stores(user, payload.document_ids)

    def events():
        try:
            for event in stream_rag_pipeline(
                question=payload.question,
                top_k=payload.top_k,
                stores=stores,
            ):
                yield json.dumps(event) + "\n"
        except FileNotFoundError as exc:
            yield json.dumps({"type": "error", "message": f"Vector store is unavailable: {exc}"}) + "\n"
        except ValueError as exc:
            yield json.dumps({"type": "error", "message": str(exc)}) + "\n"
        except Exception as exc:
            yield json.dumps({"type": "error", "message": f"RAG pipeline failed: {exc}"}) + "\n"

    # A plain (sync) generator runs in a worker thread, so the blocking Gemini
    # stream does not hold up other requests.
    return StreamingResponse(
        events(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/assess")
def assess_criteria(
    payload: AssessRequest,
    user: Optional[Dict[str, Any]] = Depends(get_current_user),
) -> dict:
    """Assess a document against multiple criteria using the existing assessment module."""
    stores = _selected_stores(user, payload.document_ids)
    try:
        criteria_payload = [
            {"criterion": item.criterion, "question": item.question}
            for item in payload.criteria
        ]
        result = assess_document(
            criteria=criteria_payload,
            top_k=payload.top_k,
            stores=stores,
        )
        return result
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid assessment criteria: {str(exc)}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document assessment failed: {str(exc)}",
        ) from exc


@app.post("/assess/export")
def export_assessment(
    payload: AssessExportRequest,
    user: Optional[Dict[str, Any]] = Depends(get_current_user),
) -> Response:
    """Turn an /assess result into a downloadable PDF or CSV report.

    The frontend sends back the result it already shows, so the assessment is
    not run again.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    try:
        if payload.format == "csv":
            body = build_csv(payload.report)
            media_type = "text/csv; charset=utf-8"
        else:
            body = build_pdf(payload.report, title=payload.title.strip() or "Assessment report", documents=payload.documents)
            media_type = "application/pdf"
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not build the report: {exc}",
        ) from exc

    filename = f"assessment-report-{stamp}.{payload.format}"
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _eval_folder(user: Optional[Dict[str, Any]]) -> Path:
    _user_store_paths(user)
    return library_dir(user)


@app.get("/eval/benchmark")
def get_eval_benchmark() -> dict:
    """The built-in test set: its document and questions with expected pages."""
    return load_benchmark()


@app.get("/eval/results")
def get_eval_results(user: Optional[Dict[str, Any]] = Depends(get_current_user)) -> dict:
    """The user's last evaluation run (full detail) and a short history of earlier runs."""
    return load_runs(_eval_folder(user))


@app.post("/eval/run")
def run_eval(
    payload: EvalRunRequest,
    user: Optional[Dict[str, Any]] = Depends(get_current_user),
) -> dict:
    """Measure retrieval (semantic vs keyword vs hybrid) and answer accuracy on a test set.

    Takes about a minute with answers on (one Gemini answer per question).
    The result is saved, so GET /eval/results returns it later.
    """
    folder = _eval_folder(user)
    if payload.test_set == "custom":
        if not payload.cases:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Add at least one test question.")
        stores = _selected_stores(user, payload.document_ids)
        cases = [case.model_dump() for case in payload.cases]
        name = "Custom test set"
    else:
        stores = None
        benchmark = load_benchmark()
        cases = benchmark["cases"]
        name = benchmark.get("name", "Benchmark")

    run_key = str(folder)
    with _EVAL_RUNNING_LOCK:
        if run_key in _EVAL_RUNNING:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An evaluation is already running for your account. Wait for it to finish.",
            )
        _EVAL_RUNNING.add(run_key)
    try:
        if stores is None:
            index, metadata = load_benchmark_store()
        else:
            index, metadata = _load_for_question(None, None, stores)
        report = run_evaluation(
            cases,
            index,
            metadata,
            top_k=payload.top_k,
            include_answers=payload.include_answers,
            name=name,
        )
        save_run(folder, report)
        return report
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Evaluation failed: {exc}",
        ) from exc
    finally:
        with _EVAL_RUNNING_LOCK:
            _EVAL_RUNNING.discard(run_key)
