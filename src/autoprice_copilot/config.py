"""Application settings, read from environment variables.

There is deliberately no ``env_file``: secrets and settings come only from the
process environment. To use a local ``.env`` file, run commands with
``uv run --env-file .env ...``.
"""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

PriceModelName = Literal["baseline", "radar"]


class Settings(BaseSettings):
    """Runtime configuration. Each field maps to an upper-case environment variable."""

    # Variables for later phases (provider keys, model IDs) must not break loading.
    model_config = SettingsConfigDict(extra="ignore")

    price_model: PriceModelName = "baseline"
    listings_dir: Path = Path("data/listings")
    price_model_path: Path = Path("data/models/baseline_price_model.joblib")
