"""Tests for the search_similar_listings tool logic."""

from typing import Any

import pytest

from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.listings import search_similar_listings
from autoprice_copilot.tools.models import SimilarListingsInput

LIMIT = 5
YEAR_WINDOW = 2


def listing(make: str, model: str, year: int, **overrides: Any) -> CarListing:
    fields: dict[str, Any] = {
        "make": make,
        "model": model,
        "year": year,
        "mileage_km": 50_000,
        "transmission": "automatic",
        "price": 20_000.0,
        "currency": "USD",
        "source": "test",
    }
    return CarListing(**fields | overrides)


def search(listings: list[CarListing], limit: int = LIMIT, **request: Any) -> Any:
    return search_similar_listings(
        listings, SimilarListingsInput(**request), limit=limit, year_window=YEAR_WINDOW
    )


def models_found(listings: list[CarListing], **request: Any) -> list[str]:
    return [found.model for found in search(listings, **request).listings]


def test_make_matches_regardless_of_case() -> None:
    listings = [listing("Toyota", "Camry", 2018)]

    assert models_found(listings, make="TOYOTA", model="camry", year=2018) == ["Camry"]


def test_model_matches_when_listing_adds_a_version() -> None:
    listings = [listing("Toyota", "Highlander SE", 2018), listing("Toyota", "Highlander XLE", 2018)]

    found = models_found(listings, make="Toyota", model="Highlander", year=2018)

    assert sorted(found) == ["Highlander SE", "Highlander XLE"]


@pytest.mark.parametrize(
    ("requested", "listed", "matches"),
    [
        pytest.param("RS", "Versa", False, id="no-substring-match"),
        pytest.param("F-150", "F-150 XLT", True, id="hyphenated"),
        pytest.param("F 150", "F-150 XLT", True, id="space-instead-of-hyphen"),
        pytest.param("Grand Cherokee", "Cherokee", False, id="all-words-required"),
    ],
)
def test_model_matches_whole_words_only(requested: str, listed: str, matches: bool) -> None:
    listings = [listing("Brand", listed, 2018)]

    found = models_found(listings, make="Brand", model=requested, year=2018)

    assert (found == [listed]) is matches


@pytest.mark.parametrize(
    ("make", "model"),
    [
        pytest.param("Toyota", "---", id="model-without-letters-or-digits"),
        pytest.param("?", "?", id="make-and-model-without-letters-or-digits"),
    ],
)
def test_input_without_letters_or_digits_matches_nothing(make: str, model: str) -> None:
    listings = [listing("Toyota", "Camry", 2018), listing("Honda", "Civic", 2018)]

    result = search(listings, make=make, model=model, year=2018)

    assert result.total_matches == 0
    assert result.listings == []
    assert result.median_price is None


def test_year_window_and_transmission_filter_listings() -> None:
    listings = [
        listing("Honda", "Civic", 2016),
        listing("Honda", "Civic", 2019, transmission="manual"),
        listing("Honda", "Civic", 2021),
        listing("Honda", "Civic", 2022),
    ]

    assert models_found(listings, make="Honda", model="Civic", year=2019) == ["Civic"] * 2
    found = search(listings, make="Honda", model="Civic", year=2019, transmission="manual")
    assert [item.year for item in found.listings] == [2019]


def test_results_are_sorted_by_year_then_mileage_gap() -> None:
    listings = [
        listing("Ford", "Focus", 2019, mileage_km=10_000),
        listing("Ford", "Focus", 2018, mileage_km=90_000),
        listing("Ford", "Focus", 2018, mileage_km=60_000),
        listing("Ford", "Focus", 2017, mileage_km=60_000),
    ]

    result = search(listings, make="Ford", model="Focus", year=2018, mileage_km=60_000)

    assert [(item.year, item.mileage_km) for item in result.listings] == [
        (2018, 60_000),
        (2018, 90_000),
        (2017, 60_000),
        (2019, 10_000),
    ]


def test_limit_cuts_listings_but_median_counts_every_match() -> None:
    prices = [10_000.0, 20_000.0, 30_000.0, 40_000.0, 50_000.0]
    listings = [listing("Mazda", "3", 2018, price=price) for price in prices]

    result = search(listings, limit=2, make="Mazda", model="3", year=2018)

    assert len(result.listings) == 2
    assert result.total_matches == 5
    assert result.median_price == 30_000.0
    assert result.currency == "USD"


def test_no_matches_returns_empty_result_without_median() -> None:
    result = search([listing("Toyota", "Camry", 2018)], make="Zentorno", model="Turbo", year=2020)

    assert result.total_matches == 0
    assert result.listings == []
    assert result.median_price is None
    assert result.currency is None


def test_mixed_currencies_give_no_median_or_currency() -> None:
    listings = [
        listing("Nissan", "Versa", 2018, currency="USD"),
        listing("Nissan", "Versa", 2018, currency="MXN", price=250_000.0),
    ]

    result = search(listings, make="Nissan", model="Versa", year=2018)

    assert result.total_matches == 2
    assert result.median_price is None
    assert result.currency is None


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("Huracán", "Huracan EVO Base", id="accent-in-request"),
        pytest.param("Huracan", "Huracán EVO", id="accent-in-listing"),
        pytest.param("F-150", "F 150", id="hyphen-still-matches"),
    ],
)
def test_accents_do_not_change_the_match(requested: str, listed: str) -> None:
    listings = [listing("Lamborghini", listed, 2020)]

    found = models_found(listings, make="Lamborghini", model=requested, year=2020)

    assert found == [listed]
