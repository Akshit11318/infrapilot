"""Central configuration for InfraPilot, loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings.

    Most fields are read from ``INFRAPILOT_<NAME>`` env vars. The Anthropic API key is
    read from the conventional ``ANTHROPIC_API_KEY`` (also honoured by the SDK directly).
    """

    model_config = SettingsConfigDict(
        env_prefix="INFRAPILOT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Anthropic agent brain ---
    anthropic_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("ANTHROPIC_API_KEY", "INFRAPILOT_ANTHROPIC_API_KEY"),
    )
    model: str = "claude-opus-4-8"
    cheap_model: str = "claude-haiku-4-5"
    effort: str = "high"
    max_iterations: int = 12
    max_tokens: int = 16000

    # --- tool-result shaping ---
    tool_result_max_chars: int = 12000
    log_tail_default: int = 200

    # --- Portainer substrate ---
    portainer_url: str = "https://portainer:9443"
    portainer_admin_user: str = "admin"
    portainer_admin_password: str = "infrapilot-admin-pw"
    portainer_verify_tls: bool = False
    portainer_api_key: str | None = None

    # --- misc ---
    state_dir: str = ".infrapilot_state"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
