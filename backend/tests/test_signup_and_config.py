"""Open coach signup and production config guard."""

import pytest

from app.core.config import Settings
from tests.conftest import bearer, make_token


async def test_anyone_can_create_a_coach_account(http):
    headers = bearer(make_token(email="stranger@example.test"))
    r = await http.post("/auth/bootstrap", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["created"] is True
    r = await http.post("/auth/bootstrap", headers=headers)
    assert r.json()["created"] is False


def _prod(**overrides):
    values = dict(
        environment="production",
        dev_bypass_auth=False,
        api_key_pepper="a-real-secret",
        supabase_url="https://proj.supabase.co",
        database_url="postgresql+asyncpg://u:p@db.example/postgres",
        supabase_service_role_key="service-role",
    )
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_production_config_ok():
    assert _prod().production_config_errors() == []


@pytest.mark.parametrize(
    "overrides,needle",
    [
        ({"dev_bypass_auth": True}, "DEV_BYPASS_AUTH"),
        ({"api_key_pepper": "change-me-in-production"}, "API_KEY_PEPPER"),
        ({"supabase_url": ""}, "SUPABASE_URL"),
        ({"database_url": "sqlite+aiosqlite:///./x.db"}, "Postgres"),
        ({"supabase_service_role_key": ""}, "SUPABASE_SERVICE_ROLE_KEY"),
    ],
)
def test_production_config_errors(overrides, needle):
    errors = _prod(**overrides).production_config_errors()
    assert any(needle in e for e in errors), errors


def test_development_skips_production_checks():
    s = Settings(_env_file=None, environment="development", dev_bypass_auth=True)
    assert s.production_config_errors() == []


@pytest.mark.parametrize(
    "raw",
    [
        "postgresql://u:p@h.pooler.supabase.com:6543/postgres",
        "postgres://u:p@h.pooler.supabase.com:6543/postgres",
        '  "postgresql://u:p@h.pooler.supabase.com:6543/postgres"\n',
        "postgresql+asyncpg://u:p@h.pooler.supabase.com:6543/postgres",
    ],
)
def test_database_url_is_normalized_to_asyncpg(raw):
    s = Settings(_env_file=None, database_url=raw)
    assert s.database_url == "postgresql+asyncpg://u:p@h.pooler.supabase.com:6543/postgres"
