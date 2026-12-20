"""Where each user's documents live on disk.

When sign-in is on, every user gets their own library folder, and each PDF
they upload gets its own small FAISS index inside it:

    <DATA_DIR>/users/<supabase user id>/docs/<document id>/index.faiss
    <DATA_DIR>/users/<supabase user id>/docs/<document id>/metadata.pkl
    <DATA_DIR>/users/<supabase user id>/docs/<document id>/info.json

Keeping one index per document means adding a PDF never touches the others,
and deleting one is just removing its folder. Ask and Assessment combine the
indexes of the documents the user picked (see rag_pipeline.load_documents).

DATA_DIR defaults to the project folder. On Render, point it at a persistent
disk's mount path (for example /var/data) so libraries survive restarts and
redeploys.

When sign-in is off (local development without SUPABASE_URL), the library
lives in the project's vector_store/ folder.

Older versions kept a single index.faiss + metadata.pkl directly in the
user's folder. The first time that folder is used, those files are moved into
docs/<new id>/ so the user's existing document shows up in their library.
"""

import json
import os
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


BASE_DIR = Path(__file__).resolve().parent

# The shared store used when sign-in is off. Unchanged from earlier versions.
SHARED_INDEX_PATH = BASE_DIR / "vector_store" / "index.faiss"
SHARED_METADATA_PATH = BASE_DIR / "vector_store" / "metadata.pkl"

INDEX_FILENAME = "index.faiss"
METADATA_FILENAME = "metadata.pkl"
INFO_FILENAME = "info.json"
DOCS_DIRNAME = "docs"

# Moving old single-index files into the library must happen only once.
_MIGRATION_LOCK = threading.Lock()


def data_dir() -> Path:
    """Root folder for per-user data. Read on each call so tests can change it."""
    raw = os.getenv("DATA_DIR", "").strip()
    return Path(raw) if raw else BASE_DIR


