"""Application configuration loaded via pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed environment settings with safe automation defaults."""

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application metadata
    app_name: str = "Jobunia"
    app_version: str = "0.1.0"

    # AI provider
    gemini_api_key: str = ""

    # Dual-mode sending & safety guardrails
    dry_run: bool = True
    send_mode: Literal["approve_queue", "autopilot"] = "approve_queue"
    daily_send_limit: int = Field(default=15, ge=1)
    min_match_score: int = Field(default=7, ge=1, le=10)

    # Application lifecycle rules (days)
    ghosted_after_days: int = Field(default=14, ge=1)
    follow_up_after_days: int = Field(default=7, ge=1)
    cooldown_days: int = Field(default=30, ge=0)

    # Persistence & filesystem paths
    database_url: str = "sqlite:///./jobunia.db"
    master_profile_path: str = "backend/master_profile.json"
    generated_cvs_dir: str = "generated_cvs"

    # HTTP / CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Future phase hooks (Telegram notifications)
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None

    @property
    def cors_origins_list(self) -> list[str]:
        """Return parsed, whitespace-trimmed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
