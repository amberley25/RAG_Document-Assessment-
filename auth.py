"""Supabase sign-in checks for the FastAPI backend.

The frontend signs users in with Supabase Auth and sends the session's access
token as `Authorization: Bearer <token>`. This module verifies that token and
returns the signed-in user.

Settings (environment variables on Render):
- SUPABASE_URL: the project URL, e.g. https://abcd1234.supabase.co.
  When it is unset, auth is off and every request is allowed, which keeps the
  current deployment working until the variables are added.
- SUPABASE_PUBLISHABLE_KEY: the project's publishable (anon) key. Needed only
  when the project still signs tokens with the legacy shared secret (HS256) and
  SUPABASE_JWT_SECRET is not set: such tokens are then checked by asking
  Supabase who they belong to.
- SUPABASE_JWT_SECRET: optional, legacy HS256 projects only. Lets the backend
  check those tokens itself, with no call to Supabase.

Tokens signed with the newer asymmetric keys (ES256/RS256) are checked against
the project's public JWKS endpoint, which needs only SUPABASE_URL.
"""

import hashlib
import os
import threading
import time
from functools import lru_cache
from typing import Any, Dict, Optional

import jwt
import requests
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer(auto_error=False)

# Supabase issues user tokens with this audience.
_AUDIENCE = "authenticated"


def _supabase_url() -> str:
    return os.getenv("SUPABASE_URL", "").strip().rstrip("/")


def auth_enabled() -> bool:
    return bool(_supabase_url())


@lru_cache(maxsize=1)
def _jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    # Caches the public keys so most requests make no network call.
    return jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)


# Results of asking Supabase about legacy HS256 tokens, keyed by a hash of the
# token, so a page that makes several calls asks Supabase only once a minute.
_REMOTE_CACHE_SECONDS = 60
_remote_cache: Dict[str, Any] = {}
_remote_cache_lock = threading.Lock()


def _verify_with_supabase(token: str, issuer: str) -> Dict[str, Any]:
    """Ask Supabase's /auth/v1/user endpoint whether the token is valid."""
    key = hashlib.sha256(token.encode()).hexdigest()
    now = time.monotonic()
    with _remote_cache_lock:
        cached = _remote_cache.get(key)
        if cached and cached[0] > now:
            return cached[1]

    api_key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not api_key:
        raise jwt.InvalidTokenError(
            "HS256 token, but neither SUPABASE_PUBLISHABLE_KEY nor SUPABASE_JWT_SECRET is set."
        )

    try:
        response = requests.get(
            f"{issuer}/user",
            headers={"apikey": api_key, "Authorization": f"Bearer {token}"},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise jwt.InvalidTokenError(f"Could not reach Supabase: {exc}") from exc
    if response.status_code != 200:
        raise jwt.InvalidTokenError("Supabase rejected the token.")

    user = response.json()
    claims = {
        "sub": user.get("id"),
        "email": user.get("email"),
        "user_metadata": user.get("user_metadata") or {},
    }
    # Never cache past the token's own expiry.
    unverified = jwt.decode(token, options={"verify_signature": False})
    expires_in = max(0.0, float(unverified.get("exp", 0)) - time.time())
    with _remote_cache_lock:
        if len(_remote_cache) > 1000:
            _remote_cache.clear()
        _remote_cache[key] = (now + min(_REMOTE_CACHE_SECONDS, expires_in), claims)
    return claims


def verify_access_token(token: str) -> Dict[str, Any]:
    """Return the token's claims, or raise jwt.PyJWTError if it is not valid."""
    base_url = _supabase_url()
    issuer = f"{base_url}/auth/v1"
    legacy_secret = os.getenv("SUPABASE_JWT_SECRET", "").strip()
    algorithm = jwt.get_unverified_header(token).get("alg")

    if algorithm == "HS256" and not legacy_secret:
        return _verify_with_supabase(token, issuer)

    if algorithm == "HS256":
        return jwt.decode(
            token,
            legacy_secret,
            algorithms=["HS256"],
            audience=_AUDIENCE,
            issuer=issuer,
        )

    signing_key = _jwks_client(f"{issuer}/.well-known/jwks.json").get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["ES256", "RS256"],
        audience=_AUDIENCE,
        issuer=issuer,
    )


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"success": False, "status": "error", "message": message},
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> Optional[Dict[str, Any]]:
    """FastAPI dependency: the signed-in user, or None when auth is off."""
    if not auth_enabled():
        return None

    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise _unauthorized("Please sign in to use this feature.")

    try:
        claims = verify_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Your session has expired. Please sign in again.")
    except jwt.PyJWTError:
        raise _unauthorized("Invalid sign-in token. Please sign in again.")

    return {
        "id": claims.get("sub"),
        "email": claims.get("email"),
        "name": (claims.get("user_metadata") or {}).get("full_name"),
    }
