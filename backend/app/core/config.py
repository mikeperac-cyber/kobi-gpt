from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"  # repo root


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    database_url: str = "mongomock://"  # postgresql://... (Neon) in production; mongomock:// = in-memory dev DB
    jwt_secret: str = "dev-secret-change-me"
    llm_provider: str = "anthropic"
    llm_model: str = "claude-sonnet-5-5"
    llm_model_light: str = ""  # cheaper model for simple steps (finder queries and judging); empty = llm_model
    llm_fallback: str = ""  # backup models tried in order when the main one fails: "model" (same provider) or "provider:model", comma-separated
    openai_api_key: str = ""
    openai_base_url: str = ""  # any OpenAI-compatible API, e.g. AMD Token Lab; empty = api.openai.com
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    tavily_api_key: str = ""
    llm_timeout_seconds: float = 45
    demo_llm_timeout_seconds: float = 25
    frontend_origin: str = "http://localhost:5173"
    email_provider: str = ""  # "resend" = approved messages and quotes are sent by the app; empty = mail-app hand-off
    resend_api_key: str = ""
    email_from: str = ""  # address on a domain verified in Resend, e.g. teklif@mail.example.com
    resend_webhook_secret: str = ""  # whsec_... from the Resend webhook; empty = no delivery confirmations
    seed_password: str = ""
    demo_whatsapp_phone: str = ""  # presenter's own phone; seeded demo numbers are invented
    admin_email: str = ""
    r2_account_id: str = ""  # Cloudflare R2 (uploads survive redeploys); all four set = R2, else the local uploads folder
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    cron_secret: str = ""  # shared with the GitHub Actions weekly timer; empty = /api/internal routes hidden

    @field_validator("database_url")
    @classmethod
    def _clean_database_url(cls, v: str) -> str:
        """Tolerate paste mistakes in hosting dashboards: spaces, line breaks, quotes, a `DATABASE_URL=` or `psql` prefix."""
        v = v.strip().strip("'\"").strip()
        i = v.find("postgres")
        return v[i:].strip("'\" \r\n") if i > 0 and "://" in v[i:] else v

    @field_validator("jwt_secret")
    @classmethod
    def _empty_secret(cls, v: str) -> str:  # .env.example leaves it empty: local dev falls back to the dev default
        return v or "dev-secret-change-me"

    def key_for(self, provider: str) -> str | None:
        return getattr(self, f"{provider}_api_key", "").strip().strip("'\"").strip() or None  # pasted keys often carry a newline

    @property
    def llm_key(self) -> str | None:
        return self.key_for(self.llm_provider)


@lru_cache
def get_settings() -> Settings:
    return Settings()
