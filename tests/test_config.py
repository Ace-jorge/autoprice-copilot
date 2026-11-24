"""Tests for settings loaded from the environment."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from autoprice_copilot.config import Settings

SETTINGS_ENV_VARS = ("PRICE_MODEL", "LISTINGS_DIR", "PRICE_MODEL_PATH")


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Remove settings variables the developer may have exported in their shell."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_settings_have_defaults_when_environment_is_empty(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings()

    assert settings.price_model == "baseline"
    assert settings.listings_dir == Path("data/listings")
    assert settings.price_model_path == Path("data/models/baseline_price_model.joblib")


def test_settings_are_read_from_environment(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("PRICE_MODEL", "radar")
    clean_env.setenv("LISTINGS_DIR", "elsewhere/listings")
    clean_env.setenv("PRICE_MODEL_PATH", "elsewhere/model.joblib")

    settings = Settings()

    assert settings.price_model == "radar"
    assert settings.listings_dir == Path("elsewhere/listings")
    assert settings.price_model_path == Path("elsewhere/model.joblib")


def test_unknown_price_model_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("PRICE_MODEL", "xgboost")

    with pytest.raises(ValidationError):
        Settings()


def test_unrelated_environment_variables_are_ignored(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("NVIDIA_API_KEY", "not-a-real-key")

    assert Settings().price_model == "baseline"
