"""Supabase access-token verification (JWKS / asymmetric keys, legacy HS256)."""

import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.core import security
from app.core.config import settings

SUPABASE_URL = "https://proj.supabase.test"
ISSUER = f"{SUPABASE_URL}/auth/v1"
_KEY = ec.generate_private_key(ec.SECP256R1())
_OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(autouse=True)
def supabase_settings(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_jwt_secret", "")
    monkeypatch.setattr(settings, "supabase_jwt_audience", "authenticated")
    monkeypatch.setattr(settings, "dev_bypass_auth", False)
    fetched = []

    def fake_jwks_client(url):
        fetched.append(url)
        return SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=_KEY.public_key()))

    monkeypatch.setattr(security, "_jwks_client", fake_jwks_client)
    return fetched


def _claims(**overrides):
    now = int(time.time())
    base = {
        "sub": "user-123",
        "email": "coach@example.com",
        "aud": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + 3600,
        "role": "authenticated",
        "user_metadata": {"full_name": "Sam Coach"},
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


def _es256(claims, key=_KEY):
    return jwt.encode(claims, key, algorithm="ES256", headers={"kid": "k1"})


def test_valid_es256_token(supabase_settings):
    claims = security.verify_access_token(_es256(_claims()))
    assert claims == {"uid": "user-123", "email": "coach@example.com", "name": "Sam Coach"}
    assert supabase_settings == [f"{ISSUER}/.well-known/jwks.json"]


def test_name_falls_back_to_email():
    claims = security.verify_access_token(_es256(_claims(user_metadata={})))
    assert claims["name"] == "coach@example.com"


@pytest.mark.parametrize(
    "overrides,match",
    [
        ({"exp": int(time.time()) - 10}, "expired"),
        ({"aud": "anon"}, "Invalid token"),
        ({"iss": "https://evil.test/auth/v1"}, "Invalid token"),
        ({"sub": None}, "Invalid token"),
        ({"is_anonymous": True}, "Anonymous"),
    ],
)
def test_rejected_claims(overrides, match):
    with pytest.raises(ValueError, match=match):
        security.verify_access_token(_es256(_claims(**overrides)))


def test_wrong_signing_key_rejected():
    with pytest.raises(ValueError):
        security.verify_access_token(_es256(_claims(), key=_OTHER_KEY))


def test_alg_none_rejected():
    token = jwt.encode(_claims(), None, algorithm="none")
    with pytest.raises(ValueError, match="Unsupported token algorithm"):
        security.verify_access_token(token)


def test_garbage_rejected():
    with pytest.raises(ValueError, match="Malformed"):
        security.verify_access_token("not-a-jwt")


def test_hs256_rejected_without_secret():
    token = jwt.encode(_claims(), "x" * 32, algorithm="HS256")
    with pytest.raises(ValueError, match="HS256"):
        security.verify_access_token(token)


def test_hs256_accepted_with_legacy_secret(monkeypatch):
    secret = "legacy-secret-0123456789-0123456789"
    monkeypatch.setattr(settings, "supabase_jwt_secret", secret)
    token = jwt.encode(_claims(), secret, algorithm="HS256")
    assert security.verify_access_token(token)["uid"] == "user-123"
    bad = jwt.encode(_claims(), "wrong-secret-0123456789-0123456789", algorithm="HS256")
    with pytest.raises(ValueError):
        security.verify_access_token(bad)


def test_dev_bypass_tokens(monkeypatch):
    monkeypatch.setattr(settings, "dev_bypass_auth", True)
    assert security.verify_access_token("dev")["uid"] == settings.dev_coach_uid
    assert security.verify_access_token("dev-client")["uid"] == settings.dev_client_uid


def test_unconfigured_supabase_url_rejects(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "")
    with pytest.raises(ValueError):
        security.verify_access_token(_es256(_claims()))
