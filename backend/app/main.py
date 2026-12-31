import hashlib
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    ai_coach_chat,
    ai_workout,
    auth,
    billing,
    client_portal,
    clients,
    coach_site,
    dashboard,
    demo,
    directory,
    exercise_media,
    exercises,
    finance,
    invoices,
    mcp,
    me,
    media,
    notifications,
    nutrition_templates,
    payments,
    plan_templates,
    public_site,
    training_plans,
)
from app.core.config import settings


_config_errors = settings.production_config_errors()
if _config_errors:
    raise RuntimeError("Refusing to start with unsafe production settings: " + "; ".join(_config_errors))


# Local disk uploads are a dev convenience; production stores media in Supabase Storage.
_serve_local_uploads = not settings.is_production


@asynccontextmanager
async def lifespan(app: FastAPI):
    if _serve_local_uploads:
        settings.media_upload_dir.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

v1 = settings.api_v1_prefix
app.include_router(auth.router, prefix=v1)
app.include_router(client_portal.router, prefix=v1)
app.include_router(dashboard.router, prefix=v1)
app.include_router(me.router, prefix=v1)
app.include_router(coach_site.router, prefix=v1)
app.include_router(public_site.router, prefix=v1)
app.include_router(directory.router, prefix=v1)
app.include_router(exercises.router, prefix=v1)
app.include_router(exercise_media.router, prefix=v1)
app.include_router(media.router, prefix=v1)
app.include_router(training_plans.router, prefix=v1)
app.include_router(ai_workout.router, prefix=v1)
app.include_router(ai_coach_chat.router, prefix=v1)
app.include_router(mcp.router, prefix=v1)
app.include_router(nutrition_templates.router, prefix=v1)
app.include_router(clients.router, prefix=v1)
app.include_router(demo.router, prefix=v1)
app.include_router(invoices.router, prefix=v1)
app.include_router(finance.router, prefix=v1)
app.include_router(billing.router, prefix=v1)
app.include_router(notifications.router, prefix=v1)
app.include_router(payments.router, prefix=v1)
app.include_router(plan_templates.router, prefix=v1)

if _serve_local_uploads:
    settings.media_upload_dir.mkdir(parents=True, exist_ok=True)
    app.mount(
        "/uploads",
        StaticFiles(directory=str(settings.media_upload_dir.resolve())),
        name="uploads",
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


# Built coach/client web app. Present after `npm run build` copies frontend/dist here.
# Client-side routes (/login, /c/<slug>, /client/register?invite=…) must load index.html,
# so every unknown GET outside the API falls back to it.
_spa_dir = Path(__file__).resolve().parent.parent / "spa"
mimetypes.add_type("application/manifest+json", ".webmanifest")
if (_spa_dir / "index.html").is_file():
    _assets_dir = _spa_dir / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="spa-assets")

    # FileResponse builds the ETag from modification time and size. Vercel sets the same time
    # on every file, and index.html keeps its size because only asset hashes change, so a
    # browser's old copy passed revalidation after a deploy and asked for scripts that were
    # gone: a blank page. Tag it by content, and send no Last-Modified.
    _index_html = (_spa_dir / "index.html").read_bytes()
    _index_headers = {
        "ETag": f'"{hashlib.sha256(_index_html).hexdigest()[:32]}"',
        "Cache-Control": "public, max-age=0, must-revalidate",
    }

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path.startswith(("api/", "uploads/")):
            raise HTTPException(status_code=404, detail="Not Found")
        root = _spa_dir.resolve()
        candidate = (root / full_path).resolve()
        if candidate != root / "index.html" and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return HTMLResponse(_index_html, headers=_index_headers)
