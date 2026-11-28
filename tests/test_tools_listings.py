"""Tests for the search_similar_listings tool logic."""

from typing import Any

import pytest

from autoprice_copilot.data.kagglex_cohort4 import map_row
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


@pytest.mark.parametrize(
    ("make", "requested", "listed"),
    [
        pytest.param("Mazda", "CX-5", "CX-30 2.5 S Select Package", id="cx5-vs-cx30-2.5"),
        pytest.param("Mazda", "CX-5", "CX-50 2.5 Turbo Premium Package", id="cx5-vs-cx50-2.5"),
        pytest.param("Audi", "RS 4", "RS 5 4.2", id="rs4-vs-rs5-4.2"),
    ],
)
def test_engine_displacement_digits_do_not_match_the_model_name(
    make: str, requested: str, listed: str
) -> None:
    listings = [listing(make, listed, 2020)]

    found = models_found(listings, make=make, model=requested, year=2020)

    assert found == []


def test_displaced_models_stay_out_of_the_median() -> None:
    listings = [
        listing("Mazda", "CX-5 Touring", 2020, price=30_000.0),
        listing("Mazda", "CX-5 Grand Touring", 2020, price=34_000.0),
        listing("Mazda", "CX-30 2.5 S Select Package", 2020, price=20_000.0),
        listing("Mazda", "CX-30 2.5 S Select Package", 2020, price=21_000.0),
        listing("Mazda", "CX-50 2.5 Turbo Premium Package", 2020, price=22_000.0),
    ]

    result = search(listings, make="Mazda", model="CX-5", year=2020)

    assert result.total_matches == 2
    assert result.median_price == 32_000.0
    assert {found.model for found in result.listings} == {"CX-5 Touring", "CX-5 Grand Touring"}


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("A4 2.0T", "A4 2.0T Premium", id="displacement-on-both-sides"),
        pytest.param("CX-5", "CX-5 Grand Touring", id="hyphenated-model-with-digit"),
        pytest.param("Outback 2.5", "Outback 2.5i Limited", id="displacement-without-letter"),
    ],
)
def test_decimal_numbers_still_match_when_both_sides_have_them(requested: str, listed: str) -> None:
    listings = [listing("Brand", listed, 2020)]

    found = models_found(listings, make="Brand", model=requested, year=2020)

    assert found == [listed]


@pytest.mark.parametrize("requested", ["ID 4", "ID-4"])
def test_dot_after_a_letter_still_splits_the_model(requested: str) -> None:
    listings = [listing("Volkswagen", "ID.4 Pro S", 2022)]

    found = models_found(listings, make="Volkswagen", model=requested, year=2022)

    assert found == ["ID.4 Pro S"]


def test_model_made_only_of_dots_matches_nothing() -> None:
    listings = [listing("Toyota", "Camry 2.5", 2018)]

    result = search(listings, make="Toyota", model="...", year=2018)

    assert result.total_matches == 0
    assert result.listings == []


