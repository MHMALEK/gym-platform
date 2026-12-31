# Operations: release, migrations, backups, rollback

## Environments

| | Vercel project | Database | Auth |
|---|---|---|---|
| Production | `gym-platform` | Supabase `gym-platform-prod` | Supabase Auth, coach sign-up allowlisted |
| Public demo | `gym-platform-demo` | its own database | dev login, auto-seeded |
| Previews | off (only `main` deploys) | — | — |

Only `main` deploys (`vercel.json` → `git.deploymentEnabled`). Use `**`, not `*`, for "every other branch": `*` does not match branch names with a slash (`dependabot/...`, `fix/...`), and those builds used up the Hobby plan's daily deployment limit.

## Release

1. Merge a green PR into `main`.
2. Vercel builds `gym-platform`. `scripts/vercel-build.sh` builds the web app, then, on production with `RUN_PROD_MIGRATIONS=true`, runs `alembic upgrade head` against `DATABASE_URL`. If migrations fail the build fails and the previous deployment keeps serving.
3. When Vercel reports success, `.github/workflows/smoke.yml` checks the live endpoints.
4. For a full check, run the end-to-end smoke test (below).

Migrations must stay backward compatible with the previous deployment for one release (add columns nullable, drop in a later release), because the database is migrated before the new code is promoted.

## End-to-end smoke test

`backend/scripts/smoke_prod.py` signs in as a real Supabase user and walks coach sign-in → site publish → client signup with the invite code → plan assignment → workout log → invoice → paid → AI chat and draft. It deletes the smoke client and unpublishes the smoke site afterwards.

```bash
cd backend
BASE_URL=https://gym-platform-mhmaleks-projects.vercel.app \
SUPABASE_URL=https://<ref>.supabase.co SUPABASE_ANON_KEY=... SUPABASE_SERVICE_ROLE_KEY=... \
SMOKE_COACH_EMAIL=<allowlisted address> python scripts/smoke_prod.py
```

`SMOKE_COACH_EMAIL` must be in `COACH_SIGNUP_ALLOWLIST`. Pass `--no-ai` to skip the paid AI calls.

## Backups

- Supabase's free plan keeps no downloadable backups. Before risky migrations, take a dump: `pg_dump "$MIGRATIONS_DATABASE_URL" -Fc -f prod-$(date +%F).dump` (direct connection, not the pooler). Keep dumps out of git; they contain client data.
- On a paid plan, daily backups and point-in-time recovery are available under Database → Backups.
- Media lives in the Supabase Storage bucket `media`, and clients' progress photos in the private bucket `client-photos`; neither is part of database dumps.

## Rollback

- **Code:** Vercel dashboard → Deployments → pick the previous production deployment → Promote (or `vercel promote <url>`). Instant, no rebuild.
- **Schema:** only if the old code cannot run on the new schema. `cd backend && DATABASE_URL=<direct url> alembic downgrade -1`. CI runs the whole chain up and down on Postgres, so downgrades are tested.
- **Data:** restore the latest dump with `pg_restore --clean -d "$DIRECT_URL" prod-YYYY-MM-DD.dump`.

## Security checklist

- `DEV_BYPASS_AUTH=false` and `ENVIRONMENT=production`; the API refuses to start otherwise.
- RLS is on for every public table with no policies, so the anon and authenticated keys cannot read tables directly; the API connects as the database owner.
- `SUPABASE_SERVICE_ROLE_KEY` is server-only. The frontend only gets the anon/publishable key.
- The `client-photos` bucket must stay private (body photos). Uploads fail if it is public.
- `COACH_SIGNUP_ALLOWLIST` limits who can create a coach account. Suspend or reactivate a coach with `scripts/coach_status.py`.
- `CRON_SECRET` protects `/api/v1/billing/run-renewals` (Vercel Cron sends it automatically).

## Email

Supabase's built-in mailer sends only a couple of auth emails per hour, which is enough for one coach but not for many client sign-ups at once. Configure custom SMTP (Authentication → Emails → SMTP) with a provider such as Resend or Postmark before inviting many clients.
