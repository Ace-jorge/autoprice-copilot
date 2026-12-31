"""Application settings, read from environment variables.

There is deliberately no ``env_file``: secrets and settings come only from the
process environment. To use a local ``.env`` file, run commands with
``uv run --env-file .env ...``.
"""

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PriceModelName = Literal["baseline", "radar"]
# No embedding prefix starts with a quote; a value that does came from an env file whose
# quotes were kept (see the embedding prefix fields).
QUOTE_CHARACTERS = ('"', "'")
# The single list of LLM providers. It lives here because config cannot import providers/.
ProviderName = Literal[
    "nvidia_nim", "gemini", "openai", "anthropic", "bedrock", "vertex", "azure_foundry"
]
# With env_ignore_empty an empty FALLBACK_PROVIDER means "use the default", so turning the
# fallback off needs an explicit value.
NO_FALLBACK = "none"
FallbackProviderName = ProviderName | Literal["none"]
# OpenAI's reasoning efforts; which ones a model accepts depends on the model. With "none" the
# model does not reason, and only then does OpenAI accept a temperature (issue #36).
NO_REASONING = "none"
OpenAIReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]
# The Settings field that holds each provider's model ID (see Settings.model_id).
_MODEL_ID_FIELDS: dict[str, str] = {
    "nvidia_nim": "nvidia_model_id",
    "gemini": "gemini_model_id",
    "openai": "openai_model_id",
    "anthropic": "anthropic_model_id",
    "bedrock": "bedrock_model_id",
    "vertex": "vertex_model_id",
    "azure_foundry": "azure_foundry_model_id",
}


class Settings(BaseSettings):
    """Runtime configuration. Each field maps to an upper-case environment variable."""

    # extra="ignore": variables of other phases must not break loading.
    # env_ignore_empty: `NVIDIA_API_KEY=` (as in .env.example) means "not set", not "".
    model_config = SettingsConfigDict(extra="ignore", env_ignore_empty=True)

    price_model: PriceModelName = "baseline"
    listings_dir: Path = Path("data/listings")
    price_model_path: Path = Path("data/models/baseline_price_model.joblib")

    # Chosen by the phase 4 evaluation (docs/EVALS.md, "Decisión"); NVIDIA NIM is the fallback.
    default_provider: ProviderName = "gemini"
    nvidia_api_key: SecretStr | None = None
    nvidia_model_id: str | None = None
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    google_api_key: SecretStr | None = None
    gemini_model_id: str | None = None
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    # Nemotron answers faster without its reasoning step; phase 4 measures the trade-off.
    nvidia_enable_thinking: bool = False

    # Paid providers (phase 6; docs/PROVIDERS.md says how each was tested). No model, region or
    # project is hard-coded. AWS and Google Cloud credentials stay with their SDKs' chains.
    openai_api_key: SecretStr | None = None
    openai_model_id: str | None = None
    # None sends no effort, so each model uses its own default. A default of "none" would be
    # a 400 for the models that reject it, and an empty variable could not turn it off.
    openai_reasoning_effort: OpenAIReasoningEffort | None = None
    anthropic_api_key: SecretStr | None = None
    anthropic_model_id: str | None = None
    bedrock_model_id: str | None = None
    aws_region: str | None = None
    vertex_model_id: str | None = None
    google_cloud_project: str | None = None
    google_cloud_location: str | None = None
    azure_foundry_endpoint: str | None = None
    azure_foundry_api_key: SecretStr | None = None
    azure_foundry_model_id: str | None = None

    # Agent resilience: retries per provider and call, exponential waits, then the fallback.
    fallback_provider: FallbackProviderName = "nvidia_nim"
    llm_max_attempts: int = Field(default=3, ge=1, le=10)
    llm_retry_initial_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    llm_retry_max_seconds: float = Field(default=30.0, ge=0.0, le=300.0)
    # Every provider's SDK gets this timeout except ChatNVIDIA, which has no such parameter.
    llm_timeout_seconds: float = Field(default=60.0, gt=0.0, le=600.0)

    similar_listings_limit: int = Field(default=5, ge=1, le=20)
    similar_listings_year_window: int = Field(default=2, ge=0, le=10)

    docs_dir: Path = Path("data_docs")
    chroma_dir: Path = Path("data/chroma")
    # A local model with a pinned revision does not disappear like free LLM endpoints,
    # so unlike the LLM model IDs it has a default. Changing it means rebuilding the index.
    embedding_model_id: str = Field(default="intfloat/multilingual-e5-small", min_length=1)
    embedding_model_revision: str = Field(
        default="614241f622f53c4eeff9890bdc4f31cfecc418b3", min_length=1
    )
    # e5 models expect these prefixes, trailing space included. Leave them unset in .env:
    # a value ending in a space cannot be written so that `uv run --env-file` (which strips
    # quotes) and `docker run --env-file` (which keeps them) read it the same, and a wrong
    # prefix does not fail, it silently degrades retrieval (issue #13). Known limitation:
    # with env_ignore_empty, an empty variable means "use the default", so a model without
    # prefixes cannot be configured from the environment alone.
    embedding_query_prefix: str = "query: "
    embedding_document_prefix: str = "passage: "
    rag_top_k: int = Field(default=4, ge=1, le=20)
    # Calibrated with scripts/check_retrieval.py (see docs/DATOS.md); higher = stricter.
    rag_min_score: float = Field(default=0.85, ge=0.0, le=1.0)
    rag_chunk_max_chars: int = Field(default=1000, ge=200, le=4000)

    # Streamlit demo on a public host (phase 12). Questions one browser session may ask;
    # None means no limit, so local and Docker runs do not change. The public host sets it.
    demo_question_limit: int | None = Field(default=None, ge=1, le=1000)
    # Build missing listings, price model and document index at startup, for hosts that
    # never run the Dockerfile (Streamlit Community Cloud). Off: elsewhere it is explicit.
    demo_build_missing_data: bool = False

    def model_id(self, provider: str) -> str | None:
        """The configured model ID of ``provider`` (``None`` if it is not set).

        Raises ``ValueError`` if ``provider`` is not a known provider.
        """
        field = _MODEL_ID_FIELDS.get(provider)
        if field is None:
            raise ValueError(f"Unsupported provider: {provider!r}")
        return getattr(self, field)

    @field_validator("embedding_query_prefix", "embedding_document_prefix")
    @classmethod
    def _prefix_is_not_quoted(cls, value: str, info: ValidationInfo) -> str:
        # Fail at startup: a quoted prefix silently shifts the scores (covered ones down,
        # uncovered ones up), which breaks "I don't know" without any error.
        if value.startswith(QUOTE_CHARACTERS):
            name = (info.field_name or "").upper()
            raise ValueError(
                f"{name} starts with a quote: {value!r}. `docker run --env-file` passes "
                f"quotes literally. Remove the quotes or delete the {name} line from .env "
                f"(the default already includes the trailing space the model needs)."
            )
        return value

    @model_validator(mode="after")
    def _fallback_differs_from_default(self) -> Self:
        if self.fallback_provider == self.default_provider:
            raise ValueError(
                f"FALLBACK_PROVIDER cannot be the same as DEFAULT_PROVIDER "
                f"({self.default_provider!r}): set FALLBACK_PROVIDER to another provider "
                f"or to {NO_FALLBACK!r}."
            )
        return self
