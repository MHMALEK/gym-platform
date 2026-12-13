#!/usr/bin/env bash
# Vercel build: web app bundle, then (production only) database migrations.
#
# Migrations run last, against the production DATABASE_URL, before Vercel
# promotes the deployment. If they fail, the build fails and the previous
# version keeps serving. Previews and the demo never touch the production DB.
set -euo pipefail

npm ci --prefix frontend
npm run build --prefix frontend
rm -rf backend/spa
cp -R frontend/dist backend/spa

if [[ "${VERCEL_ENV:-}" != "production" || "${RUN_PROD_MIGRATIONS:-}" != "true" ]]; then
  echo "Skipping migrations (VERCEL_ENV=${VERCEL_ENV:-unset}, RUN_PROD_MIGRATIONS=${RUN_PROD_MIGRATIONS:-unset})."
  exit 0
fi

PY=""
for candidate in python3.12 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
done
if [[ -z "$PY" ]]; then
  echo "No python3 in the build image; cannot run migrations." >&2
  exit 1
fi

VENV="$(mktemp -d)/venv"
"$PY" -m venv "$VENV"
"$VENV/bin/pip" install --quiet --disable-pip-version-check -r backend/requirements.txt
cd backend
echo "Database revision before: $("$VENV/bin/python" -m alembic current 2>/dev/null | tail -1)"
"$VENV/bin/python" -m alembic upgrade head
echo "Database revision after: $("$VENV/bin/python" -m alembic current 2>/dev/null | tail -1)"
