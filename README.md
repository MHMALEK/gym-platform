# Gym Coach Platform

All-in-one coaching platform: **coach dashboard** (web + mobile), **client portal** (web + mobile), and a **REST API** (FastAPI). Manage clients, membership products, custom exercises, training plans, nutrition templates, invoices, messaging, and client workout logging.

Auth, Postgres and media storage run on **Supabase** in production. Local development uses **dev bypass** (no Supabase required).

## Live demo

[https://gym-platform-zeta-flax.vercel.app](https://gym-platform-zeta-flax.vercel.app)

The public site is a shared demo on Vercel’s free plan, with Postgres on Supabase’s free plan. Open **Coach login** and choose **Continue (dev login)**. The demo has no real sign-up; it only uses dev login. Anyone using that button shares the same demo workspace.

The licensed Hub landing assets are not in git, so the public homepage is the built-in landing page. Local `npm run dev` still uses the Hub landing when those assets are on your machine.

## What's included

| Surface | Path | Highlights |
|---------|------|------------|
| **Coach web** | `frontend/` | Clients, plans, invoices, messages, memberships, library catalog, dashboard, AI assistant, settings |
| **Client web** | `frontend/` → `/client/*` | Workout & nutrition plans, **training log**, invoices, messages, promotions, reminders |
| **Client mobile** | `client-mobile/` | Same client flows (Expo) — home, plans, log workout, history, invoices, messages |
| **Coach mobile** | `mobile/` | Clients & invoices on the go (basic; no workout builder) |
| **API** | `backend/` | OpenAPI at `/docs`, client portal API, MCP tool layer |
| **MCP server** | `mcp/` | Connect Cursor / Claude Desktop to coach data — see [`mcp/README.md`](mcp/README.md) |
| **Telegram bot** | `telegram-bot/` | Optional client/invoice bot — see [`telegram-bot/README.md`](telegram-bot/README.md) |

## Quick start (local demo)

See **[`DEMO.md`](DEMO.md)** for a full demo script, env checklist, and troubleshooting.

### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # DEV_BYPASS_AUTH=true by default
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API base: `http://localhost:8000/api/v1`
- OpenAPI: `http://localhost:8000/docs`
- With `DEV_BYPASS_AUTH=true`, any non-empty `Authorization: Bearer <token>` maps to the dev coach (`dev`) or dev client (`dev-client`).

### 2. Coach + client web

```bash
cd frontend
npm install
npm run dev
```

- **Landing page:** `http://localhost:5173/`
- Coach desk: `http://localhost:5173/desk` (after sign-in)
- Client portal: `http://localhost:5173/client/login`

Vite proxies `/api` to `http://127.0.0.1:8000`. With `VITE_DEV_AUTH=true` (see `.env.development`), use **Continue (dev login)** on the coach login screen.

Set `VITE_API_URL` only when the API is on another origin (empty = same-origin + proxy).

### 3. Client mobile (optional)

```bash
cd client-mobile
cp .env.example .env
npm install
npm run start
```

Dev flow:

1. Coach dev login on web → **Settings → Branding** → copy **invite code**
2. Set `EXPO_PUBLIC_DEV_INVITE_CODE` in `client-mobile/.env` (or enter on login)
3. **Continue (dev client login)** — uses Bearer token `dev-client`

See [`client-mobile/README.md`](client-mobile/README.md) for simulator vs physical device API URLs.

### 4. Coach mobile (optional)

```bash
cd mobile
cp .env.example .env
npm install
npm run start
```

Clients, messages, invoices and assigning plans. Use **Continue (dev login)** when `EXPO_PUBLIC_DEV_AUTH=true`.

## Client portal features

Clients (web `/client/*` or `client-mobile/`) can:

- View assigned **workout** and **nutrition** plans
- **Log workouts** — mark sets/reps/weight from the assigned plan; browse **history**
- View and download **invoice PDFs**
- **Message** their coach (bidirectional chat)
- Track **progress** (web only): weight, body measurements and private photos, visible to their coach
- Edit their own **profile** (web only): name, phone, height and goal
- Get **push notifications** on the phone for new messages, new plans and invoice reminders (`client-mobile/` only, after [setup](docs/operations.md#push-notifications-mobile-apps))
- See **reminders** (e.g. overdue invoices) and **promotions** (discounted membership plans)

Training log API (client auth):

- `GET /client/training/log-template` — prefill from coaching plan
- `GET/POST/PATCH /client/training/sessions` — list, create, update sessions

## AI features (optional)

Requires `OPENAI_API_KEY` in `backend/.env`. OpenAI-compatible providers (e.g. **OpenRouter**) work via `OPENAI_BASE_URL` and `OPENAI_MODEL`.

| Feature | Where |
|---------|--------|
| Training plan AI draft | Training plan create/edit |
| Coach Assistant | `/assistant` (web) |
| Dashboard AI digest | Dashboard |
| MCP `coach_assistant` | [`mcp/README.md`](mcp/README.md) |

Without a key, AI endpoints return **503** — safe to skip in demos. Upstream failures and timeouts return **502**.

Each coach gets a daily allowance (UTC day): `AI_DAILY_REQUEST_LIMIT` (default 50) for the assistant and plan drafts together, then **429**; `AI_DAILY_DIGEST_LIMIT` (default 20) for the dashboard digest, which then falls back to the rule-based one. `0` turns a limit off.

Model per feature: `OPENAI_MODEL` (plan draft), `OPENAI_CHAT_MODEL` (assistant), `OPENAI_DIGEST_MODEL` (dashboard digest).

**Live eval** (spends real API credit, a few cents per run): `cd backend && OPENAI_API_KEY=... python -m evals.ai_eval --chat-model gpt-4.1-mini --draft-model gpt-4.1-nano`. It seeds a throwaway demo workspace, runs 25 scenarios (English and Persian) and reports pass rate, p95 latency and cost per request. To compare candidate models side by side (OpenRouter key, runs them in parallel, capped spend): `python -m evals.benchmark --max-cost 0.5`.

Results on 2026-12-31 through OpenRouter, using the same model for all three features (gate: at least 95% pass, p95 under 20 s):

| Model | Pass | p95 | USD per request |
|---|---|---|---|
| `openai/gpt-6-luna` | 100% (100/100) | 11-12 s | 0.0004 |
| `google/gemini-3.1-flash-lite` | 98% (98/100) | 5-6 s | 0.0014 |
| `openai/gpt-4.1` (code default for chat) | 96% (48/50) | 8 s | 0.0083 |
| `openai/gpt-4.1-mini` (leaves OpenRouter 2027-01-14) | 96% (24/25) | 16 s | 0.0013 |
| `openai/gpt-4.1-nano` (code default for drafts) | 91% (91/100) | 5 s | 0.0002 |
| `openai/gpt-4o-mini` | 88% (22/25) | 25 s | 0.0006 |
| `deepseek/deepseek-v4.1-flash` | 88% (22/25) | 17 s | 0.0011 |

`gpt-4.1` failed the same question in both runs: asked for the total outstanding across invoices, it did not give the right total.

Recommended: `OPENAI_BASE_URL=https://openrouter.ai/api/v1` with `openai/gpt-6-luna` for all three model settings. Do not point `gpt-6-luna` straight at OpenAI: its Chat Completions API supports function calling for this model only with `reasoning_effort` set to `none`, which the app does not send.

## Payments

Coaches can record payments by hand, and clients can pay an invoice online from the client portal:

- **Stripe** for every currency except rial and toman.
- **ZarinPal** for `IRR` and `IRT` invoices.

Online payment stays off until it is configured; see [Online payments](docs/operations.md#online-payments). The two mobile apps don't have the pay button yet.

## Tests

Backend tests run against a fresh SQLite database migrated to head with Alembic, with dev auth bypass **off**. Identity tokens are faked as `test:<uid>:<email>`, so tests can create any number of coaches and clients.

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

Frontend checks:

```bash
cd frontend
npm run lint
npm run build
```

CI (`.github/workflows/ci.yml`) runs both on every pull request and on pushes to `main`.

## Environment variables

| Component | File | Key settings |
|-----------|------|--------------|
| Backend | `backend/.env.example` | `DATABASE_URL`, `DEV_BYPASS_AUTH`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `CORS_ORIGINS`, `OPENAI_API_KEY`, `CRON_SECRET` (daily renewals) |
| Coach web | `frontend/.env.development` | `VITE_DEV_AUTH=true`, `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` |
| Client mobile | `client-mobile/.env.example` | `EXPO_PUBLIC_API_URL`, `EXPO_PUBLIC_DEV_AUTH`, `EXPO_PUBLIC_DEV_INVITE_CODE`, `EXPO_PUBLIC_SUPABASE_URL`, `EXPO_PUBLIC_SUPABASE_ANON_KEY` |
| Coach mobile | `mobile/.env.example` | `EXPO_PUBLIC_API_URL`, `EXPO_PUBLIC_DEV_AUTH`, `EXPO_PUBLIC_SUPABASE_URL`, `EXPO_PUBLIC_SUPABASE_ANON_KEY` |
| MCP | `mcp/README.md` | `GYM_COACH_API_KEY`, `GYM_COACH_API_BASE_URL` |

## Supabase (production)

Auth, Postgres and media storage all run on one Supabase project; the app is hosted on Vercel.

1. Create a Supabase project. Under **Authentication → URL configuration**, set the site URL to your app origin and allow `<origin>/**` as a redirect (password reset and email confirmation links land on `/reset-password`, `/client/reset-password` and the login pages).
   Optional Google sign-in (web): in Google Cloud create an OAuth client of type *Web application* with the redirect URI `https://<ref>.supabase.co/auth/v1/callback`, publish the consent screen (in testing mode only listed test users can sign in), then enable Google under **Authentication → Providers** with the client ID and secret. The web app shows "Continue with Google" as soon as the provider is on; no env var or redeploy.
2. Backend env: `ENVIRONMENT=production`, `DATABASE_URL=postgresql+asyncpg://…` (the Supabase pooler URL), `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` (server-side only; used to sign uploads), `API_KEY_PEPPER`, `CORS_ORIGINS`. The API refuses to start if any of these is unsafe or missing.
3. Frontend env: `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` (the publishable key). Leave `VITE_DEV_AUTH` unset.
4. Media: the API creates a public-read `media` bucket on first upload (50 MB limit, images and mp4/webm only). Browsers upload straight to Storage with a signed URL under `coaches/<coach_id>/`, then the API registers the object using the size and type Storage reports. Disk uploads (`/media/upload`, `/uploads`) exist for local development only.
   Clients' progress photos are separate: the API creates a **private** `client-photos` bucket and refuses to use it if it is ever public. Uploads go through the API, which re-encodes them (removing GPS and other metadata), and each view is an authenticated API request. No URL to the file is handed out.
5. Run migrations against the production database: `cd backend && DATABASE_URL=… alembic upgrade head`.

## Project layout

```
backend/app/          FastAPI, SQLAlchemy models, routers under api/
frontend/src/         Refine coach app + client portal (/client/*)
client-mobile/        Expo client app (plans, training log, invoices, messages)
mobile/               Expo coach app (clients + invoices)
mcp/                  MCP stdio server for AI agents
telegram-bot/         Optional Telegram integration
```

## Catalog seed data

After `alembic upgrade head`, migrations seed:

- Exercise catalog (muscle groups, starter exercises)
- **Starter full body** training plan (copy from Library → Catalog training plans)
- Nutrition templates (copy from Library → Catalog nutrition templates)

Business data (clients, invoices, memberships) is **not** seeded by migrations — run **`python scripts/seed_demo.py`** or use **Settings → Branding → Load demo workspace** in dev mode.

## Docs index

- [`DEMO.md`](DEMO.md) — demo setup, scripted walkthrough, troubleshooting
- [`docs/operations.md`](docs/operations.md) — release, migrations, smoke test, backups, rollback
- [`docs/coach-guide.md`](docs/coach-guide.md) — one-page guide for coaches
- [`frontend/README.md`](frontend/README.md) — coach web + client portal dev notes
- [`client-mobile/README.md`](client-mobile/README.md) — Expo client app setup
- [`mcp/README.md`](mcp/README.md) — MCP server for Cursor / Claude Desktop
- [`telegram-bot/README.md`](telegram-bot/README.md) — Telegram bot MVP
