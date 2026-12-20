"""Where each user's FAISS index and metadata live on disk.

When sign-in is on, every user gets their own folder:

    <DATA_DIR>/users/<supabase user id>/index.faiss
    <DATA_DIR>/users/<supabase user id>/metadata.pkl

DATA_DIR defaults to the project folder. On Render, point it at a persistent
disk's mount path (for example /var/data) so indexes survive restarts and
redeploys.

When sign-in is off (local development without SUPABASE_URL), the original
shared vector_store/ folder is used, exactly as before.
"""

import os
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


BASE_DIR = Path(__file__).resolve().parent

# The shared store used when sign-in is off. Unchanged from earlier versions.
SHARED_INDEX_PATH = BASE_DIR / "vector_store" / "index.faiss"
SHARED_METADATA_PATH = BASE_DIR / "vector_store" / "metadata.pkl"

INDEX_FILENAME = "index.faiss"
METADATA_FILENAME = "metadata.pkl"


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


def store_paths(user: Optional[Dict[str, Any]]) -> Tuple[Path, Path]:
    """Return (index_path, metadata_path) for this user, or the shared store if no user."""
    if not user:
        return SHARED_INDEX_PATH, SHARED_METADATA_PATH

    user_dir = data_dir() / "users" / _safe_user_id(user.get("id"))
    return user_dir / INDEX_FILENAME, user_dir / METADATA_FILENAME


def has_store(user: Optional[Dict[str, Any]]) -> bool:
    """True when this user has a saved index and metadata."""
    index_path, metadata_path = store_paths(user)
    return index_path.exists() and metadata_path.exists()


__all__ = ["data_dir", "store_paths", "has_store"]
