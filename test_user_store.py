"""Tests for per-user document libraries (several PDFs per user).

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
    monkeypatch.setattr(main, "extract_text_from_pdf", lambda path, **_: [{"page_number": 1, "text": "hello"}])

    def fake_embed(chunks):
        return [dict(c, embedding=[float(len(c["document"])), 1.0, 0.0]) for c in chunks]

    monkeypatch.setattr(main, "generate_embeddings_for_chunks", fake_embed)

    calls = []

    def fake_pipeline(question, top_k, stores=None, **_):
        # Answer with the names of the documents that were searched.
        names = []
        for index_path, metadata_path in stores:
            _, metadata = load_vector_store(str(index_path), str(metadata_path))
            names.append(metadata[0]["document"])
        calls.append(stores)
        return {"answer": ",".join(names)}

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


def library(client, user_id):
    return client.get("/documents", headers=headers_for(user_id)).json()["documents"]


def ask(client, user_id, document_ids=None):
    body = {"question": "q"}
    if document_ids is not None:
        body["document_ids"] = document_ids
    return client.post("/ask", json=body, headers=headers_for(user_id))


def test_each_user_gets_their_own_library(client, tmp_path):
    assert upload(client, ALICE, "alice.pdf").status_code == 200
    assert upload(client, BOB, "bob-report.pdf").status_code == 200

    assert [d["name"] for d in library(client, ALICE)] == ["alice.pdf"]
    assert [d["name"] for d in library(client, BOB)] == ["bob-report.pdf"]
    alice_doc = library(client, ALICE)[0]["id"]
    assert (tmp_path / "users" / ALICE / "docs" / alice_doc / "index.faiss").exists()

    assert ask(client, ALICE).json() == {"answer": "alice.pdf"}
    assert ask(client, BOB).json() == {"answer": "bob-report.pdf"}


def test_uploads_add_documents_instead_of_replacing(client):
    first = upload(client, ALICE, "alice.pdf").json()
    second = upload(client, ALICE, "alice-v2.pdf").json()
    upload(client, BOB, "bob.pdf")

    docs = library(client, ALICE)
    assert [d["id"] for d in docs] == [first["document_id"], second["document_id"]]
    assert docs[0]["pages"] == 1 and docs[0]["chunks"] == 1 and docs[0]["uploaded_at"]

    # No document_ids: all of Alice's documents, none of Bob's.
    assert ask(client, ALICE).json() == {"answer": "alice.pdf,alice-v2.pdf"}
    # Only the ones she picked.
    assert ask(client, ALICE, [second["document_id"]]).json() == {"answer": "alice-v2.pdf"}


def test_cannot_search_or_delete_someone_elses_document(client):
    bob_doc = upload(client, BOB, "bob.pdf").json()["document_id"]
    upload(client, ALICE, "alice.pdf")

    assert ask(client, ALICE, [bob_doc]).status_code == 404
    assert client.delete(f"/documents/{bob_doc}", headers=headers_for(ALICE)).status_code == 404
    assert [d["name"] for d in library(client, BOB)] == ["bob.pdf"]


def test_delete_removes_only_that_document(client, tmp_path):
    keep = upload(client, ALICE, "keep.pdf").json()["document_id"]
    drop = upload(client, ALICE, "drop.pdf").json()["document_id"]

    response = client.delete(f"/documents/{drop}", headers=headers_for(ALICE))
    assert response.status_code == 200
    assert [d["id"] for d in response.json()["documents"]] == [keep]
    assert not (tmp_path / "users" / ALICE / "docs" / drop).exists()
    assert ask(client, ALICE).json() == {"answer": "keep.pdf"}
    assert client.delete(f"/documents/{drop}", headers=headers_for(ALICE)).status_code == 404
    assert client.delete("/documents/..%2F..", headers=headers_for(ALICE)).status_code == 404


def test_assess_uses_chosen_documents(client, monkeypatch):
    seen = {}

    def fake_assess(criteria, top_k, stores=None, **_):
        seen["stores"] = stores
        return {"assessment_results": []}

    monkeypatch.setattr(main, "assess_document", fake_assess)
    a = upload(client, ALICE, "a.pdf").json()["document_id"]
    upload(client, ALICE, "b.pdf")
    body = {"criteria": [{"criterion": "c", "question": "q"}], "document_ids": [a]}
    assert client.post("/assess", json=body, headers=headers_for(ALICE)).status_code == 200
    assert len(seen["stores"]) == 1 and a in str(seen["stores"][0][0])


def test_failed_upload_leaves_library_unchanged(client, monkeypatch, tmp_path):
    upload(client, ALICE, "good.pdf")
    monkeypatch.setattr(main, "extract_text_from_pdf", lambda path, **_: [{"page_number": 1, "text": "  "}])
    assert upload(client, ALICE, "empty.pdf").status_code == 400
    assert [d["name"] for d in library(client, ALICE)] == ["good.pdf"]
    leftovers = [p.name for p in (tmp_path / "users" / ALICE / "docs").iterdir() if p.name.endswith(".partial")]
    assert leftovers == []


def test_library_limit(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_DOCUMENTS", 2)
    upload(client, ALICE, "1.pdf")
    upload(client, ALICE, "2.pdf")
    response = upload(client, ALICE, "3.pdf")
    assert response.status_code == 409
    assert "Delete one" in response.json()["detail"]["message"]


def test_old_single_index_becomes_a_library_document(client, tmp_path):
    # Layout used before libraries: users/<id>/index.faiss + metadata.pkl.
    from vector_store import create_faiss_index, save_vector_store

    index, metadata = create_faiss_index(
        [{"chunk_id": "c", "document": "old.pdf", "page_number": 2, "chunk_index": 0,
          "text": "t", "embedding": [1.0, 2.0, 3.0]}]
    )
    user_dir = tmp_path / "users" / ALICE
    user_dir.mkdir(parents=True)
    save_vector_store(index, metadata, str(user_dir / "index.faiss"), str(user_dir / "metadata.pkl"))

    docs = library(client, ALICE)
    assert [(d["name"], d["pages"], d["chunks"]) for d in docs] == [("old.pdf", 1, 1)]
    assert not (user_dir / "index.faiss").exists()
    assert ask(client, ALICE).json() == {"answer": "old.pdf"}
    upload(client, ALICE, "new.pdf")
    assert [d["name"] for d in library(client, ALICE)] == ["old.pdf", "new.pdf"]


def test_user_without_upload_gets_clear_404(client):
    upload(client, ALICE, "alice.pdf")
    assert library(client, BOB) == []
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


def test_combined_search_ranks_chunks_across_documents(tmp_path):
    """Real FAISS: two documents' indexes are joined, and the closest chunk wins."""
    import rag_pipeline
    from vector_store import create_faiss_index, save_vector_store

    stores = []
    for name, vector in [("a.pdf", [0.0, 0.0, 1.0]), ("b.pdf", [1.0, 0.0, 0.0])]:
        index, metadata = create_faiss_index(
            [{"chunk_id": name, "document": name, "page_number": 4, "chunk_index": 0,
              "text": name, "embedding": vector}]
        )
        paths = (tmp_path / f"{name}.faiss", tmp_path / f"{name}.pkl")
        save_vector_store(index, metadata, str(paths[0]), str(paths[1]))
        stores.append(paths)

    index, metadata = rag_pipeline._combine_stores(stores)
    assert index.ntotal == 2
    assert [m["document"] for m in metadata] == ["a.pdf", "b.pdf"]
    import numpy as np
    _, ids = index.search(np.array([[0.9, 0.0, 0.1]], dtype=np.float32), 1)
    assert metadata[ids[0][0]]["document"] == "b.pdf"
