"""Tests for citation numbers on answer sources.

Run with: python -m pytest test_citations.py
No network or Gemini calls.
"""

from types import SimpleNamespace

import llm


CHUNKS = [
    {"chunk_id": "c1", "document": "a.pdf", "page_number": 2, "text": "First passage.", "distance": 0.1},
    {"chunk_id": "c2", "document": "a.pdf", "page_number": 5, "text": "Second passage.", "distance": 0.2},
]


class FakeModels:
    def __init__(self):
        self.prompt = None

    def generate_content(self, model, contents, config=None):
        self.prompt = contents
        return SimpleNamespace(text="Second fact [2]. First fact [1].")


def test_sources_carry_the_source_number_used_in_the_prompt(monkeypatch):
    models = FakeModels()
    monkeypatch.setattr(llm, "get_gemini_client", lambda: SimpleNamespace(models=models))

    result = llm.generate_grounded_answer("q", CHUNKS, relevance_threshold=1.0)

    assert "SOURCE 1\nDocument: a.pdf\nPage: 2" in models.prompt
    assert "SOURCE 2\nDocument: a.pdf\nPage: 5" in models.prompt
    assert "[1]" in models.prompt  # the model is told how to cite
    assert [(s["citation"], s["page_number"], s["text"]) for s in result["sources"]] == [
        (1, 2, "First passage."),
        (2, 5, "Second passage."),
    ]


def test_not_found_answer_still_has_no_sources(monkeypatch):
    models = FakeModels()
    models.generate_content = lambda **kw: SimpleNamespace(text=llm.NO_ANSWER_RESPONSE)
    monkeypatch.setattr(llm, "get_gemini_client", lambda: SimpleNamespace(models=models))

    assert llm.generate_grounded_answer("q", CHUNKS, relevance_threshold=1.0)["sources"] == []
