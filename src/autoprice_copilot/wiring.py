"""Composition root: the only place that picks concrete implementations.

Everything else depends on ports (for example ``PriceModel``). This module reads
``Settings`` and builds the adapter it names, so tests and future entry points can
swap implementations without touching the code that uses them.
"""

from autoprice_copilot.config import Settings
from autoprice_copilot.pricing.base import PriceModel
from autoprice_copilot.pricing.baseline import BaselinePriceModel
from autoprice_copilot.pricing.radar import AutoPriceRadarModel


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