def test_two_word_make_from_the_source_is_found() -> None:
    raw = {
        "id": 51158,
        "brand": "Land",
        "model": "Rover Range Rover Sport HSE",
        "model_year": 2019,
        "milage": 39_000,
        "fuel_type": "Gasoline",
        "transmission": "A/T",
        "target": 27_000,
    }
    listings = [map_row(raw)]

    found = models_found(listings, make="Land Rover", model="Range Rover Sport", year=2019)

    assert found == ["Range Rover Sport HSE"]


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("CX5", "CX-5 Grand Touring", id="joined-request-hyphenated-listing"),
        pytest.param("CX 5", "CX-5 Grand Touring", id="spaced-request-hyphenated-listing"),
        pytest.param("CX-5", "CX5 Touring", id="hyphenated-request-joined-listing"),
        pytest.param("CX 5", "CX5 Touring", id="spaced-request-joined-listing"),
        pytest.param("Mazda 3", "Mazda3 i Touring", id="spaced-request-joined-listing-mazda3"),
        pytest.param("Mazda-3", "Mazda3 i Touring", id="hyphenated-request-joined-listing-mazda3"),
        pytest.param("Mazda3", "Mazda 3 Touring", id="joined-request-spaced-listing-mazda3"),
        pytest.param("RX350", "RX 350 Base", id="joined-request-spaced-listing-rx350"),
        pytest.param(
            "C-Class C300", "C-Class C 300 4MATIC", id="joined-request-spaced-listing-c300"
        ),
    ],
)
def test_letters_and_digits_match_however_they_are_separated(requested: str, listed: str) -> None:
    listings = [listing("Brand", listed, 2019)]

    found = models_found(listings, make="Brand", model=requested, year=2019)

    assert found == [listed]


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("335i", "335 i xDrive", id="joined-request-spaced-listing"),
        pytest.param("335 i", "335i xDrive", id="spaced-request-joined-listing"),
        pytest.param("X5 xDrive35i", "X5 xDrive 35i Sport Activity", id="letters-then-mixed-word"),
        pytest.param("Coupé 335i", "Coupe 335 i", id="accent-and-spelling-variant"),
    ],
)
def test_number_and_letter_suffix_match_however_they_are_separated(
    requested: str, listed: str
) -> None:
    listings = [listing("BMW", listed, 2019)]

    found = models_found(listings, make="BMW", model=requested, year=2019)

    assert found == [listed]


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("ID4", "ID.4 Pro S", id="joined-request-dotted-listing"),
        pytest.param("ID.4", "ID4 Pro S", id="dotted-request-joined-listing"),
    ],
)
def test_dot_between_letters_and_digits_glues_like_a_hyphen(requested: str, listed: str) -> None:
    listings = [listing("Volkswagen", listed, 2022)]

    found = models_found(listings, make="Volkswagen", model=requested, year=2022)

    assert found == [listed]


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("CX5", "CX-30 2.5 S Select Package", id="joined-cx5-vs-cx30-2.5"),
        pytest.param("CX 5", "CX-30 2.5 S Select Package", id="spaced-cx5-vs-cx30-2.5"),
        pytest.param("CX5", "CX-50 2.5 Turbo Premium Package", id="joined-cx5-vs-cx50-2.5"),
        pytest.param("CX 5", "CX-50 2.5 Turbo Premium Package", id="spaced-cx5-vs-cx50-2.5"),
        pytest.param("RS4", "RS 5 4.2", id="joined-rs4-vs-rs5-4.2"),
    ],
)
def test_spelling_variants_do_not_bring_back_displacement_matches(
    requested: str, listed: str
) -> None:
    listings = [listing("Brand", listed, 2020)]

    found = models_found(listings, make="Brand", model=requested, year=2020)

    assert found == []


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("S3", "Q3 45 S line Premium", id="s3-vs-q3-s-line"),
        pytest.param("M5", "X5 M Competition", id="m5-vs-x5-m"),
        pytest.param("A4", "A6 Premium 4-Door", id="a4-vs-a6-4-door"),
    ],
)
def test_glued_words_must_be_neighbours(requested: str, listed: str) -> None:
    listings = [listing("Brand", listed, 2020)]

    found = models_found(listings, make="Brand", model=requested, year=2020)

    assert found == []


def test_spelling_variant_median_counts_only_the_requested_model() -> None:
    listings = [
        listing("Mazda", "CX-5 Touring", 2020, price=30_000.0),
        listing("Mazda", "CX-5 Grand Touring", 2020, price=34_000.0),
        listing("Mazda", "CX-30 2.5 S Select Package", 2020, price=20_000.0),
        listing("Mazda", "CX-50 2.5 Turbo Premium Package", 2020, price=22_000.0),
    ]

    result = search(listings, make="Mazda", model="CX5", year=2020)

    assert result.total_matches == 2
    assert result.median_price == 32_000.0
    assert {found.model for found in result.listings} == {"CX-5 Touring", "CX-5 Grand Touring"}


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("CX5", "CX-50 Turbo", id="cx5-vs-cx50"),
        pytest.param("CX 3", "CX-30 Select", id="cx3-vs-cx30"),
    ],
)
def test_different_numbers_do_not_match(requested: str, listed: str) -> None:
    listings = [listing("Mazda", listed, 2020)]

    found = models_found(listings, make="Mazda", model=requested, year=2020)

    assert found == []


@pytest.mark.parametrize(
    ("requested", "listed"),
    [
        pytest.param("Mazda 3 Turbo", "Mazda3 i Touring", id="glued-pair-covered-turbo-missing"),
        pytest.param("CX-5 Turbo", "CX5 Touring", id="glued-pair-covered-turbo-missing-cx5"),
    ],
)
def test_every_requested_word_must_be_covered(requested: str, listed: str) -> None:
    listings = [listing("Mazda", listed, 2020)]

    found = models_found(listings, make="Mazda", model=requested, year=2020)

    assert found == []
