import traceback

from document_assessor import assess_document


CRITERIA = [
    {
        "criterion": "RJ45 connector information",
        "question": "What is an RJ45 connector?"
    },
    {
        "criterion": "RJ45 contacts and structure",
        "question": "How many contacts does an RJ45 connector have and what is its structure?"
    },
    {
        "criterion": "Network connectivity testing",
        "question": "What is the purpose of the ping command?"
    },
    {
        "criterion": "Cable wiring standards",
        "question": "What is the difference between T568A and T568B?"
    },
    {
        "criterion": "Non-existent topic test",
        "question": "What does the document explain about cloud computing and Kubernetes?"
    }
]


def print_individual_result(index: int, result: dict) -> None:
    print("\n" + "=" * 100)
    print(f"RESULT {index}")
    print("=" * 100)
    print(f"Criterion: {result.get('criterion', 'N/A')}")
    print(f"Question: {result.get('question', 'N/A')}")
    print(f"Status: {result.get('status', 'N/A')}")
    print("Answer:")
    print(result.get('answer', 'N/A'))

    print("\nEvidence / Retrieved Chunks:")
    evidence = result.get('evidence', []) or []
    if evidence:
        for i, chunk in enumerate(evidence, start=1):
            print(f"  {i}. Document={chunk.get('document', 'unknown')}")
            print(f"     Page={chunk.get('page_number', 'unknown')}")
            print(f"     Distance={chunk.get('distance', 'N/A')}")
            print(f"     Text={chunk.get('text', '')[:220]}" + ("..." if len(chunk.get('text', '')) > 220 else ""))
    else:
        print("  No evidence returned.")

    print("\nSources:")
    sources = result.get('sources', []) or []
    if sources:
        for i, source in enumerate(sources, start=1):
            print(f"  {i}. {source}")
    else:
        print("  No sources returned.")

    if result.get('error'):
        print("\nError:")
        print(result.get('error'))


def validate_report(report: dict) -> bool:
    required_top_level_keys = {
        "total_criteria",
        "found",
        "partially_found",
        "not_found",
        "errors",
        "assessment_results",
    }

    if set(report.keys()) != required_top_level_keys:
        print(f"[ERROR] Report keys mismatch: {set(report.keys())}")
        return False

    total_criteria = report.get("total_criteria")
    results = report.get("assessment_results")

    if not isinstance(total_criteria, int):
        print("[ERROR] total_criteria is not an integer.")
        return False

    if not isinstance(results, list):
        print("[ERROR] assessment_results is not a list.")
        return False

    if total_criteria != len(results):
        print(f"[ERROR] total_criteria ({total_criteria}) does not match number of results ({len(results)}).")
        return False

    valid_statuses = {"FOUND", "PARTIALLY_FOUND", "NOT_FOUND", "ERROR"}
    for idx, item in enumerate(results, start=1):
        if not isinstance(item, dict):
            print(f"[ERROR] Result {idx} is not a dictionary.")
            return False

        status = item.get("status")
        if status not in valid_statuses:
            print(f"[ERROR] Result {idx} has invalid status: {status}")
            return False

        if "criterion" not in item or "question" not in item:
            print(f"[ERROR] Result {idx} is missing criterion/question fields.")
            return False

    summary_counts = {
        "FOUND": 0,
        "PARTIALLY_FOUND": 0,
        "NOT_FOUND": 0,
        "ERROR": 0,
    }

    for item in results:
        summary_counts[item.get("status")] = summary_counts.get(item.get("status"), 0) + 1

    if (
        summary_counts["FOUND"] != report.get("found")
        or summary_counts["PARTIALLY_FOUND"] != report.get("partially_found")
        or summary_counts["NOT_FOUND"] != report.get("not_found")
        or summary_counts["ERROR"] != report.get("errors")
    ):
        print("[ERROR] Summary counts do not match the actual result statuses.")
        print(summary_counts)
        print(report)
        return False

    return True


def main() -> None:
    print("\n" + "=" * 120)
    print("MILESTONE 8: DOCUMENT ASSESSMENT LAYER TEST")
    print("=" * 120)

    try:
        report = assess_document(CRITERIA, top_k=5)

        print("\n" + "=" * 120)
        print("ASSESSMENT REPORT")
        print("=" * 120)

        for idx, item in enumerate(report.get("assessment_results", []), start=1):
            print_individual_result(idx, item)

        print("\n" + "=" * 120)
        print("SUMMARY")
        print("=" * 120)
        print(f"Total criteria: {report.get('total_criteria', 0)}")
        print(f"FOUND count: {report.get('found', 0)}")
        print(f"PARTIALLY_FOUND count: {report.get('partially_found', 0)}")
        print(f"NOT_FOUND count: {report.get('not_found', 0)}")
        print(f"ERROR count: {report.get('errors', 0)}")
        print("=" * 120)

        valid = validate_report(report)

        if valid and report.get("total_criteria") == len(report.get("assessment_results", [])):
            print("\nMILESTONE 8: PASSED [OK]")
        else:
            print("\nMILESTONE 8: FAILED")

    except Exception as exc:
        print("\n[ERROR] The assessment module failed during execution.")
        print(str(exc))
        traceback.print_exc()
        print("\nMILESTONE 8: FAILED")


if __name__ == "__main__":
    main()
