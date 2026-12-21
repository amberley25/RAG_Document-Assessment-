"""Tests for Supabase token checks on the protected endpoints.

Run with: python -m pytest test_auth.py
No network or Gemini calls: the RAG pipeline is replaced with a stub.
"""

import time
from unittest import mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

import auth
import main

SUPABASE_URL = "https://example-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
SECRET = "test-legacy-secret-that-is-long-enough-32b"


def make_token(key=SECRET, algorithm="HS256", **overrides):
    claims = {
        "sub": "11111111-1111-4111-8111-111111111111",
        "email": "amber@example.com",
        "aud": "authenticated",
        "iss": ISSUER,
        "exp": int(time.time()) + 3600,
        "user_metadata": {"full_name": "Test User"},
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": "k1"})


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "run_rag_pipeline", lambda question, top_k, **paths: {"answer": "stub"})
    # These tests are about sign-in only; per-user storage is covered in test_user_store.py.
    monkeypatch.setattr(main, "_selected_stores", lambda user, document_ids: [])
    return TestClient(main.app)


def test_auth_off_when_supabase_url_unset(client, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    assert client.post("/ask", json={"question": "hi"}).status_code == 200
    assert client.get("/health").json()["auth_enabled"] is False


@pytest.fixture
def legacy_auth(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)


def test_missing_token_rejected(client, legacy_auth):
    for method, path, kwargs in [
        ("post", "/ask", {"json": {"question": "hi"}}),
        ("post", "/assess", {"json": {"criteria": [{"criterion": "c", "question": "q"}]}}),
        ("post", "/upload", {"files": {"file": ("a.pdf", b"%PDF", "application/pdf")}}),
        ("get", "/me", {}),
    ]:
        response = getattr(client, method)(path, **kwargs)
        assert response.status_code == 401, path


def test_valid_token_allowed(client, legacy_auth):
    headers = {"Authorization": f"Bearer {make_token()}"}
    assert client.post("/ask", json={"question": "hi"}, headers=headers).json() == {"answer": "stub"}
    me = client.get("/me", headers=headers).json()
    assert me["user"] == {"id": "11111111-1111-4111-8111-111111111111", "email": "amber@example.com", "name": "Test User"}


@pytest.mark.parametrize(
    "token",
    [
        make_token(key="wrong-secret-that-is-long-enough-32b!"),
        make_token(exp=int(time.time()) - 10),
        make_token(aud="anon"),
        make_token(iss="https://other.supabase.co/auth/v1"),
        "not-a-jwt",
    ],
)
def test_bad_tokens_rejected(client, legacy_auth, token):
    response = client.post("/ask", json={"question": "hi"}, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_health_stays_public(client, legacy_auth):
    assert client.get("/health").json()["auth_enabled"] is True


def test_asymmetric_signing_keys(client, monkeypatch):
    """Newer Supabase projects sign with ES256 keys published at the JWKS URL."""
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    private_key = ec.generate_private_key(ec.SECP256R1())
    other_key = ec.generate_private_key(ec.SECP256R1())

    fake_client = mock.Mock()
    fake_client.get_signing_key_from_jwt.return_value = mock.Mock(key=private_key.public_key())
    with mock.patch.object(auth, "_jwks_client", return_value=fake_client) as jwks:
        good = make_token(key=private_key, algorithm="ES256")
        response = client.post("/ask", json={"question": "hi"}, headers={"Authorization": f"Bearer {good}"})
        assert response.status_code == 200
        jwks.assert_called_with(f"{ISSUER}/.well-known/jwks.json")

        forged = make_token(key=other_key, algorithm="ES256")
        response = client.post("/ask", json={"question": "hi"}, headers={"Authorization": f"Bearer {forged}"})
        assert response.status_code == 401


def test_legacy_token_checked_with_supabase_when_no_secret(client, monkeypatch):
    """HS256 projects without SUPABASE_JWT_SECRET: the backend asks Supabase /auth/v1/user."""
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    auth._remote_cache.clear()

    ok = mock.Mock(status_code=200)
    ok.json.return_value = {"id": "22222222-2222-4222-8222-222222222222", "email": "x@example.com", "user_metadata": {"full_name": "X"}}
    token = make_token(key="whatever-secret-supabase-holds-32bytes")
    with mock.patch.object(auth.requests, "get", return_value=ok) as get:
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/me", headers=headers).json()["user"]["id"] == "22222222-2222-4222-8222-222222222222"
        assert client.post("/ask", json={"question": "hi"}, headers=headers).status_code == 200
        assert get.call_count == 1  # second call served from the cache
        assert get.call_args.args[0] == f"{ISSUER}/user"
        assert get.call_args.kwargs["headers"]["apikey"] == "sb_publishable_test"

    auth._remote_cache.clear()
    with mock.patch.object(auth.requests, "get", return_value=mock.Mock(status_code=401)):
        response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
