from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Directory that contains the `app` package (the backend project root).
_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Gym Coach API"
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite+aiosqlite:///./dev.db"

    @field_validator("database_url", mode="after")
    @classmethod
    def resolve_sqlite_path(cls, v: str) -> str:
        """Normalize the URL as pasted from a provider dashboard, and anchor relative SQLite paths.

        Supabase shows ``postgresql://…``; the app needs the asyncpg driver, so the scheme is
        rewritten. Surrounding whitespace and quotes (common when pasting) are stripped.
        """
        v = v.strip().strip("\"'").strip()
        for plain in ("postgresql://", "postgres://"):
            if v.startswith(plain):
                v = "postgresql+asyncpg://" + v[len(plain):]
                break
        if not v.startswith("sqlite"):
            return v
        if "///" not in v:
            return v
        prefix, _, rest = v.partition("///")
        query = ""
        path_part = rest
        if "?" in path_part:
            path_part, _, q = path_part.partition("?")
            query = f"?{q}"
        file_path = Path(path_part)
        if file_path.is_absolute():
            return v
        resolved = (_BACKEND_ROOT / file_path).resolve()
        return f"{prefix}///{resolved.as_posix()}{query}"

    # "development" or "production". Production refuses unsafe settings at startup.
    environment: str = "development"

    # Supabase Auth. Access tokens are verified against the project's JWKS
    # (asymmetric signing keys). supabase_jwt_secret is only needed for projects
    # still on the legacy shared HS256 secret.
    supabase_url: str = ""
    supabase_jwt_secret: str = ""
    supabase_jwt_audience: str = "authenticated"
    # Server-side only. Enables Supabase Storage for media (signed direct uploads).
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "media"
    # Private bucket for clients' progress photos; only the API reads it.
    supabase_private_bucket: str = "client-photos"
    # Public demo only: migrate + seed a SQLite database on startup (see services/demo_bootstrap.py).
    demo_auto_seed: bool = False

    # Comma-separated emails allowed to create a coach account. Empty = anyone.
    # Client signup (via a coach invite) is not affected.
    coach_signup_allowlist: str = ""

    # HMAC-pepper for hashing coach API keys (MCP / machine clients). Set in production.
    api_key_pepper: str = "change-me-in-production"

    # Dev only: skip token verification (never in production)
    dev_bypass_auth: bool = False
    # Dev only: when dev_bypass_auth is True, allow requests with no Authorization/X-API-Key or
    # X-API-Key in dev_mcp_api_key_aliases (comma-separated) to resolve the dev coach for MCP tests.
    dev_mcp_api_key_aliases: str = "dev,test,bypass"
    dev_coach_uid: str = "dev-coach-uid"
    dev_coach_email: str = "dev@example.com"
    dev_coach_name: str = "Dev Coach"
    dev_client_uid: str = "dev-client-uid"
    dev_client_email: str = "client@example.com"
    dev_client_name: str = "Dev Client"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # /api/v1/billing/run-renewals accepts X-Billing-Secret: <billing_cron_secret>
    # or Authorization: Bearer <cron_secret> (Vercel Cron sends CRON_SECRET). Both empty disables it.
    billing_cron_secret: str = ""
    cron_secret: str = ""

    # --- Online invoice payments (services/online_payments.py). Off until all of these are set. ---
    # Where clients open the web app, e.g. https://app.example.com. Providers send them back here.
    public_app_url: str = ""
    # Comma-separated coach emails whose clients may pay online. All payments go to the single
    # provider account below, so list only the coach who owns it.
    online_payment_coach_emails: str = ""
    # Every currency except rial and toman.
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    # IRR and IRT invoices.
    zarinpal_merchant_id: str = ""
    zarinpal_sandbox: bool = False

    # Optional. Only needed after turning on "Enhanced security for push notifications" at expo.dev.
    expo_access_token: str = ""

    # Local media uploads (multipart POST /media/upload). Use object storage + register in production if preferred.
    media_upload_dir: Path = _BACKEND_ROOT / "uploads"
    # Private files (progress photos) in local development. Never inside media_upload_dir, which is served publicly.
    private_upload_dir: Path = _BACKEND_ROOT / "private_uploads"
    media_max_upload_bytes: int = 52_428_800  # 50 MiB
    # If set (e.g. https://api.example.com), public_url in API responses is absolute; else relative /uploads/...
    media_public_base_url: str = ""
    media_max_assets_per_exercise: int = 24

    @field_validator("media_upload_dir", "private_upload_dir", mode="after")
    @classmethod
    def resolve_media_upload_dir(cls, v: Path) -> Path:
        if v.is_absolute():
            return v
        return (_BACKEND_ROOT / v).resolve()

    # --- AI workout draft (OpenAI-compatible API: OpenAI, OpenRouter, etc.) ---
    openai_api_key: str | None = None
    # e.g. https://openrouter.ai/api/v1 — omit for default OpenAI endpoint
    openai_base_url: str | None = None
    # Default model for the workout-draft single-shot endpoint. Nano is fine for that
    # because the request is one-shot JSON; multi-turn function calling needs a stronger
    # model — see openai_chat_model below.
    openai_model: str = "gpt-4.1-nano"
    ai_workout_max_messages: int = 16
    ai_workout_max_total_chars: int = 24_000

    # Coach assistant chat (POST /api/v1/ai/coach-chat). Multi-turn with up to several
    # function-calling rounds, so use a stronger model than the workout-draft default.
    # Override with OPENAI_CHAT_MODEL. OpenRouter: use full slug like openai/gpt-4.1.
    openai_chat_model: str = "gpt-4.1"
    # Dashboard digest: one-shot JSON summary. Empty uses openai_chat_model.
    openai_digest_model: str = ""
    # Per upstream call; the whole request must finish inside the 60 s Vercel function limit.
    ai_request_timeout_s: float = 25.0
    ai_total_deadline_s: float = 50.0
    ai_max_retries: int = 1
    # Use json_schema structured outputs where the provider accepts them (falls back to JSON mode).
    ai_structured_outputs: bool = True
    ai_chat_max_rounds: int = 4
    ai_coach_chat_max_messages: int = 32
    ai_coach_chat_max_chars: int = 48_000

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @property
    def coach_signup_allowed_emails(self) -> set[str]:
        return {e.strip().lower() for e in self.coach_signup_allowlist.split(",") if e.strip()}

    @property
    def public_app_base(self) -> str:
        return self.public_app_url.strip().rstrip("/")

    @property
    def online_payment_coaches(self) -> set[str]:
        return {e.strip().lower() for e in self.online_payment_coach_emails.split(",") if e.strip()}

    @property
    def supabase_storage_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    def production_config_errors(self) -> list[str]:
        """Settings that must never reach production. Empty list = OK."""
        if not self.is_production:
            return []
        errors: list[str] = []
        if self.dev_bypass_auth:
            errors.append("DEV_BYPASS_AUTH must be false in production")
        if self.api_key_pepper == "change-me-in-production":
            errors.append("API_KEY_PEPPER must be set to a secret value in production")
        if not self.supabase_url:
            errors.append("SUPABASE_URL is required in production")
        if self.database_url.startswith("sqlite"):
            errors.append("DATABASE_URL must point to Postgres in production")
        if not self.supabase_service_role_key:
            errors.append("SUPABASE_SERVICE_ROLE_KEY is required in production (media storage)")
        return errors


settings = Settings()
