"""Test harness.

Each test session gets a fresh SQLite database migrated to head with Alembic,
so the suite exercises the real migration chain. Auth runs with dev bypass
OFF, the same as production. Token verification is swapped for a fake that
accepts ``test:<uid>:<email>`` tokens, so tests can create any number of
coaches and clients.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="gym-tests-"))

# Must be set before anything imports app.core.config (env vars beat backend/.env).
os.environ.update(
    {
        "DATABASE_URL": f"sqlite+aiosqlite:///{(_TMP / 'test.db').as_posix()}",
        "DEV_BYPASS_AUTH": "false",
        "MEDIA_UPLOAD_DIR": str(_TMP / "uploads"),
        "PRIVATE_UPLOAD_DIR": str(_TMP / "private"),
        "OPENAI_API_KEY": "",
        "BILLING_CRON_SECRET": "",
        "CORS_ORIGINS": "http://testserver",
    }
)


def _migrate() -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_ROOT,
        env=os.environ.copy(),
        check=True,
        capture_output=True,
    )


_migrate()

import httpx  # noqa: E402

from app.api import deps as deps_module  # noqa: E402
from app.api import utils as utils_module  # noqa: E402
from app.main import app  # noqa: E402

TEST_TOKEN_PREFIX = "test:"


def fake_verify_token(id_token: str) -> dict:
    """Stand-in for the identity provider: ``test:<uid>:<email>`` → claims."""
    if not id_token.startswith(TEST_TOKEN_PREFIX):
        raise ValueError("Invalid token")
    _, uid, email = id_token.split(":", 2)
    return {"uid": uid, "email": email, "name": email.split("@")[0].title()}


@pytest.fixture(autouse=True)
def _fake_identity_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(deps_module, "verify_access_token", fake_verify_token)
    monkeypatch.setattr(utils_module, "verify_access_token", fake_verify_token)


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver/api/v1") as c:
        yield c


def make_token(uid: str | None = None, email: str | None = None) -> str:
    uid = uid or f"uid-{uuid.uuid4().hex[:12]}"
    email = email or f"{uid}@example.test"
    return f"{TEST_TOKEN_PREFIX}{uid}:{email}"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@dataclass
class Coach:
    id: int
    token: str
    invite_code: str

    @property
    def headers(self) -> dict[str, str]:
        return bearer(self.token)


@dataclass
class PortalClient:
    id: int
    coach_id: int
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return bearer(self.token)


async def create_coach(http: httpx.AsyncClient) -> Coach:
    token = make_token()
    r = await http.post("/auth/bootstrap", headers=bearer(token))
    assert r.status_code == 200, r.text
    coach_id = r.json()["id"]
    me = await http.get("/me", headers=bearer(token))
    assert me.status_code == 200, me.text
    return Coach(id=coach_id, token=token, invite_code=me.json()["invite_code"])


async def create_portal_client(http: httpx.AsyncClient, coach: Coach, name: str = "Test Client") -> PortalClient:
    token = make_token()
    r = await http.post(
        "/auth/client/bootstrap",
        headers=bearer(token),
        json={"invite_code": coach.invite_code, "name": name},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    return PortalClient(id=body["id"], coach_id=body["coach_id"], token=token)


@pytest.fixture
async def coach(http: httpx.AsyncClient) -> Coach:
    return await create_coach(http)


@pytest.fixture
async def other_coach(http: httpx.AsyncClient) -> Coach:
    return await create_coach(http)


@pytest.fixture
async def portal_client(http: httpx.AsyncClient, coach: Coach) -> PortalClient:
    return await create_portal_client(http, coach)
