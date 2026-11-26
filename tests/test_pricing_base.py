"""Tests for the PriceEstimate contract of the price model port."""

from typing import Any

import pytest
from pydantic import ValidationError

from autoprice_copilot.pricing.base import PriceEstimate


def estimate_fields(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "estimated_price": 20_000.0,
        "min_price": 18_000.0,
        "max_price": 23_000.0,
        "currency": "USD",
        "model_name": "test-model",
    }
    data.update(overrides)
    return data


def test_estimate_accepts_range_that_contains_the_price() -> None:
    estimate = PriceEstimate(**estimate_fields())

    assert estimate.min_price <= estimate.estimated_price <= estimate.max_price


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"min_price": 21_000.0}, id="min-above-estimate"),
        pytest.param({"max_price": 19_000.0}, id="max-below-estimate"),
        pytest.param({"estimated_price": 0.0}, id="zero-estimate"),
        pytest.param({"max_price": float("inf")}, id="infinite-max"),
        pytest.param({"currency": "EUR"}, id="unknown-currency"),
        pytest.param({"model_name": " "}, id="blank-model-name"),
    ],
)
def test_estimate_rejects_invalid_values(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        PriceEstimate(**estimate_fields(**overrides))
