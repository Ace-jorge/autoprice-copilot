"""Tests for the estimate_price tool logic."""

from typing import Any

import pytest
from fakes import FailingPriceModel, FakePriceModel

from autoprice_copilot.pricing.base import PriceModelNotAvailableError
from autoprice_copilot.pricing.baseline import BaselinePriceModel
from autoprice_copilot.schema import CarFeatures
from autoprice_copilot.tools.models import EstimatePriceInput, PriceEstimateResult, ToolError
from autoprice_copilot.tools.pricing import US_PROXY_NOTE, estimate_price

CAMRY: dict[str, Any] = {
    "make": "Toyota",
    "model": "Camry",
    "year": 2018,
    "mileage_km": 80_000,
    "transmission": "automatic",
}


def test_estimate_price_returns_range_and_currency_from_price_model() -> None:
    result = estimate_price(FakePriceModel(), EstimatePriceInput(**CAMRY))

    assert isinstance(result, PriceEstimateResult)
    assert (result.min_price, result.estimated_price, result.max_price) == (17_000, 20_000, 23_000)
    assert result.currency == "USD"
    assert result.model_name == "fake-price-model"


def test_estimate_price_passes_the_car_to_the_port_as_car_features() -> None:
    price_model = FakePriceModel()

    estimate_price(price_model, EstimatePriceInput(**CAMRY, fuel_type=" Gasoline "))

    assert price_model.received == [CarFeatures(**CAMRY, fuel_type="gasoline")]


def test_estimate_price_adds_the_us_proxy_note_only_for_usd() -> None:
    usd = estimate_price(FakePriceModel("USD"), EstimatePriceInput(**CAMRY))
    mxn = estimate_price(FakePriceModel("MXN"), EstimatePriceInput(**CAMRY))

    assert isinstance(usd, PriceEstimateResult) and usd.data_note == US_PROXY_NOTE
    assert isinstance(mxn, PriceEstimateResult) and mxn.data_note is None


def test_estimate_price_rejects_impossible_year_with_structured_error() -> None:
    result = estimate_price(FakePriceModel(), EstimatePriceInput(**CAMRY | {"year": 1850}))

    assert isinstance(result, ToolError)
    assert result.error_code == "invalid_input"
    assert "year" in result.message


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(NotImplementedError("Radar is not connected"), id="radar-stub"),
        pytest.param(PriceModelNotAvailableError("No price model"), id="not-trained"),
    ],
)
def test_estimate_price_reports_unavailable_price_model(error: Exception) -> None:
    result = estimate_price(FailingPriceModel(error), EstimatePriceInput(**CAMRY))

    assert isinstance(result, ToolError)
    assert result.error_code == "price_model_unavailable"
    assert str(error) in result.message


def test_estimate_price_works_with_the_real_baseline(trained_baseline: BaselinePriceModel) -> None:
    result = estimate_price(trained_baseline, EstimatePriceInput(**CAMRY))

    assert isinstance(result, PriceEstimateResult)
    assert result.currency == "USD"
    assert result.min_price <= result.estimated_price <= result.max_price


def test_every_estimate_input_field_exists_in_car_features() -> None:
    assert set(EstimatePriceInput.model_fields) <= set(CarFeatures.model_fields)
