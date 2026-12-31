"""Tests for settings loaded from the environment."""

import re
from pathlib import Path
from typing import get_args

import pytest
from fakes import SETTINGS_ENV_VARS
from pydantic import ValidationError

from autoprice_copilot.config import QUOTE_CHARACTERS, ProviderName, Settings

# The settings of the paid providers (phase 6), with an example value for each.
NEW_PROVIDER_FIELDS = {
    "openai_api_key": "fake-openai-key",
    "openai_model_id": "gpt-fake",
    "anthropic_api_key": "fake-anthropic-key",
    "anthropic_model_id": "claude-fake",
    "bedrock_model_id": "anthropic.claude-fake-v1:0",
    "aws_region": "us-east-1",
    "vertex_model_id": "gemini-fake",
    "google_cloud_project": "fake-project",
    "google_cloud_location": "us-central1",
    "azure_foundry_endpoint": "https://fake.services.ai.azure.com/openai/v1",
    "azure_foundry_api_key": "fake-azure-key",
    "azure_foundry_model_id": "fake-deployment",
}
SECRET_FIELDS = {"openai_api_key", "anthropic_api_key", "azure_foundry_api_key"}
ENV_EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"
ENV_ASSIGNMENT = re.compile(r"(?P<name>[A-Z][A-Z0-9_]*)=(?P<value>.*)")
ENV_COMMENT_PREFIX = "#"
INLINE_COMMENT = " #"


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
    assert settings.default_provider == "gemini"
    assert settings.nvidia_api_key is None
    assert settings.nvidia_model_id is None
    assert settings.nvidia_base_url == "https://integrate.api.nvidia.com/v1"
    assert settings.google_api_key is None
    assert settings.gemini_model_id is None
    assert settings.llm_temperature == 0.0
    assert settings.nvidia_enable_thinking is False
    assert settings.fallback_provider == "nvidia_nim"
    assert settings.llm_max_attempts == 3
    assert settings.llm_retry_initial_seconds == 2.0
    assert settings.llm_retry_max_seconds == 30.0
    assert settings.llm_timeout_seconds == 60.0
    assert settings.similar_listings_limit == 5
    assert settings.similar_listings_year_window == 2
    assert settings.docs_dir == Path("data_docs")
    assert settings.chroma_dir == Path("data/chroma")
    assert settings.embedding_model_id == "intfloat/multilingual-e5-small"
    assert settings.embedding_model_revision == "614241f622f53c4eeff9890bdc4f31cfecc418b3"
    assert settings.embedding_query_prefix == "query: "
    assert settings.embedding_document_prefix == "passage: "
    assert settings.rag_top_k == 4
    assert settings.rag_min_score == 0.85
    assert settings.rag_chunk_max_chars == 1000
    assert settings.demo_question_limit is None
    assert settings.demo_build_missing_data is False
    for name in NEW_PROVIDER_FIELDS:
        assert getattr(settings, name) is None, name


