"""Application settings, read from environment variables.

There is deliberately no ``env_file``: secrets and settings come only from the
process environment. To use a local ``.env`` file, run commands with
``uv run --env-file .env ...``.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PriceModelName = Literal["baseline", "radar"]
# The single list of LLM providers. It lives here because config cannot import providers/.
ProviderName = Literal["nvidia_nim", "gemini"]


class Settings(BaseSettings):
    """Runtime configuration. Each field maps to an upper-case environment variable."""

    # extra="ignore": variables of other phases must not break loading.
    # env_ignore_empty: `NVIDIA_API_KEY=` (as in .env.example) means "not set", not "".
    model_config = SettingsConfigDict(extra="ignore", env_ignore_empty=True)

    price_model: PriceModelName = "baseline"
    listings_dir: Path = Path("data/listings")
    price_model_path: Path = Path("data/models/baseline_price_model.joblib")

    default_provider: ProviderName = "nvidia_nim"
    nvidia_api_key: SecretStr | None = None
    nvidia_model_id: str | None = None
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    google_api_key: SecretStr | None = None
    gemini_model_id: str | None = None
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)

    similar_listings_limit: int = Field(default=5, ge=1, le=20)
    similar_listings_year_window: int = Field(default=2, ge=0, le=10)
