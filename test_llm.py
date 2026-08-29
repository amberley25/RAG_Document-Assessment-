import os

from vector_store import load_vector_store
from retriever import retrieve_relevant_chunks
from llm import (
    NO_ANSWER_RESPONSE,
    RELEVANCE_THRESHOLD,
    generate_grounded_answer,
)


def print_question_display(question: str, results, answer_result):
    print("\n" + "=" * 80)
    print("QUESTION:")
    print(question)
    print("\nRETRIEVED CHUNKS:")
    for result in results:
        print(f"- Chunk ID: {result['chunk_id']} | Page: {result['page_number']} | Distance: {result['distance']:.4f}")
    print("\nANSWER:")
    print(answer_result["answer"])
    print("\nSOURCES:")
    if not answer_result["sources"]:
        print("- None")
    else:
        for source in answer_result["sources"]:
            print(f"- {source['document']}, Page {source['page_number']}")
    print("=" * 80)


def validate_answerable_question(question: str, expected_keywords):
    index, metadata = load_vector_store("vector_store/index.faiss", "vector_store/metadata.pkl")
    retrieval_results = retrieve_relevant_chunks(question, index, metadata, top_k=5)

    relevant_results = [r for r in retrieval_results if float(r["distance"]) <= RELEVANCE_THRESHOLD]
    assert relevant_results, (
        f"No relevant chunks passed the threshold for question: {question}. "
        f"Threshold={RELEVANCE_THRESHOLD}. Raw distances={[(r['chunk_id'], r['distance']) for r in retrieval_results]}"
    )

    answer_result = generate_grounded_answer(question, retrieval_results, relevance_threshold=RELEVANCE_THRESHOLD)
    print_question_display(question, retrieval_results, answer_result)

    assert answer_result["answer"], "Answer should not be empty"
    assert answer_result["answer"] != NO_ANSWER_RESPONSE, "Answerable question unexpectedly returned no-answer response"
    assert answer_result["sources"], "Answerable question must include source metadata"

    normalized_answer = answer_result["answer"].lower()
    assert any(keyword.lower() in normalized_answer for keyword in expected_keywords), (
        f"Answer does not contain expected keyword(s) {expected_keywords}. Actual answer: {answer_result['answer']}"
    )

    seen_chunk_ids = set()
    for source in answer_result["sources"]:
        assert source["document"] == "sample.pdf", f"Unexpected document: {source['document']}"
        assert isinstance(source["page_number"], int), "Page number metadata missing/invalid"
        assert source["chunk_id"] not in seen_chunk_ids, "Duplicate source entry found"
        seen_chunk_ids.add(source["chunk_id"])

    assert answer_result["retrieval_results"], "Retrieval results should be retained for debugging"
    return answer_result


def validate_unanswerable_question():
    question = "Who is the president of the United States?"
    index, metadata = load_vector_store("vector_store/index.faiss", "vector_store/metadata.pkl")
    retrieval_results = retrieve_relevant_chunks(question, index, metadata, top_k=5)
    answer_result = generate_grounded_answer(question, retrieval_results, relevance_threshold=RELEVANCE_THRESHOLD)
    print_question_display(question, retrieval_results, answer_result)

    assert answer_result["answer"] == NO_ANSWER_RESPONSE or answer_result["answer"].startswith("I could not find the answer"), (
        f"Unanswerable question should return no-answer response; got: {answer_result['answer']}"
    )
    assert answer_result["sources"] == [], "No-answer response should not include sources"
    assert answer_result["retrieval_results"], "Raw retrieval results should remain available for debugging"


def main():
    print("\n" + "=" * 80)
    print("MILESTONE 6: GROUNDED ANSWER GENERATION TEST")
    print("=" * 80)

    validate_answerable_question("What is the syntax of the netsh command?", ["netsh", "syntax"])
    validate_answerable_question("What does the getmac command display?", ["getmac", "mac", "address"])
    validate_unanswerable_question()

    print("\n" + "=" * 80)
    print("MILESTONE 6: TEST PASSED")
    print("=" * 80)


if __name__ == "__main__":
    main()
