"""Application settings loaded from environment variables (and an optional .env file)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.errors import ConfigurationError

LLMProvider = Literal["auto", "google_genai", "openai", "anthropic", "offline"]
JobsMode = Literal["auto", "live", "mock"]


class Settings(BaseSettings):
    """All tunables in one place. Secrets are SecretStr so they never print by accident."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    llm_provider: LLMProvider = "auto"
    # gemini-2.5-flash is legacy/access-limited for new projects (Gemini docs, Oct 2026).
    llm_model: str = "gemini-3.6-flash"
    # Google recommends keeping Gemini 3 at its default temperature of 1.0; outputs are
    # schema-validated and numbers never come from the model, so determinism is not needed.
    llm_temperature: float | None = Field(1.0, ge=0.0, le=2.0)
    llm_thinking_level: Literal["minimal", "low", "medium", "high"] | None = Field(
        "low", description="Gemini 3 thinking level; lower is faster for these short tasks"
    )
    llm_circuit_threshold: int = Field(3, ge=1, le=20)
    llm_circuit_cooldown_seconds: float = Field(300.0, ge=1)
    llm_timeout_seconds: float = Field(60.0, gt=0)
    llm_max_retries: int = Field(2, ge=0, le=6)
    llm_max_concurrency: int = Field(4, ge=1, le=16)
    google_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None

    jobs_mode: JobsMode = "auto"
    adzuna_app_id: str | None = None
    adzuna_app_key: SecretStr | None = None
    adzuna_base_url: str = "https://api.adzuna.com/v1/api/jobs"
    adzuna_timeout_seconds: float = Field(15.0, gt=0)
    adzuna_max_retries: int = Field(3, ge=0, le=6)
    adzuna_results_per_page: int = Field(50, ge=1, le=50)
    max_pages_per_query: int = Field(5, ge=1, le=10)
    max_api_calls_per_run: int = Field(30, ge=1, le=100)
    api_access_token: SecretStr | None = None
    require_api_auth: bool = False
    max_runs_per_hour: int = Field(12, ge=1, le=1000)

    min_relevant_postings: int = Field(30, ge=1)
    target_postings: int = Field(250, ge=10, le=1000)
    max_broaden_retries: int = Field(2, ge=0, le=2)
    max_clarification_rounds: int = Field(2, ge=1, le=3)
    max_tool_rounds: int = Field(3, ge=1, le=6)
    batch_size: int = Field(50, ge=5, le=200)
    max_postings_analysed: int = Field(1000, ge=10)
    brief_max_attempts: int = Field(2, ge=1, le=4)
    default_max_days_old: int = Field(30, ge=1, le=365)
    default_country_code: str = Field(
        "us", description="Used only when clarification never yields a usable location"
    )
    fx_rates: dict[str, float] = Field(
        default_factory=dict,
        description='Optional currency conversion rates, e.g. {"INR_USD": 0.012}.',
    )

    data_dir: Path = Path("data")
    checkpoint_backend: Literal["memory", "sqlite"] = "sqlite"

    log_level: str = "INFO"

    @field_validator("fx_rates")
    @classmethod
    def _validate_fx(cls, value: dict[str, float]) -> dict[str, float]:
        cleaned: dict[str, float] = {}
        for pair, rate in value.items():
            parts = pair.upper().split("_")
            if len(parts) != 2 or not all(len(p) == 3 and p.isalpha() for p in parts):
                raise ValueError(f"FX pair '{pair}' must look like 'INR_USD'")
            if rate <= 0:
                raise ValueError(f"FX rate for {pair} must be positive")
            cleaned["_".join(parts)] = float(rate)
        return cleaned

    @property
    def resolved_llm_provider(self) -> str:
        """`auto` uses Gemini when a key is present and falls back to the offline reasoner."""
        if self.llm_provider == "auto":
            return "google_genai" if self.google_api_key else "offline"
        return self.llm_provider

    @property
    def resolved_jobs_mode(self) -> Literal["live", "mock"]:
        if self.jobs_mode == "auto":
            return "live" if self.adzuna_credentials_present else "mock"
        return self.jobs_mode

    @property
    def adzuna_credentials_present(self) -> bool:
        return bool(self.adzuna_app_id and self.adzuna_app_key)

    @property
    def database_path(self) -> Path:
        return self.data_dir / "scout.db"

    @property
    def checkpoint_path(self) -> Path:
        return self.data_dir / "checkpoints.db"

    def validate_runtime(self) -> None:
        """Fail fast with a readable message when an explicit mode lacks credentials."""
        if self.require_api_auth and self.api_access_token is None:
            raise ConfigurationError(
                "REQUIRE_API_AUTH=true requires API_ACCESS_TOKEN. Set it in the service environment."
            )
        if self.jobs_mode == "live" and not self.adzuna_credentials_present:
            raise ConfigurationError(
                "JOBS_MODE=live requires ADZUNA_APP_ID and ADZUNA_APP_KEY. "
                "Set them in .env or use JOBS_MODE=mock for a labelled demo run."
            )
        provider = self.resolved_llm_provider
        key_by_provider = {
            "google_genai": ("GOOGLE_API_KEY", self.google_api_key),
            "openai": ("OPENAI_API_KEY", self.openai_api_key),
            "anthropic": ("ANTHROPIC_API_KEY", self.anthropic_api_key),
        }
        if provider in key_by_provider:
            env_name, secret = key_by_provider[provider]
            if secret is None:
                raise ConfigurationError(
                    f"LLM_PROVIDER={provider} requires {env_name}. "
                    "Set it in .env or use LLM_PROVIDER=offline."
                )

    def public_summary(self) -> dict[str, object]:
        """Non-secret view of the configuration for the health endpoint and UI."""
        return {
            "llm_provider": self.resolved_llm_provider,
            "llm_model": self.llm_model if self.resolved_llm_provider != "offline" else None,
            "google_api_key_present": self.google_api_key is not None,
            "jobs_mode": self.resolved_jobs_mode,
            "adzuna_credentials_present": self.adzuna_credentials_present,
            "min_relevant_postings": self.min_relevant_postings,
            "target_postings": self.target_postings,
            "max_broaden_retries": self.max_broaden_retries,
            "batch_size": self.batch_size,
            "checkpoint_backend": self.checkpoint_backend,
            "fx_pairs": sorted(self.fx_rates),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
