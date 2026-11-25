"""Composition root: the only place that picks concrete implementations.

Everything else depends on ports (``PriceModel``, ``get_chat_model``). This module reads
``Settings`` and builds the adapters it names, so tests and entry points can swap
implementations without touching the code that uses them.
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from autoprice_copilot.config import ProviderName, Settings
from autoprice_copilot.data.storage import load_all_listings
from autoprice_copilot.pricing.base import PriceModel
from autoprice_copilot.pricing.baseline import BaselinePriceModel
from autoprice_copilot.pricing.radar import AutoPriceRadarModel
from autoprice_copilot.providers.factory import get_chat_model
from autoprice_copilot.tools.langchain_tools import build_langchain_tools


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


def build_tools(settings: Settings) -> list[BaseTool]:
    """Build the function-calling tools with the configured price model and listings.

    Raises ``ListingsNotAvailableError`` at startup if the listings were never downloaded.
    """
    return build_langchain_tools(
        price_model=build_price_model(settings),
        listings=load_all_listings(settings.listings_dir),
        similar_listings_limit=settings.similar_listings_limit,
        similar_listings_year_window=settings.similar_listings_year_window,
    )
