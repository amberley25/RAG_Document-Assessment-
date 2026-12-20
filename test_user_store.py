"""Tests for per-user document indexes.

Run with: python -m pytest test_user_store.py
No network or Gemini calls: extraction and embeddings are replaced with stubs,
the FAISS index and files are real (written to a temp DATA_DIR).
"""

import time

import jwt
import pytest
from fastapi.testclient import TestClient

import main
import user_store
from vector_store import load_vector_store

SUPABASE_URL = "https://example-project.supabase.co"
SECRET = "test-legacy-secret-that-is-long-enough-32b"
ALICE = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
BOB = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"


def headers_for(user_id):
    token = jwt.encode(
        {
            "sub": user_id,
            "aud": "authenticated",
            "iss": f"{SUPABASE_URL}/auth/v1",
            "exp": int(time.time()) + 3600,
        },
        SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    # Fake PDF text and embeddings; the document name decides the vector so
    # each user's index is distinguishable.
    monkeypatch.setattr(main, "extract_text_from_pdf", lambda path: [{"page_number": 1, "text": "hello"}])

    def fake_embed(chunks):
        return [dict(c, embedding=[float(len(c["document"])), 1.0, 0.0]) for c in chunks]

    monkeypatch.setattr(main, "generate_embeddings_for_chunks", fake_embed)

    calls = []

    def fake_pipeline(question, top_k, index_path=None, metadata_path=None):
        _, metadata = load_vector_store(str(index_path), str(metadata_path))
        calls.append(index_path)
        return {"answer": metadata[0]["document"]}

    monkeypatch.setattr(main, "run_rag_pipeline", fake_pipeline)
    test_client = TestClient(main.app)
    test_client.pipeline_calls = calls
    return test_client


def upload(client, user_id, name):
    return client.post(
        "/upload",
        files={"file": (name, b"%PDF-1.4 fake", "application/pdf")},
        headers=headers_for(user_id),
    )


def test_each_user_gets_their_own_index(client, tmp_path):
    assert upload(client, ALICE, "alice.pdf").status_code == 200
    assert upload(client, BOB, "bob-report.pdf").status_code == 200

    assert (tmp_path / "users" / ALICE / "index.faiss").exists()
    assert (tmp_path / "users" / BOB / "metadata.pkl").exists()

    ask = lambda uid: client.post("/ask", json={"question": "q"}, headers=headers_for(uid)).json()
    assert ask(ALICE) == {"answer": "alice.pdf"}
    assert ask(BOB) == {"answer": "bob-report.pdf"}


def test_new_upload_replaces_only_that_users_index(client):
    upload(client, ALICE, "alice.pdf")
    upload(client, BOB, "bob.pdf")
    upload(client, ALICE, "alice-v2.pdf")

    ask = lambda uid: client.post("/ask", json={"question": "q"}, headers=headers_for(uid)).json()
    assert ask(ALICE) == {"answer": "alice-v2.pdf"}
    assert ask(BOB) == {"answer": "bob.pdf"}


def test_user_without_upload_gets_clear_404(client):
    upload(client, ALICE, "alice.pdf")
    for path, body in [
        ("/ask", {"question": "q"}),
        ("/assess", {"criteria": [{"criterion": "c", "question": "q"}]}),
    ]:
        response = client.post(path, json=body, headers=headers_for(BOB))
        assert response.status_code == 404, path
        assert "Upload a PDF" in response.json()["detail"]
    assert client.pipeline_calls == []


def test_non_uuid_user_id_cannot_escape_folder():
    with pytest.raises(ValueError):
        user_store.store_paths({"id": "../../etc"})


def test_upload_with_non_uuid_user_id_rejected(client):
    assert upload(client, "../escape", "x.pdf").status_code == 401


def test_auth_off_uses_shared_store(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    assert user_store.store_paths(None) == (main.INDEX_PATH, main.METADATA_PATH)
    assert main.INDEX_PATH == user_store.BASE_DIR / "vector_store" / "index.faiss"
