"""Tests for picking the price model from settings."""

from pathlib import Path

import pytest

from autoprice_copilot.config import Settings
from autoprice_copilot.pricing.base import PriceModelNotAvailableError
from autoprice_copilot.pricing.baseline import BaselinePriceModel
from autoprice_copilot.pricing.radar import AutoPriceRadarModel
from autoprice_copilot.schema import CarListing
from autoprice_copilot.wiring import build_price_model


def test_radar_setting_builds_the_radar_stub() -> None:
    model = build_price_model(Settings(price_model="radar"))

    assert isinstance(model, AutoPriceRadarModel)


def test_baseline_setting_loads_the_trained_model(
    tmp_path: Path, trained_baseline: BaselinePriceModel, sample_listings: list[CarListing]
) -> None:
    path = tmp_path / "baseline.joblib"
    trained_baseline.save(path)

    model = build_price_model(Settings(price_model="baseline", price_model_path=path))

    assert isinstance(model, BaselinePriceModel)
    assert model.estimate(sample_listings[0]).estimated_price > 0


def test_baseline_setting_without_trained_model_fails_with_instructions(tmp_path: Path) -> None:
    settings = Settings(price_model="baseline", price_model_path=tmp_path / "missing.joblib")

    with pytest.raises(PriceModelNotAvailableError, match="train_price_model.py"):
        build_price_model(settings)
