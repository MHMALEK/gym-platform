"""Access-token verification for Supabase Auth.

Supabase signs user access tokens with the project's asymmetric signing keys
(ES256/RS256), published at ``<SUPABASE_URL>/auth/v1/.well-known/jwks.json``.
Projects still on the legacy shared secret sign with HS256; set
``SUPABASE_JWT_SECRET`` for those.
"""

from __future__ import annotations

import logging
from functools import lru_cache

import jwt
from jwt import PyJWKClient

from app.core.config import settings

logger = logging.getLogger(__name__)

_ASYMMETRIC_ALGS = ["ES256", "RS256", "EdDSA"]
_JWKS_CACHE_SECONDS = 600


def _issuer() -> str:
    return f"{settings.supabase_url.rstrip('/')}/auth/v1"


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_jwk_set=True, lifespan=_JWKS_CACHE_SECONDS, timeout=5)


def _decode(token: str) -> dict:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as e:
        raise ValueError("Malformed token") from e

    alg = header.get("alg")
    options = {"require": ["exp", "sub", "aud", "iss"]}
    common = {"audience": settings.supabase_jwt_audience, "issuer": _issuer(), "options": options}

    if alg == "HS256":
        if not settings.supabase_jwt_secret:
            raise ValueError("HS256 tokens are not accepted (SUPABASE_JWT_SECRET not set)")
        return jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"], **common)

    if alg not in _ASYMMETRIC_ALGS:
        raise ValueError(f"Unsupported token algorithm: {alg}")
    if not settings.supabase_url:
        raise ValueError("SUPABASE_URL is not configured")
    try:
        signing_key = _jwks_client(f"{_issuer()}/.well-known/jwks.json").get_signing_key_from_jwt(token)
    except jwt.PyJWKClientError as e:
        raise ValueError(f"Could not resolve signing key: {e}") from e
    return jwt.decode(token, signing_key.key, algorithms=[alg], **common)


def verify_access_token(token: str) -> dict:
    """Return ``{"uid", "email", "name"}`` for a valid access token, else raise ValueError."""
    if settings.dev_bypass_auth:
        if token == "dev-client":
            return {
                "uid": settings.dev_client_uid,
                "email": settings.dev_client_email,
                "name": settings.dev_client_name,
            }
        return {
            "uid": settings.dev_coach_uid,
            "email": settings.dev_coach_email,
            "name": settings.dev_coach_name,
        }

    try:
        claims = _decode(token)
    except jwt.ExpiredSignatureError as e:
        raise ValueError("Token expired") from e
    except jwt.PyJWTError as e:
        raise ValueError(f"Invalid token: {e}") from e

    if claims.get("is_anonymous"):
        raise ValueError("Anonymous sessions are not allowed")

    email = (claims.get("email") or "").strip()
    meta = claims.get("user_metadata") or {}
    name = (meta.get("full_name") or meta.get("name") or "").strip() or email
    return {"uid": claims["sub"], "email": email, "name": name or "User"}
