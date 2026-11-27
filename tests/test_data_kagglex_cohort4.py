"""Tests for the kagglex-cohort4 mapping. The Hugging Face download is mocked."""

import logging
from typing import Any

import pytest

from autoprice_copilot.data import kagglex_cohort4
from autoprice_copilot.data.kagglex_cohort4 import (
    REVISION,
    SOURCE_ID,
    TooManyInvalidRowsError,
    download_listings,
    map_row,
    map_rows,
    normalize_fuel_type,
    normalize_transmission,
)


def raw_row(**overrides: Any) -> dict[str, Any]:
    """A valid raw row with the dataset's original column names."""
    row: dict[str, Any] = {
        "id": 1,
        "brand": "Toyota",
        "model": "Camry SE",
        "model_year": 2019,
        "milage": 10_000,
        "fuel_type": "Gasoline",
        "engine": "2.5L I4",
        "transmission": "8-Speed A/T",
        "ext_col": "White",
        "int_col": "Black",
        "accident": "None reported",
        "clean_title": "Yes",
        "target": 21_500,
    }
    row.update(overrides)
    return row


def test_map_row_builds_listing_with_source_currency_and_missing_fields() -> None:
    listing = map_row(raw_row())

    assert listing.make == "Toyota"
    assert listing.model == "Camry SE"
    assert listing.year == 2019
    assert listing.price == 21_500
    assert listing.currency == "USD"
    assert listing.source == SOURCE_ID
    assert listing.version is None
    assert listing.city is None
    assert listing.cosmetic_condition is None


def test_map_row_converts_miles_to_rounded_kilometers() -> None:
    assert map_row(raw_row(milage=10_000)).mileage_km == 16_093


def test_map_row_accepts_numeric_text_like_a_csv() -> None:
    listing = map_row(raw_row(model_year="2019", milage="10000", target="21500"))

    assert listing.year == 2019
    assert listing.mileage_km == 16_093
    assert listing.price == 21_500.0


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("A/T", "automatic"),
        ("8-Speed A/T", "automatic"),
        ("8-SPEED AT", "automatic"),
        ("10-Speed Automatic", "automatic"),
        ("7-Speed Automatic with Auto-Shift", "automatic"),
        ("CVT Transmission", "automatic"),
        ("CVT-F", "automatic"),
        ("Automatic CVT", "automatic"),
        ("7-Speed DCT Automatic", "automatic"),
        ("M/T", "manual"),
        ("6-Speed M/T", "manual"),
        ("6-Speed Manual", "manual"),
        ("6 Speed Mt", "manual"),
        ("6 Speed At/Mt", "other"),
        ("Transmission w/Dual Shift Mode", "other"),
        ("Transmission Overdrive Switch", "other"),
        ("6-Speed", "other"),
        ("Variable", "other"),
        ("F", "other"),
        ("–", "other"),
        ("SCHEDULED FOR OR IN PRODUCTION", "other"),
        ("", "other"),
        (None, "other"),
    ],
)
def test_normalize_transmission(raw: str | None, expected: str) -> None:
    assert normalize_transmission(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Gasoline", "gasoline"),
        (" Plug-In Hybrid ", "plug-in hybrid"),
        ("–", None),
        ("not supported", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_fuel_type(raw: str | None, expected: str | None) -> None:
    assert normalize_fuel_type(raw) == expected


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"target": 0}, id="zero-price"),
        pytest.param({"model_year": 1850}, id="impossible-year"),
        pytest.param({"brand": ""}, id="empty-brand"),
        pytest.param({"milage": ""}, id="empty-mileage"),
        pytest.param({"milage": None}, id="missing-mileage"),
        pytest.param({"milage": "about 50k"}, id="non-numeric-mileage"),
        pytest.param({"target": float("nan")}, id="nan-price"),
        pytest.param({"model_year": "2019.5"}, id="fractional-year"),
    ],
)
def test_map_rows_skips_and_counts_invalid_rows(overrides: dict[str, Any]) -> None:
    rows = [raw_row(id=1), raw_row(id=2, **overrides)]

    result = map_rows(rows, max_skipped_fraction=1.0)

    assert result.rows_read == 2
    assert result.rows_skipped == 1
    assert [listing.price for listing in result.listings] == [21_500]


def test_map_rows_logs_the_reason_for_each_skipped_row(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        map_rows([raw_row(id=7, target=0)], max_skipped_fraction=1.0)

    assert "id=7" in caplog.text
    assert "price" in caplog.text


def test_map_rows_fails_when_too_many_rows_are_skipped() -> None:
    rows = [raw_row(id=1), raw_row(id=2, target=0)]

    with pytest.raises(TooManyInvalidRowsError, match="50.0%"):
        map_rows(rows, max_skipped_fraction=0.05)


def test_sample_fixture_maps_without_skipping_rows(raw_rows: list[dict[str, Any]]) -> None:
    result = map_rows(raw_rows)

    assert result.rows_read == 30
    assert result.rows_skipped == 0


def test_download_listings_uses_pinned_revision_and_maps_each_split(
    monkeypatch: pytest.MonkeyPatch, raw_rows: list[dict[str, Any]]
) -> None:
    calls: list[tuple[str, str]] = []

    def fake_load_dataset(path: str, revision: str) -> dict[str, list[dict[str, Any]]]:
        calls.append((path, revision))
        return {"train": raw_rows[:20], "validation": raw_rows[20:]}

    monkeypatch.setattr(kagglex_cohort4, "load_dataset", fake_load_dataset)

    results = download_listings()

    assert calls == [(SOURCE_ID, REVISION)]
    assert len(results["train"].listings) == 20
    assert len(results["validation"].listings) == 10
