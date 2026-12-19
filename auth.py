"""Supabase sign-in checks for the FastAPI backend.

The frontend signs users in with Supabase Auth and sends the session's access
token as `Authorization: Bearer <token>`. This module verifies that token and
returns the signed-in user.

Settings (environment variables on Render):
- SUPABASE_URL: the project URL, e.g. https://abcd1234.supabase.co.
  When it is unset, auth is off and every request is allowed, which keeps the
  current deployment working until the variables are added.
- SUPABASE_JWT_SECRET: only for projects still on the legacy shared JWT secret
  (HS256). Leave unset for projects using the newer asymmetric signing keys,
  which are checked against the project's public JWKS endpoint instead.
"""

import os
from functools import lru_cache
from typing import Any, Dict, Optional

import jwt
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


def verify_access_token(token: str) -> Dict[str, Any]:
    """Return the token's claims, or raise jwt.PyJWTError if it is not valid."""
    base_url = _supabase_url()
    issuer = f"{base_url}/auth/v1"
    legacy_secret = os.getenv("SUPABASE_JWT_SECRET", "").strip()

    if legacy_secret:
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
