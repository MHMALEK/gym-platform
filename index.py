"""Vercel entrypoint. Exposes the FastAPI app from the backend package."""

import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent / "backend"
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

from app.services.demo_bootstrap import bootstrap_demo_database  # noqa: E402

bootstrap_demo_database()

from app.main import app  # noqa: E402
