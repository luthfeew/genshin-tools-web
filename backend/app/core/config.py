from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", BACKEND_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Genshin Tools"
    env: Literal["local", "production", "test"] = "local"
    debug: bool = False

    # Used to derive the vault encryption key. MUST be replaced in production.
    secret_key: str = "dev-insecure-secret-change-me"

    database_url: str = f"sqlite+aiosqlite:///{(DATA_DIR / 'app.db').as_posix()}"
    redis_url: str | None = None

    # Comma separated list in env, e.g. "http://localhost:5173,https://example.com"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    session_cookie_name: str = "gt_session"
    session_ttl_days: int = 30
    secure_cookies: bool = False

    # Comma separated emails allowed to manage site-wide settings (public UID search).
    # When empty, the first registered user is treated as the site admin.
    admin_emails: str = ""

    # Session-only credentials (not persisted) expire after this many hours.
    session_vault_ttl_hours: int = 12
    # Authkey lifetime is 24h on HoYoLAB; we stop trusting it a bit earlier.
    authkey_ttl_hours: int = 23

    # Run the lightweight built-in scheduler instead of a separate ARQ worker.
    enable_background_jobs: bool = True
    scheduler_tick_seconds: int = 300

    # Concurrency guard: max simultaneous HoYoLAB requests per connection.
    per_connection_concurrency: int = 1

    public_base_url: str = "http://localhost:8000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def admin_email_list(self) -> set[str]:
        return {email.strip().lower() for email in self.admin_emails.split(",") if email.strip()}

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return Settings()


settings = get_settings()