def test_default_e5_prefixes_keep_their_trailing_space(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings()

    assert settings.embedding_query_prefix.endswith(" ")
    assert settings.embedding_document_prefix.endswith(" ")


def test_quoted_query_prefix_is_rejected_naming_docker_env_file(
    clean_env: pytest.MonkeyPatch,
) -> None:
    # What `docker run --env-file` passes for EMBEDDING_QUERY_PREFIX="query: ".
    clean_env.setenv("EMBEDDING_QUERY_PREFIX", '"query: "')

    with pytest.raises(ValidationError, match="EMBEDDING_QUERY_PREFIX") as error:
        Settings()

    assert "--env-file" in str(error.value)
    assert "'\"query: \"'" in str(error.value)


def test_single_quoted_document_prefix_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("EMBEDDING_DOCUMENT_PREFIX", "'passage: '")

    with pytest.raises(ValidationError, match="EMBEDDING_DOCUMENT_PREFIX starts with a quote"):
        Settings()


def test_unquoted_custom_prefix_is_accepted_with_its_trailing_space(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("EMBEDDING_QUERY_PREFIX", "consulta: ")

    settings = Settings()

    assert settings.embedding_query_prefix == "consulta: "


def test_demo_settings_are_read_from_environment(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("DEMO_QUESTION_LIMIT", "10")
    clean_env.setenv("DEMO_BUILD_MISSING_DATA", "true")

    settings = Settings()

    assert settings.demo_question_limit == 10
    assert settings.demo_build_missing_data is True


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
    clean_env.setenv("FALLBACK_PROVIDER", "nvidia_nim")
    clean_env.setenv("GOOGLE_API_KEY", "fake-google-key")
    clean_env.setenv("GEMINI_MODEL_ID", "gemini-test")
    clean_env.setenv("LLM_TEMPERATURE", "0.5")

    settings = Settings()

    assert settings.default_provider == "gemini"
    assert settings.fallback_provider == "nvidia_nim"
    assert settings.google_api_key is not None
    assert settings.google_api_key.get_secret_value() == "fake-google-key"
    assert settings.gemini_model_id == "gemini-test"
    assert settings.llm_temperature == 0.5


def test_unknown_provider_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("DEFAULT_PROVIDER", "mistral")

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
        pytest.param("DEMO_QUESTION_LIMIT", "0", id="zero-question-limit"),
    ],
)
def test_out_of_range_numbers_are_rejected(
    clean_env: pytest.MonkeyPatch, name: str, value: str
) -> None:
    clean_env.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


def test_agent_resilience_settings_are_read_from_environment(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("LLM_MAX_ATTEMPTS", "5")
    clean_env.setenv("LLM_RETRY_INITIAL_SECONDS", "1.5")
    clean_env.setenv("LLM_RETRY_MAX_SECONDS", "10")
    clean_env.setenv("LLM_TIMEOUT_SECONDS", "20")
    clean_env.setenv("NVIDIA_ENABLE_THINKING", "true")

    settings = Settings()

    assert settings.llm_max_attempts == 5
    assert settings.llm_retry_initial_seconds == 1.5
    assert settings.llm_retry_max_seconds == 10.0
    assert settings.llm_timeout_seconds == 20.0
    assert settings.nvidia_enable_thinking is True


def test_fallback_equal_to_default_provider_says_what_to_set(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("DEFAULT_PROVIDER", "nvidia_nim")

    with pytest.raises(
        ValidationError, match="set FALLBACK_PROVIDER to another provider or to 'none'"
    ):
        Settings()


def test_fallback_none_turns_the_fallback_off(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("DEFAULT_PROVIDER", "gemini")
    clean_env.setenv("FALLBACK_PROVIDER", "none")

    assert Settings().fallback_provider == "none"


def test_unknown_fallback_provider_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("FALLBACK_PROVIDER", "mistral")

    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize(("field", "value"), NEW_PROVIDER_FIELDS.items())
def test_new_provider_settings_are_read_from_environment(
    clean_env: pytest.MonkeyPatch, field: str, value: str
) -> None:
    clean_env.setenv(field.upper(), value)

    setting = getattr(Settings(), field)

    plain = setting.get_secret_value() if field in SECRET_FIELDS else setting
    assert plain == value


def test_new_provider_keys_never_appear_in_repr(clean_env: pytest.MonkeyPatch) -> None:
    for field in SECRET_FIELDS:
        clean_env.setenv(field.upper(), NEW_PROVIDER_FIELDS[field])

    text = repr(Settings())

    for field in SECRET_FIELDS:
        assert NEW_PROVIDER_FIELDS[field] not in text


@pytest.mark.parametrize("provider", get_args(ProviderName))
def test_default_provider_accepts_every_provider_name(
    clean_env: pytest.MonkeyPatch, provider: str
) -> None:
    clean_env.setenv("DEFAULT_PROVIDER", provider)
    clean_env.setenv("FALLBACK_PROVIDER", "none")

    assert Settings().default_provider == provider


@pytest.mark.parametrize(
    ("provider", "field"),
    [
        ("nvidia_nim", "nvidia_model_id"),
        ("gemini", "gemini_model_id"),
        ("openai", "openai_model_id"),
        ("anthropic", "anthropic_model_id"),
        ("bedrock", "bedrock_model_id"),
        ("vertex", "vertex_model_id"),
        ("azure_foundry", "azure_foundry_model_id"),
    ],
)
def test_model_id_returns_the_model_of_each_provider(
    clean_env: pytest.MonkeyPatch, provider: str, field: str
) -> None:
    settings = Settings(**{field: f"model-of-{provider}"})

    assert settings.model_id(provider) == f"model-of-{provider}"


def test_every_provider_name_has_a_model_id_setting(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings()

    assert all(settings.model_id(provider) is None for provider in get_args(ProviderName))


@pytest.mark.parametrize("value", [None, ""], ids=["not-set", "empty"])
def test_openai_reasoning_effort_is_unset_by_default(
    clean_env: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is not None:
        clean_env.setenv("OPENAI_REASONING_EFFORT", value)

    assert Settings().openai_reasoning_effort is None


@pytest.mark.parametrize("value", ["none", "low", "max"])
def test_openai_reasoning_effort_is_read_from_environment(
    clean_env: pytest.MonkeyPatch, value: str
) -> None:
    clean_env.setenv("OPENAI_REASONING_EFFORT", value)

    assert Settings().openai_reasoning_effort == value


def test_unknown_openai_reasoning_effort_is_rejected_with_the_valid_ones(
    clean_env: pytest.MonkeyPatch,
) -> None:
    clean_env.setenv("OPENAI_REASONING_EFFORT", "off")

    with pytest.raises(ValidationError, match=r"openai_reasoning_effort\s.*'none'.*'max'"):
        Settings()


def test_model_id_of_an_unknown_provider_is_rejected(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="Unsupported provider: 'mistral'"):
        Settings().model_id("mistral")


def _env_example_assignments() -> list[str]:
    lines = ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line.strip() and not line.startswith(ENV_COMMENT_PREFIX)]


def _reads_differently_with_uv_and_docker(value: str) -> bool:
    """`uv run --env-file` removes quotes, trims spaces and drops ` #` comments;
    `docker run --env-file` keeps the value literally. Only plain values agree."""
    has_quotes = any(quote in value for quote in QUOTE_CHARACTERS)
    return has_quotes or value != value.strip() or INLINE_COMMENT in value


def test_env_example_values_read_the_same_with_uv_and_docker() -> None:
    problems = []

    for line in _env_example_assignments():
        assignment = ENV_ASSIGNMENT.fullmatch(line)
        if assignment is None:
            problems.append(f"not NAME=value: {line!r}")
        elif _reads_differently_with_uv_and_docker(assignment["value"]):
            problems.append(assignment["name"])

    assert problems == [], (
        "These .env.example entries would read differently in uv and Docker (use plain "
        f"NAME=value: no quotes, no surrounding spaces, no ' #' comment): {problems}"
    )
