"""Tests for settings loaded from the environment."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from autoprice_copilot.config import Settings

SETTINGS_ENV_VARS = (
    "PRICE_MODEL",
    "LISTINGS_DIR",
    "PRICE_MODEL_PATH",
    "DEFAULT_PROVIDER",
    "NVIDIA_API_KEY",
    "NVIDIA_MODEL_ID",
    "NVIDIA_BASE_URL",
    "GOOGLE_API_KEY",
    "GEMINI_MODEL_ID",
    "LLM_TEMPERATURE",
    "SIMILAR_LISTINGS_LIMIT",
    "SIMILAR_LISTINGS_YEAR_WINDOW",
    "DOCS_DIR",
    "CHROMA_DIR",
    "EMBEDDING_MODEL_ID",
    "EMBEDDING_MODEL_REVISION",
    "EMBEDDING_QUERY_PREFIX",
    "EMBEDDING_DOCUMENT_PREFIX",
    "RAG_TOP_K",
    "RAG_MIN_SCORE",
    "RAG_CHUNK_MAX_CHARS",
)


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
    assert settings.default_provider == "nvidia_nim"
    assert settings.nvidia_api_key is None
    assert settings.nvidia_model_id is None
    assert settings.nvidia_base_url == "https://integrate.api.nvidia.com/v1"
    assert settings.google_api_key is None
    assert settings.gemini_model_id is None
    assert settings.llm_temperature == 0.0
    assert settings.similar_listings_limit == 5
    assert settings.similar_listings_year_window == 2
    assert settings.docs_dir == Path("data_docs")
    assert settings.chroma_dir == Path("data/chroma")
    assert settings.embedding_model_id == "intfloat/multilingual-e5-small"
    assert settings.embedding_model_revision == "614241f622f53c4eeff9890bdc4f31cfecc418b3"
    assert settings.embedding_query_prefix == "query: "
    assert settings.embedding_document_prefix == "passage: "
    assert settings.rag_top_k == 4
    assert 0.0 <= settings.rag_min_score <= 1.0
    assert settings.rag_chunk_max_chars == 1000


def test_default_e5_prefixes_keep_their_trailing_space(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings()

    assert settings.embedding_query_prefix.endswith(" ")
    assert settings.embedding_document_prefix.endswith(" ")


def test_rag_settings_are_read_from_environment(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("CHROMA_DIR", "elsewhere/chroma")
    clean_env.setenv("RAG_TOP_K", "2")
    clean_env.setenv("RAG_MIN_SCORE", "0.9")

    settings = Settings()

    assert settings.chroma_dir == Path("elsewhere/chroma")
    assert settings.rag_top_k == 2
    assert settings.rag_min_score == 0.9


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
    clean_env.setenv("SOME_FUTURE_PHASE_SETTING", "anything")

    assert Settings().price_model == "baseline"


def test_provider_settings_are_read_from_environment(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("DEFAULT_PROVIDER", "gemini")
    clean_env.setenv("GOOGLE_API_KEY", "fake-google-key")
    clean_env.setenv("GEMINI_MODEL_ID", "gemini-test")
    clean_env.setenv("LLM_TEMPERATURE", "0.5")

    settings = Settings()

    assert settings.default_provider == "gemini"
    assert settings.google_api_key is not None
    assert settings.google_api_key.get_secret_value() == "fake-google-key"
    assert settings.gemini_model_id == "gemini-test"
    assert settings.llm_temperature == 0.5


def test_unknown_provider_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("DEFAULT_PROVIDER", "openai")

    with pytest.raises(ValidationError):
        Settings()


def test_api_keys_never_appear_in_repr(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("NVIDIA_API_KEY", "nvidia-secret-value")
    clean_env.setenv("GOOGLE_API_KEY", "google-secret-value")

    text = repr(Settings())

    assert "nvidia-secret-value" not in text
    assert "google-secret-value" not in text


def test_empty_variables_count_as_not_set(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("NVIDIA_API_KEY", "")
    clean_env.setenv("NVIDIA_MODEL_ID", "")
    clean_env.setenv("NVIDIA_BASE_URL", "")

    settings = Settings()

    assert settings.nvidia_api_key is None
    assert settings.nvidia_model_id is None
    assert settings.nvidia_base_url == "https://integrate.api.nvidia.com/v1"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        pytest.param("LLM_TEMPERATURE", "-1", id="negative-temperature"),
        pytest.param("SIMILAR_LISTINGS_LIMIT", "0", id="zero-limit"),
        pytest.param("SIMILAR_LISTINGS_YEAR_WINDOW", "-1", id="negative-year-window"),
        pytest.param("RAG_MIN_SCORE", "1.5", id="min-score-above-one"),
        pytest.param("RAG_TOP_K", "0", id="zero-top-k"),
        pytest.param("RAG_CHUNK_MAX_CHARS", "50", id="tiny-chunks"),
    ],
)
def test_out_of_range_numbers_are_rejected(
    clean_env: pytest.MonkeyPatch, name: str, value: str
) -> None:
    clean_env.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()
