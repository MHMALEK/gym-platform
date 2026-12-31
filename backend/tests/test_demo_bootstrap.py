"""The public demo seeds its own SQLite database on startup."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import Settings

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent

SCRIPT = """
import json, sqlite3, sys
sys.path.insert(0, {backend!r})
from app.services.demo_bootstrap import bootstrap_demo_database
first = bootstrap_demo_database()
second = bootstrap_demo_database()
con = sqlite3.connect({db!r})
coaches = con.execute("select count(*) from coaches").fetchone()[0]
clients = con.execute("select count(*) from clients").fetchone()[0]
exercises = con.execute("select count(*) from exercises").fetchone()[0]
plan_days = max(
    len(json.loads(raw or "[]")) for (raw,) in con.execute("select workout_days_json from client_coaching_plans")
)
item_days = max(
    len({{it["day_index"] for it in json.loads(raw or "[]")}})
    for (raw,) in con.execute("select workout_items_json from client_coaching_plans")
)
print(first, second, coaches, clients, exercises, plan_days, item_days)
"""


def test_bootstrap_migrates_and_seeds_once(tmp_path):
    db = tmp_path / "demo.db"
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite+aiosqlite:///{db}",
        "DEMO_AUTO_SEED": "true",
        "DEV_BYPASS_AUTH": "true",
        "MEDIA_UPLOAD_DIR": str(tmp_path / "uploads"),
    }
    out = subprocess.run(
        [sys.executable, "-c", SCRIPT.format(backend=str(BACKEND), db=str(db))],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )
    assert out.returncode == 0, out.stderr[-2000:]
    first, second, coaches, clients, exercises, plan_days, item_days = out.stdout.split()[-7:]
    assert (first, second) == ("True", "False")
    assert int(coaches) == 1 and int(clients) > 0 and int(exercises) > 0
    # The demo client's plan keeps the training days of the coach's plan.
    assert int(plan_days) == int(item_days) > 1


def test_vercel_entry_boots_the_demo(tmp_path):
    db = tmp_path / "demo.db"
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite+aiosqlite:///{db}",
        "DEMO_AUTO_SEED": "true",
        "DEV_BYPASS_AUTH": "true",
        "MEDIA_UPLOAD_DIR": str(tmp_path / "uploads"),
    }
    code = f"import sys; sys.path.insert(0, {str(REPO)!r}); import index; print(type(index.app).__name__)"
    out = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip().endswith("FastAPI")
    assert db.exists()


@pytest.mark.parametrize(
    "overrides,needle",
    [
        ({"environment": "production"}, "production"),
        ({"database_url": "postgresql+asyncpg://u:p@h/db"}, "SQLite"),
        ({"dev_bypass_auth": False}, "DEV_BYPASS_AUTH"),
    ],
)
def test_demo_mode_refuses_unsafe_settings(monkeypatch, overrides, needle):
    from app.services import demo_bootstrap

    values = dict(demo_auto_seed=True, dev_bypass_auth=True, database_url="sqlite+aiosqlite:///x.db")
    values.update(overrides)
    monkeypatch.setattr(demo_bootstrap, "settings", Settings(_env_file=None, **values))
    errors = demo_bootstrap.demo_config_errors()
    assert any(needle in e for e in errors), errors
    with pytest.raises(RuntimeError):
        demo_bootstrap.bootstrap_demo_database()
