"""Deep links into the web app (e.g. a coach's shared /c/<slug> link) must load the SPA."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
SPA = BACKEND / "spa"

SCRIPT = """
import sys
sys.path.insert(0, {backend!r})
from fastapi.testclient import TestClient
from app.main import app
c = TestClient(app)
for path in ["/", "/login", "/c/some-coach", "/client/register?invite=abc", "/assets/app.js", "/api/v1/nope", "/health"]:
    r = c.get(path)
    print(path, r.status_code, r.headers.get("content-type", "").split(";")[0], r.text[:20].replace(chr(10), " "))
"""


@pytest.mark.skipif(SPA.exists(), reason="a real SPA build is present; not touching it")
def test_deep_links_serve_index_and_api_stays_json(tmp_path):
    try:
        (SPA / "assets").mkdir(parents=True)
        (SPA / "index.html").write_text("<!doctype html>SPA")
        (SPA / "assets" / "app.js").write_text("console.log(1)")
        env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/t.db", "MEDIA_UPLOAD_DIR": str(tmp_path / "u")}
        out = subprocess.run([sys.executable, "-c", SCRIPT.format(backend=str(BACKEND))], env=env, cwd=tmp_path,
                             capture_output=True, text=True, timeout=120)
        assert out.returncode == 0, out.stderr[-1500:]
        rows = {line.split()[0]: line.split()[1:] for line in out.stdout.strip().splitlines()}
    finally:
        shutil.rmtree(SPA, ignore_errors=True)

    for path in ["/", "/login", "/c/some-coach", "/client/register?invite=abc"]:
        assert rows[path][:2] == ["200", "text/html"], (path, rows[path])
    assert rows["/assets/app.js"][0] == "200"
    assert rows["/api/v1/nope"][:2] == ["404", "application/json"]
    assert rows["/health"][:2] == ["200", "application/json"]


ETAG_SCRIPT = """
import sys
sys.path.insert(0, {backend!r})
from fastapi.testclient import TestClient
from app.main import app
r = TestClient(app).get({path!r})
print(r.headers["etag"], r.headers.get("last-modified"))
"""


@pytest.mark.skipif(SPA.exists(), reason="a real SPA build is present; not touching it")
def test_new_build_changes_the_page_etag(tmp_path):
    """Vercel gives every file one fixed time, and a new build's index.html has the same size."""
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/t.db", "MEDIA_UPLOAD_DIR": str(tmp_path / "u")}
    seen = []
    try:
        SPA.mkdir()
        for build, path in (("aaaa", "/clients"), ("bbbb", "/clients"), ("bbbb", "/index.html")):
            index = SPA / "index.html"
            index.write_text(f'<!doctype html><script src="/assets/index-{build}.js"></script>')
            os.utime(index, (1540000000, 1540000000))
            out = subprocess.run([sys.executable, "-c", ETAG_SCRIPT.format(backend=str(BACKEND), path=path)], env=env,
                                 cwd=tmp_path, capture_output=True, text=True, timeout=120)
            assert out.returncode == 0, out.stderr[-1500:]
            seen.append(out.stdout.strip())
    finally:
        shutil.rmtree(SPA, ignore_errors=True)
    assert seen[0] != seen[1]
    assert seen[1] == seen[2]
    assert all(line.endswith(" None") for line in seen)
