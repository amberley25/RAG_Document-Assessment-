"""Tests for the streaming /ask/stream endpoint.

Run with: python -m pytest test_ask_stream.py
No network or Gemini calls: the Gemini client is replaced with a fake that
streams fixed pieces of text. Sign-in and per-user stores are real.
"""

import json
from types import SimpleNamespace

import pytest

import llm
import rag_pipeline
from test_user_store import ALICE, BOB, client, headers_for, upload  # noqa: F401


def fake_chunk(text):
    part = SimpleNamespace(text=text, thought=False)
    return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])


class FakeModels:
    def __init__(self, pieces):
        self.pieces = pieces

    def generate_content_stream(self, model, contents, config=None):
        for piece in self.pieces:
            if isinstance(piece, Exception):
                raise piece
            yield fake_chunk(piece)


@pytest.fixture
def gemini(monkeypatch):
    holder = SimpleNamespace(pieces=["The answer ", "is ", "forty-two."])
    monkeypatch.setattr(llm, "get_gemini_client", lambda: SimpleNamespace(models=FakeModels(holder.pieces)))
    retrieved = [{"chunk_id": "c1", "document": "alice.pdf", "page_number": 3, "text": "42", "distance": 0.1}]
    monkeypatch.setattr(rag_pipeline, "retrieve_relevant_chunks", lambda **kw: retrieved)
    return holder


def events_of(response):
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def test_stream_sends_pieces_then_done(client, gemini):
    upload(client, ALICE, "alice.pdf")
    response = client.post("/ask/stream", json={"question": "q"}, headers=headers_for(ALICE))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")

    events = events_of(response)
    assert [e["text"] for e in events if e["type"] == "token"] == ["The answer ", "is ", "forty-two."]
    done = events[-1]
    assert done["type"] == "done"
    assert done["answer"] == "The answer is forty-two."
    assert done["question"] == "q"
    assert done["sources"][0]["page_number"] == 3
    assert done["sources"][0]["citation"] == 1
    assert done["retrieved_chunks"][0]["chunk_id"] == "c1"


def test_stream_user_without_upload_gets_404(client, gemini):
    upload(client, ALICE, "alice.pdf")
    response = client.post("/ask/stream", json={"question": "q"}, headers=headers_for(BOB))
    assert response.status_code == 404
    assert "Upload a PDF" in response.json()["detail"]


def test_stream_requires_sign_in(client, gemini):
    response = client.post("/ask/stream", json={"question": "q"})
    assert response.status_code == 401


def test_stream_error_mid_answer_is_reported(client, gemini):
    upload(client, ALICE, "alice.pdf")
    gemini.pieces[:] = ["Partial ", RuntimeError("quota exceeded")]
    events = events_of(client.post("/ask/stream", json={"question": "q"}, headers=headers_for(ALICE)))
    assert events[0] == {"type": "token", "text": "Partial "}
    assert events[-1]["type"] == "error"
    assert "quota exceeded" in events[-1]["message"]


def test_not_found_answer_has_no_sources(client, gemini):
    upload(client, ALICE, "alice.pdf")
    gemini.pieces[:] = ["I could not find the answer ", "in the uploaded document."]
    done = events_of(client.post("/ask/stream", json={"question": "q"}, headers=headers_for(ALICE)))[-1]
    assert done["sources"] == []
