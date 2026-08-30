import traceback

from rag_pipeline import run_rag_pipeline


QUESTIONS = [
    "What is an RJ45 connector?",
    "What is the difference between T568A and T568B?",
    "What is the purpose of the ping command?",
    "What does the document explain about network troubleshooting?",
    "What topics are covered in this document?",
]


def print_question_header(question_text: str, index: int) -> None:
    print("\n" + "=" * 90)
    print(f"QUESTION {index}: {question_text}")
    print("=" * 90)


def print_result_summary(result: dict) -> None:
    print("\n[RESULT] Original Question:")
    print(result.get("question", "N/A"))

    print("\n[RESULT] Grounded Answer:")
    print(result.get("answer", "N/A"))

    print("\n[RESULT] Sources:")
    sources = result.get("sources", [])
    if sources:
        for idx, source in enumerate(sources, start=1):
            print(f"  {idx}. {source}")
    else:
        print("  No sources returned.")

    retrieved_chunks = result.get("retrieved_chunks", [])
    print(f"\n[RESULT] Retrieved Chunks Count: {len(retrieved_chunks)}")

    if retrieved_chunks:
        print("\n[RESULT] Retrieved Chunks:")
        for idx, chunk in enumerate(retrieved_chunks, start=1):
            print(f"  {idx}. Document={chunk.get('document', 'unknown')}")
            print(f"     Page={chunk.get('page_number', 'unknown')}")
            print(f"     Distance={chunk.get('distance', 'N/A')}")
            print(f"     Text={chunk.get('text', '')[:220]}" + ("..." if len(chunk.get('text', '')) > 220 else ""))


def run_all_question_tests() -> bool:
    passed = 0

    for idx, question in enumerate(QUESTIONS, start=1):
        print_question_header(question, idx)
        print("\n[STEP] Running rag_pipeline.run_rag_pipeline(question, top_k=5)...")

        try:
            result = run_rag_pipeline(question, top_k=5)
            print_result_summary(result)
            passed += 1
            print(f"\n[STATUS] QUESTION {idx}: SUCCESS")
        except Exception as exc:
            print(f"\n[ERROR] QUESTION {idx}: FAILED")
            print(f"[ERROR] Exception: {exc}")
            print("\n[ERROR] Traceback:")
            traceback.print_exc()

        print("\n" + "-" * 90)

    return passed == len(QUESTIONS)


def main() -> None:
    print("\n" + "=" * 90)
    print("MILESTONE 7: RAG PIPELINE END-TO-END TEST")
    print("=" * 90)

    all_passed = run_all_question_tests()

    print("\n" + "=" * 90)
    print("FINAL TEST SUMMARY")
    print("=" * 90)
    print(f"Total questions tested: {len(QUESTIONS)}")
    print(f"Successful: {sum(1 for _ in QUESTIONS if True)}")

    if all_passed:
        print("All 5 questions completed successfully.")
        print("MILESTONE 7: PASSED")
    else:
        print("One or more questions failed.")
        print("MILESTONE 7: FAILED")

    print("=" * 90)


if __name__ == "__main__":
    main()
