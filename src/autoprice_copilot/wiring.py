"""Composition root: the only place that picks concrete implementations.

Everything else depends on ports (``PriceModel``, ``Retriever``, ``get_chat_model``). It reads
``Settings`` and builds the adapters it names, so tests and entry points can swap
implementations without touching the code that uses them.
"""

from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from autoprice_copilot.agent.copilot import CopilotAgent
from autoprice_copilot.agent.resilience import RetryPolicy
from autoprice_copilot.config import NO_FALLBACK, ProviderName, Settings
from autoprice_copilot.data.storage import load_all_listings
from autoprice_copilot.pricing.base import PriceModel
from autoprice_copilot.pricing.baseline import BaselinePriceModel
from autoprice_copilot.pricing.radar import AutoPriceRadarModel
from autoprice_copilot.providers.factory import ProviderNotConfiguredError, get_chat_model
from autoprice_copilot.rag.base import Embedder, Retriever
from autoprice_copilot.rag.chroma_store import ChromaRetriever
from autoprice_copilot.rag.embeddings import SentenceTransformerEmbedder
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
from autoprice_copilot.tools.toolbox import Toolbox


def build_price_model(settings: Settings) -> PriceModel:
    """Build the price model selected by ``PRICE_MODEL``.

    Raises ``PriceModelNotAvailableError`` at startup if the baseline was never trained,
    and ``ValueError`` if ``PRICE_MODEL`` names a model this function does not know.
    """
    if settings.price_model == "radar":
        return AutoPriceRadarModel()
    if settings.price_model == "baseline":
        return BaselinePriceModel.load(settings.price_model_path)
    raise ValueError(f"Unsupported price model: {settings.price_model!r}")


def build_chat_model(settings: Settings, provider: ProviderName | None = None) -> BaseChatModel:
    """Build the chat model of ``provider``, or of ``DEFAULT_PROVIDER`` if none is given."""
    return get_chat_model(provider or settings.default_provider, settings)


def build_embedder(settings: Settings) -> Embedder:
    """Load the local embedding model (downloaded to the Hugging Face cache the first time)."""
    return SentenceTransformerEmbedder(
        model_id=settings.embedding_model_id,
        revision=settings.embedding_model_revision,
        query_prefix=settings.embedding_query_prefix,
        document_prefix=settings.embedding_document_prefix,
    )


def build_retriever(settings: Settings) -> Retriever:
    """Build the document retriever over the Chroma index in ``CHROMA_DIR``.

    Raises ``RetrieverNotAvailableError`` if the index is missing, empty or was built with
    another embedding model.
    """
    return ChromaRetriever(
        chroma_dir=settings.chroma_dir,
        embedder=build_embedder(settings),
        embedding_model_id=settings.embedding_model_id,
        embedding_model_revision=settings.embedding_model_revision,
        top_k=settings.rag_top_k,
    )


def build_toolbox(settings: Settings) -> Toolbox:
    """Build the tools' dependencies: the configured price model, listings and docs.

    Fails at startup, with the command to run, if the price model was never trained
    (``PriceModelNotAvailableError``), the listings were never downloaded
    (``ListingsNotAvailableError``) or the document index was never built
    (``RetrieverNotAvailableError``).
    """
    return Toolbox(
        price_model=build_price_model(settings),
        listings=load_all_listings(settings.listings_dir),
        similar_listings_limit=settings.similar_listings_limit,
        similar_listings_year_window=settings.similar_listings_year_window,
        retriever=build_retriever(settings),
        docs_min_score=settings.rag_min_score,
    )


def build_tools(settings: Settings) -> list[BaseTool]:
    """Build the function-calling tools over ``build_toolbox`` (same startup errors)."""
    return build_langchain_tools(build_toolbox(settings))


def build_retry_policy(settings: Settings) -> RetryPolicy:
    """Attempts per provider and the exponential waits between them."""
    return RetryPolicy(
        max_attempts=settings.llm_max_attempts,
        initial_wait_seconds=settings.llm_retry_initial_seconds,
        max_wait_seconds=settings.llm_retry_max_seconds,
    )


def build_agent(
    settings: Settings, providers: Sequence[ProviderName] | None = None
) -> CopilotAgent:
    """Build the agent with ``providers`` in order, or ``DEFAULT_PROVIDER`` + its fallback.

    Passing ``providers=["gemini"]`` gives that provider alone, without fallback: the
    evaluation needs it so one provider's metrics never include the other's answers.
    Raises ``ProviderNotConfiguredError`` at startup if a provider's key or model is missing,
    and ``ValueError`` for an empty ``providers`` list.
    """
    if providers is not None and not providers:
        raise ValueError("build_agent needs at least one provider, or None for the defaults")
    names = list(providers) if providers is not None else default_providers(settings)
    chat_models = []
    for position, name in enumerate(names):
        try:
            chat_models.append((name, build_chat_model(settings, name)))
        except ProviderNotConfiguredError as error:
            if providers or position == 0:
                raise
            raise ProviderNotConfiguredError(
                f"{error} To run without a fallback, set FALLBACK_PROVIDER={NO_FALLBACK}."
            ) from error
    return CopilotAgent(chat_models, build_tools(settings), build_retry_policy(settings))


def default_providers(settings: Settings) -> list[ProviderName]:
    """``DEFAULT_PROVIDER`` followed by ``FALLBACK_PROVIDER`` unless it is ``none``."""
    if settings.fallback_provider == NO_FALLBACK:
        return [settings.default_provider]
    return [settings.default_provider, settings.fallback_provider]