def _safe_user_id(user_id: Any) -> str:
    """Supabase user ids are UUIDs. Reject anything else so it can't escape the folder."""
    try:
        return str(uuid.UUID(str(user_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Signed-in user has an invalid id.") from exc


def _safe_document_id(document_id: Any) -> str:
    """Document ids are uuid4 hex strings we create. Anything else is not ours."""
    try:
        return uuid.UUID(hex=str(document_id)).hex
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Unknown document id.") from exc


def store_paths(user: Optional[Dict[str, Any]]) -> Tuple[Path, Path]:
    """Return the (index_path, metadata_path) of the old single-index layout.

    Still used to find files to migrate into the library.
    """
    if not user:
        return SHARED_INDEX_PATH, SHARED_METADATA_PATH

    user_dir = data_dir() / "users" / _safe_user_id(user.get("id"))
    return user_dir / INDEX_FILENAME, user_dir / METADATA_FILENAME


def library_dir(user: Optional[Dict[str, Any]]) -> Path:
    """Folder holding this user's documents (docs/<id>/...)."""
    return store_paths(user)[0].parent


def _docs_dir(user: Optional[Dict[str, Any]]) -> Path:
    return library_dir(user) / DOCS_DIRNAME


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _write_info(doc_dir: Path, info: Dict[str, Any]) -> None:
    temp_path = doc_dir / (INFO_FILENAME + ".tmp")
    temp_path.write_text(json.dumps(info), encoding="utf-8")
    os.replace(temp_path, doc_dir / INFO_FILENAME)


def _migrate_single_index(user: Optional[Dict[str, Any]]) -> None:
    """Move an old-style index.faiss + metadata.pkl into the library as one document."""
    index_path, metadata_path = store_paths(user)
    if not (index_path.exists() and metadata_path.exists()):
        return

    with _MIGRATION_LOCK:
        if not (index_path.exists() and metadata_path.exists()):
            return

        name = "Uploaded document.pdf"
        chunks = None
        pages = None
        try:
            import pickle

            with open(metadata_path, "rb") as handle:
                metadata = pickle.load(handle)
            if metadata:
                name = str(metadata[0].get("document") or name)
                chunks = len(metadata)
                pages = len({item.get("page_number") for item in metadata})
        except Exception:
            pass

        document_id = uuid.uuid4().hex
        doc_dir = _docs_dir(user) / document_id
        doc_dir.mkdir(parents=True, exist_ok=True)
        uploaded_at = datetime.fromtimestamp(index_path.stat().st_mtime, timezone.utc)
        _write_info(
            doc_dir,
            {
                "id": document_id,
                "name": name,
                "pages": pages,
                "chunks": chunks,
                "uploaded_at": uploaded_at.isoformat(timespec="microseconds"),
            },
        )
        os.replace(metadata_path, doc_dir / METADATA_FILENAME)
        os.replace(index_path, doc_dir / INDEX_FILENAME)


def _read_info(doc_dir: Path) -> Optional[Dict[str, Any]]:
    """Return a document's info, or None if its folder is incomplete."""
    if not (doc_dir / INDEX_FILENAME).exists() or not (doc_dir / METADATA_FILENAME).exists():
        return None
    try:
        info = json.loads((doc_dir / INFO_FILENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        info = {}
    info["id"] = doc_dir.name
    info.setdefault("name", "Uploaded document.pdf")
    info.setdefault("pages", None)
    info.setdefault("chunks", None)
    info.setdefault("uploaded_at", None)
    return info


def list_documents(user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Every ready document in this user's library, oldest upload first."""
    _migrate_single_index(user)
    docs_dir = _docs_dir(user)
    if not docs_dir.is_dir():
        return []

    documents = []
    for doc_dir in docs_dir.iterdir():
        if not doc_dir.is_dir():
            continue
        try:
            _safe_document_id(doc_dir.name)
        except ValueError:
            continue
        info = _read_info(doc_dir)
        if info:
            documents.append(info)

    documents.sort(key=lambda item: (item.get("uploaded_at") or "", item["name"]))
    return documents


def has_store(user: Optional[Dict[str, Any]]) -> bool:
    """True when this user has at least one ready document."""
    return bool(list_documents(user))


def new_document(user: Optional[Dict[str, Any]]) -> Tuple[str, Path]:
    """Pick an id and final folder for a new upload.

    The caller builds the files in a sibling "<id>.partial" folder and renames
    it to this folder once processing succeeds.
    """
    _migrate_single_index(user)
    document_id = uuid.uuid4().hex
    return document_id, _docs_dir(user) / document_id


def write_document_info(doc_dir: Path, info: Dict[str, Any]) -> None:
    """Record a document's name, pages, chunks and upload time."""
    info = dict(info)
    info.setdefault("uploaded_at", _now_iso())
    _write_info(doc_dir, info)


def document_paths(user: Optional[Dict[str, Any]], document_id: str) -> Tuple[Path, Path]:
    """(index_path, metadata_path) of one document. ValueError if it isn't in the library."""
    doc_dir = _docs_dir(user) / _safe_document_id(document_id)
    if _read_info(doc_dir) is None:
        raise ValueError("Unknown document id.")
    return doc_dir / INDEX_FILENAME, doc_dir / METADATA_FILENAME


def delete_document(user: Optional[Dict[str, Any]], document_id: str) -> bool:
    """Remove one document's folder. Returns False if it wasn't there."""
    _migrate_single_index(user)
    try:
        doc_dir = _docs_dir(user) / _safe_document_id(document_id)
    except ValueError:
        return False
    if not doc_dir.is_dir():
        return False
    shutil.rmtree(doc_dir)
    return True


__all__ = [
    "data_dir",
    "store_paths",
    "library_dir",
    "list_documents",
    "has_store",
    "new_document",
    "write_document_info",
    "document_paths",
    "delete_document",
]
