"""Placeholder for the AutoPrice Radar price model.

AutoPrice Radar is a separate ML project that does not have data or a model yet.
This class is where its real model will be connected; until then it is selectable
with ``PRICE_MODEL=radar`` but every estimate fails with a clear message.
"""

from autoprice_copilot.pricing.base import PriceEstimate
from autoprice_copilot.schema import CarFeatures

RADAR_NOT_CONNECTED_MESSAGE = (
    "The AutoPrice Radar model is not connected yet; set PRICE_MODEL=baseline to use "
    "the baseline model."
)


class AutoPriceRadarModel:
    """Stub of the future AutoPrice Radar model. Implements the ``PriceModel`` port."""

    def estimate(self, features: CarFeatures) -> PriceEstimate:
        """Always raises ``NotImplementedError``: the Radar model does not exist yet."""
        raise NotImplementedError(RADAR_NOT_CONNECTED_MESSAGE)
