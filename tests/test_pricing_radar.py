"""Tests for the AutoPrice Radar stub."""

import pytest

from autoprice_copilot.pricing.base import PriceModel
from autoprice_copilot.pricing.radar import AutoPriceRadarModel
from autoprice_copilot.schema import CarListing


def test_radar_model_implements_the_price_model_port() -> None:
    assert isinstance(AutoPriceRadarModel(), PriceModel)


def test_radar_estimate_explains_it_is_not_connected(sample_listings: list[CarListing]) -> None:
    with pytest.raises(NotImplementedError, match="PRICE_MODEL=baseline"):
        AutoPriceRadarModel().estimate(sample_listings[0])
