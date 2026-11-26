"""Tests for the CarFeatures and CarListing schema."""

import datetime
from typing import Any

import pytest
from pydantic import ValidationError

from autoprice_copilot.schema import CarFeatures, CarListing

CURRENT_YEAR = datetime.date.today().year


def required_fields(**overrides: Any) -> dict[str, Any]:
    """Return a valid payload with only the required fields, applying overrides."""
    data: dict[str, Any] = {
        "make": "Nissan",
        "model": "Versa",
        "year": 2019,
        "mileage_km": 45_000,
        "transmission": "automatic",
        "price": 12_500.0,
        "currency": "USD",
        "source": "test-dataset",
    }
    data.update(overrides)
    return data


def feature_fields(**overrides: Any) -> dict[str, Any]:
    """Return a valid CarFeatures payload (no price, currency or source)."""
    data = required_fields(**overrides)
    for listing_only in ("price", "currency", "source"):
        data.pop(listing_only, None)
    return data


def test_valid_full_listing_keeps_values() -> None:
    listing = CarListing(
        **required_fields(
            version="Advance",
            fuel_type="gasoline",
            city="Guadalajara",
            cosmetic_condition="good",
        )
    )

    assert listing.make == "Nissan"
    assert listing.model == "Versa"
    assert listing.version == "Advance"
    assert listing.year == 2019
    assert listing.mileage_km == 45_000
    assert listing.transmission == "automatic"
    assert listing.fuel_type == "gasoline"
    assert listing.city == "Guadalajara"
    assert listing.cosmetic_condition == "good"
    assert listing.price == 12_500.0
    assert listing.currency == "USD"
    assert listing.source == "test-dataset"


def test_optional_fields_default_to_none() -> None:
    listing = CarListing(**required_fields())

    assert listing.version is None
    assert listing.fuel_type is None
    assert listing.city is None
    assert listing.cosmetic_condition is None


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_optional_string_becomes_none(blank: str) -> None:
    listing = CarListing(
        **required_fields(
            version=blank,
            fuel_type=blank,
            city=blank,
            cosmetic_condition=blank,
        )
    )

    assert listing.version is None
    assert listing.fuel_type is None
    assert listing.city is None
    assert listing.cosmetic_condition is None


def test_strings_are_stripped() -> None:
    listing = CarListing(**required_fields(make="  Nissan ", city=" Monterrey "))

    assert listing.make == "Nissan"
    assert listing.city == "Monterrey"


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"mileage_km": 0}, id="zero-mileage"),
        pytest.param({"year": 1900}, id="min-year"),
        pytest.param({"year": CURRENT_YEAR + 1}, id="next-model-year"),
        pytest.param({"transmission": "manual"}, id="manual"),
        pytest.param({"transmission": "other"}, id="other-transmission"),
        pytest.param({"currency": "MXN"}, id="mxn"),
    ],
)
def test_boundary_values_are_accepted(overrides: dict[str, Any]) -> None:
    CarListing(**required_fields(**overrides))


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"transmission": "cvt"}, id="unknown-transmission"),
        pytest.param({"currency": "EUR"}, id="unknown-currency"),
        pytest.param({"mileage_km": -1}, id="negative-mileage"),
        pytest.param({"price": 0}, id="zero-price"),
        pytest.param({"price": -100}, id="negative-price"),
        pytest.param({"price": float("inf")}, id="infinite-price"),
        pytest.param({"price": float("nan")}, id="nan-price"),
        pytest.param({"year": 1899}, id="year-too-old"),
        pytest.param({"year": CURRENT_YEAR + 2}, id="year-too-new"),
        pytest.param({"make": ""}, id="empty-make"),
        pytest.param({"make": "   "}, id="blank-make"),
        pytest.param({"model": ""}, id="empty-model"),
        pytest.param({"source": ""}, id="empty-source"),
        pytest.param({"odometer": 1000}, id="extra-raw-column"),
    ],
)
def test_invalid_values_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CarListing(**required_fields(**overrides))


def test_missing_required_field_is_rejected() -> None:
    data = required_fields()
    del data["price"]

    with pytest.raises(ValidationError):
        CarListing(**data)


def test_listing_is_immutable() -> None:
    listing = CarListing(**required_fields())

    with pytest.raises(ValidationError):
        listing.price = 1.0  # type: ignore[misc]


def test_equal_listings_have_equal_hashes() -> None:
    first = CarListing(**required_fields())
    second = CarListing(**required_fields())

    assert first == second
    assert hash(first) == hash(second)


def test_round_trip_through_dict() -> None:
    listing = CarListing(**required_fields(city="Puebla"))

    assert CarListing.model_validate(listing.model_dump()) == listing


def test_features_are_valid_without_price_currency_or_source() -> None:
    features = CarFeatures(**feature_fields())

    assert features.make == "Nissan"
    assert features.mileage_km == 45_000
    assert features.version is None


@pytest.mark.parametrize(
    "listing_only_field",
    [
        pytest.param({"price": 12_500.0}, id="price"),
        pytest.param({"currency": "USD"}, id="currency"),
        pytest.param({"source": "test-dataset"}, id="source"),
    ],
)
def test_features_reject_listing_only_fields(listing_only_field: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CarFeatures(**feature_fields(), **listing_only_field)


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"year": 1899}, id="year-too-old"),
        pytest.param({"year": CURRENT_YEAR + 2}, id="year-too-new"),
        pytest.param({"mileage_km": -1}, id="negative-mileage"),
        pytest.param({"transmission": "cvt"}, id="unknown-transmission"),
        pytest.param({"make": "  "}, id="blank-make"),
    ],
)
def test_features_apply_the_same_validation_rules(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CarFeatures(**feature_fields(**overrides))


def test_features_turn_blank_optionals_into_none() -> None:
    features = CarFeatures(
        **feature_fields(version=" ", fuel_type="", city=" ", cosmetic_condition="")
    )

    assert features.version is None
    assert features.fuel_type is None
    assert features.city is None
    assert features.cosmetic_condition is None


def test_listing_is_a_car_features() -> None:
    listing = CarListing(**required_fields())

    assert isinstance(listing, CarFeatures)
