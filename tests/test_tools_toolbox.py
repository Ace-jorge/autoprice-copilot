"""Tests for ``Toolbox``: each method delegates to its tool with the configured settings."""

from typing import Any

import pytest
from fakes import FakePriceModel, FakeRetriever, retrieved_chunk

from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.models import EstimatePriceInput, SearchDocsInput, SimilarListingsInput
from autoprice_copilot.tools.pricing import estimate_price
from autoprice_copilot.tools.toolbox import Toolbox


def make_toolbox(listings: list[CarListing], **overrides: Any) -> Toolbox:
    values: dict[str, Any] = {
        "price_model": FakePriceModel(),
        "listings": listings,
        "similar_listings_limit": 3,
        "similar_listings_year_window": 2,
        "retriever": FakeRetriever([retrieved_chunk(0.9), retrieved_chunk(0.5, chunk_index=2)]),
        "docs_min_score": 0.8,
    }
    values.update(overrides)
    return Toolbox(**values)


def test_toolbox_estimate_price_returns_same_result_as_tool_function(
    sample_listings: list[CarListing],
) -> None:
    price_model = FakePriceModel()
    toolbox = make_toolbox(sample_listings, price_model=price_model)
    request = EstimatePriceInput(
        make="Toyota", model="Camry", year=2018, mileage_km=80_000, transmission="automatic"
    )

    assert toolbox.estimate_price(request) == estimate_price(price_model, request)


def civic(year: int, mileage_km: int) -> CarListing:
    return CarListing(
        make="Honda",
        model="Civic",
        year=year,
        mileage_km=mileage_km,
        transmission="manual",
        price=20_000.0,
        currency="USD",
        source="test",
    )


# Two 2019 Civics and one from 2021, searched from 2019: limit and year window both matter.
CIVICS = [civic(2019, 40_000), civic(2019, 90_000), civic(2021, 30_000)]
CIVIC_2019 = SimilarListingsInput(make="Honda", model="Civic", year=2019)


def test_toolbox_search_similar_listings_returns_at_most_the_configured_limit() -> None:
    toolbox = make_toolbox(CIVICS, similar_listings_limit=1, similar_listings_year_window=2)

    result = toolbox.search_similar_listings(CIVIC_2019)

    assert result.total_matches == 3
    assert len(result.listings) == 1


@pytest.mark.parametrize(("year_window", "expected_matches"), [(0, 2), (2, 3)])
def test_toolbox_search_similar_listings_uses_configured_year_window(
    year_window: int, expected_matches: int
) -> None:
    toolbox = make_toolbox(
        CIVICS, similar_listings_limit=5, similar_listings_year_window=year_window
    )

    result = toolbox.search_similar_listings(CIVIC_2019)

    assert result.total_matches == expected_matches
    assert len(result.listings) == expected_matches
    assert result.listings[0].year == 2019


@pytest.mark.parametrize(("min_score", "expected_sources"), [(0.8, 1), (0.4, 2), (0.95, 0)])
def test_toolbox_search_docs_applies_configured_min_score(
    sample_listings: list[CarListing], min_score: float, expected_sources: int
) -> None:
    toolbox = make_toolbox(sample_listings, docs_min_score=min_score)

    result = toolbox.search_docs(SearchDocsInput(query="REPUVE"))

    assert len(result.sources) == expected_sources
    assert result.found is (expected_sources > 0)
