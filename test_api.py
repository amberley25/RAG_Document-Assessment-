import sys

import requests


BASE_URL = "http://127.0.0.1:8000"


def print_section(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def check_response_status(resp: requests.Response, expected_status: int, label: str) -> bool:
    if resp.status_code != expected_status:
        print(f"[FAIL] {label}: expected {expected_status}, got {resp.status_code}")
        print(resp.text)
        return False
    print(f"[PASS] {label}: HTTP {resp.status_code}")
    return True


def test_root() -> bool:
    print_section("TEST 1: GET /")
    try:
        response = requests.get(f"{BASE_URL}/", timeout=30)
        ok = check_response_status(response, 200, "GET /")
        if ok:
            print("JSON:")
            print(response.json())
        return ok
    except requests.exceptions.RequestException as exc:
        print(f"[ERROR] Could not connect to API: {exc}")
        print("Make sure the FastAPI server is running at http://127.0.0.1:8000")
        return False


def test_health() -> bool:
    print_section("TEST 2: GET /health")
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=30)
        ok = check_response_status(response, 200, "GET /health")
        if ok:
            data = response.json()
            print("JSON:")
            print(data)
            if data.get("status") != "healthy":
                print("[FAIL] Health status is not 'healthy'.")
                return False
            print("[PASS] Health JSON contains status='healthy'")
        return ok
    except requests.exceptions.RequestException as exc:
        print(f"[ERROR] Could not connect to API: {exc}")
        print("Make sure the FastAPI server is running at http://127.0.0.1:8000")
        return False


def test_ask() -> bool:
    print_section("TEST 3: POST /ask")
    payload = {
        "question": "What is an RJ45 connector?",
        "top_k": 5,
    }

    try:
        response = requests.post(f"{BASE_URL}/ask", json=payload, timeout=60)
        ok = check_response_status(response, 200, "POST /ask")
        if not ok:
            print(response.text)
            return False

        data = response.json()
        print("Response JSON:")
        print(data)

        if "question" not in data:
            print("[FAIL] Response missing 'question'.")
            return False

        if not data.get("answer"):
            print("[FAIL] Response answer is empty.")
            return False

        if "sources" not in data:
            print("[FAIL] Response missing 'sources'.")
            return False

        if "retrieved_chunks" not in data:
            print("[FAIL] Response missing 'retrieved_chunks'.")
            return False

        print("[PASS] /ask response includes question, answer, sources, and retrieved chunks.")
        print("Generated Answer:")
        print(data.get("answer"))
        print("\nSources:")
        print(data.get("sources"))
        return True
    except requests.exceptions.RequestException as exc:
        print(f"[ERROR] Could not connect to API: {exc}")
        print("Make sure the FastAPI server is running at http://127.0.0.1:8000")
        return False


def test_assess() -> bool:
    print_section("TEST 4: POST /assess")
    payload = {
        "criteria": [
            {
                "criterion": "RJ45 connector information",
                "question": "What is an RJ45 connector?"
            },
            {
                "criterion": "Network connectivity testing",
                "question": "What is the purpose of the ping command?"
            },
            {
                "criterion": "Non-existent topic",
                "question": "What does the document explain about Kubernetes?"
            }
        ],
        "top_k": 5,
    }

    try:
        response = requests.post(f"{BASE_URL}/assess", json=payload, timeout=60)
        ok = check_response_status(response, 200, "POST /assess")
        if not ok:
            print(response.text)
            return False

        data = response.json()
        print("Response JSON:")
        print(data)

        if "assessment_results" not in data:
            print("[FAIL] Response missing 'assessment_results'.")
            return False

        results = data.get("assessment_results", [])
        if len(results) != len(payload["criteria"]):
            print(f"[FAIL] Expected {len(payload['criteria'])} results, got {len(results)}.")
            return False

        for index, item in enumerate(results, start=1):
            if "status" not in item:
                print(f"[FAIL] Result {index} missing 'status'.")
                return False
            print(f"[PASS] Result {index} status: {item.get('status')}")

        required_summary_keys = {"total_criteria", "found", "partially_found", "not_found", "errors"}
        missing = required_summary_keys - set(data.keys())
        if missing:
            print(f"[FAIL] Missing summary keys: {missing}")
            return False

        print("[PASS] /assess response contains assessment results and summary counts.")
        return True
    except requests.exceptions.RequestException as exc:
        print(f"[ERROR] Could not connect to API: {exc}")
        print("Make sure the FastAPI server is running at http://127.0.0.1:8000")
        return False


def test_invalid_ask() -> bool:
    print_section("TEST 5: POST /ask with empty question")
    payload = {
        "question": "",
        "top_k": 5,
    }

    try:
        response = requests.post(f"{BASE_URL}/ask", json=payload, timeout=30)
        if response.status_code >= 400:
            print(f"[PASS] Empty question returned client error: HTTP {response.status_code}")
            print(response.text)
            return True

        print(f"[FAIL] Empty question should return a client error, but got HTTP {response.status_code}")
        print(response.text)
        return False
    except requests.exceptions.RequestException as exc:
        print(f"[ERROR] Could not connect to API: {exc}")
        print("Make sure the FastAPI server is running at http://127.0.0.1:8000")
        return False


def main() -> None:
    print("\n" + "=" * 120)
    print("MILESTONE 9: FASTAPI BACKEND API TEST")
    print("=" * 120)

    tests = [
        test_root,
        test_health,
        test_ask,
        test_assess,
        test_invalid_ask,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            result = test()
            if result:
                passed += 1
            else:
                failed += 1
        except Exception as exc:
            print(f"[ERROR] Unhandled exception in {test.__name__}: {exc}")
            failed += 1

    print("\n" + "=" * 120)
    print("FINAL API TEST SUMMARY")
    print("=" * 120)
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print("=" * 120)

    if failed == 0:
        print("MILESTONE 9: PASSED [OK]")
    else:
        print("MILESTONE 9: FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()
