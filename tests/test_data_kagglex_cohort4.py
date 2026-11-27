"""Tests for the kagglex-cohort4 mapping. The Hugging Face download is mocked."""

import csv
import logging
from pathlib import Path
from typing import Any

import pytest

from autoprice_copilot.data import kagglex_cohort4
from autoprice_copilot.data.kagglex_cohort4 import (
    REVISION,
    SOURCE_ID,
    SPLITS,
    MappingResult,
    TooManyInvalidRowsError,
    discard_wrong_make_listings,
    download_listings,
    map_row,
    map_rows,
    normalize_fuel_type,
    normalize_transmission,
)
from autoprice_copilot.schema import CarListing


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


# --- Phase 10 (issue #21): split two-word makes and wrong-make rows ---------------------

QUALITY_CSV = Path(__file__).parent / "fixtures" / "kagglex_cohort4_quality_sample.csv"


def read_quality_rows() -> dict[str, list[dict[str, Any]]]:
    """Real raw rows of the dataset with quality problems, grouped by their split column."""
    with QUALITY_CSV.open(encoding="utf-8", newline="") as sample:
        rows = list(csv.DictReader(sample))
    return {split: [row for row in rows if row["split"] == split] for split in SPLITS}


def car(make: str, model: str) -> CarListing:
    """A mapped listing; only make and model matter for the wrong-make rule."""
    return map_row(raw_row(brand=make, model=model))


def mapped(listings: list[CarListing]) -> MappingResult:
    return MappingResult(listings=listings, rows_read=len(listings), rows_skipped=0)


@pytest.mark.parametrize(
    ("brand", "model", "expected_make", "expected_model"),
    [
        (
            "Land",
            "Rover Range Rover 5.0L Supercharged",
            "Land Rover",
            "Range Rover 5.0L Supercharged",
        ),
        ("Alfa", "Romeo Stelvio Base", "Alfa Romeo", "Stelvio Base"),
        ("Aston", "Martin Vantage", "Aston Martin", "Vantage"),
        (" Land ", " Rover  Defender 110 ", "Land Rover", "Defender 110"),
    ],
)
def test_map_row_rejoins_known_two_word_makes(
    brand: str, model: str, expected_make: str, expected_model: str
) -> None:
    listing = map_row(raw_row(brand=brand, model=model))

    assert (listing.make, listing.model) == (expected_make, expected_model)


@pytest.mark.parametrize(
    ("brand", "model"),
    [
        pytest.param("Land", "Tahoe LT", id="split-make-without-second-word"),
        pytest.param("Aston", "Martini Edition", id="second-word-must-be-a-whole-word"),
        pytest.param("Land", "Rover", id="nothing-left-after-the-second-word"),
        pytest.param("Ford", "Rover LR2 Base", id="model-of-a-split-make-under-another-make"),
        pytest.param("Audi", "Romeo Giulia Base", id="model-of-alfa-romeo-under-audi"),
        pytest.param("Toyota", None, id="missing-model"),
        pytest.param(None, "Rover Range Rover", id="missing-make"),
    ],
)
def test_map_rows_skips_rows_whose_split_make_cannot_be_repaired(
    brand: str | None, model: str | None
) -> None:
    rows = [raw_row(id=1), raw_row(id=2, brand=brand, model=model)]

    result = map_rows(rows, max_skipped_fraction=1.0)

    assert result.rows_skipped == 1
    assert [listing.model for listing in result.listings] == ["Camry SE"]


def test_map_rows_logs_why_a_split_make_row_was_skipped(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        map_rows([raw_row(id=44963, brand="Land", model="Tahoe LT")], max_skipped_fraction=1.0)

    assert "id=44963" in caplog.text
    assert "Rover" in caplog.text


@pytest.mark.parametrize(
    ("brand", "model"),
    [
        ("Tesla", "Model 3 Long Range"),
        ("Rivian", "R1S Adventure Package"),
        ("Jeep", "Grand Cherokee"),
    ],
)
def test_real_model_names_that_start_like_a_make_are_kept(brand: str, model: str) -> None:
    listing = map_row(raw_row(brand=brand, model=model))

    assert (listing.make, listing.model) == (brand, model)


def test_wrong_make_row_is_discarded_when_the_home_make_dominates() -> None:
    home_rows = [car("Hyundai", "Santa Fe SE") for _ in range(5)]
    results = {"train": mapped([*home_rows, car("Mazda", "Santa Fe SE")])}

    cleaned = discard_wrong_make_listings(results)["train"]

    assert [listing.make for listing in cleaned.listings] == ["Hyundai"] * 5
    assert cleaned.rows_discarded == 1


@pytest.mark.parametrize(
    ("home_rows", "other_rows"),
    [
        pytest.param(4, 1, id="home-make-below-the-minimum-rows"),
        pytest.param(13, 3, id="home-make-less-than-five-times-as-frequent"),
        pytest.param(5, 5, id="tie-between-two-makes"),
    ],
)
def test_wrong_make_row_is_kept_when_the_evidence_is_weak(home_rows: int, other_rows: int) -> None:
    listings = [car("Kia", "Optima Hybrid EX") for _ in range(home_rows)]
    listings += [car("Hyundai", "Optima Hybrid EX") for _ in range(other_rows)]

    cleaned = discard_wrong_make_listings({"train": mapped(listings)})["train"]

    assert len(cleaned.listings) == home_rows + other_rows
    assert cleaned.rows_discarded == 0


def test_only_the_full_model_text_is_compared() -> None:
    jeeps = [car("Jeep", "Grand Cherokee Limited") for _ in range(10)]
    results = {"train": mapped([*jeeps, car("Dodge", "Grand Caravan SE")])}

    cleaned = discard_wrong_make_listings(results)["train"]

    assert "Grand Caravan SE" in [listing.model for listing in cleaned.listings]
    assert cleaned.rows_discarded == 0


def test_wrong_make_rows_are_counted_across_splits() -> None:
    results = {
        "train": mapped([car("Lexus", "IS 250 Base") for _ in range(5)]),
        "validation": mapped([car("Mazda", "IS 250 Base"), car("Mazda", "CX-5 Touring")]),
    }

    cleaned = discard_wrong_make_listings(results)

    assert cleaned["train"].rows_discarded == 0
    assert [listing.model for listing in cleaned["validation"].listings] == ["CX-5 Touring"]
    assert cleaned["validation"].rows_discarded == 1


def test_discarded_rows_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    listings = [car("Porsche", "Cayenne Platinum Edition") for _ in range(5)]
    listings.append(car("BMW", "Cayenne Platinum Edition"))

    with caplog.at_level(logging.DEBUG, logger=kagglex_cohort4.__name__):
        discard_wrong_make_listings({"train": mapped(listings)})

    totals = [record.getMessage() for record in caplog.records if record.levelno == logging.INFO]
    details = [record.getMessage() for record in caplog.records if record.levelno == logging.DEBUG]
    assert len(totals) == 1
    assert "train" in totals[0]
    assert " 1 " in totals[0]
    assert len(details) == 1
    assert "BMW" in details[0]
    assert "Porsche" in details[0]


def fake_quality_dataset(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = read_quality_rows()
    monkeypatch.setattr(kagglex_cohort4, "load_dataset", lambda path, revision: rows)


def test_download_listings_repairs_the_quality_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_quality_dataset(monkeypatch)

    results = download_listings(max_skipped_fraction=1.0)

    train, validation = results["train"], results["validation"]
    assert (train.rows_read, train.rows_skipped, train.rows_discarded) == (15, 2, 1)
    assert (validation.rows_read, validation.rows_skipped, validation.rows_discarded) == (6, 1, 0)
    assert len(train.listings) == 12
    assert len(validation.listings) == 5
    makes = {listing.make for result in results.values() for listing in result.listings}
    assert {"Land Rover", "Alfa Romeo"} <= makes
    assert not {"Land", "Alfa", "Mazda"} & makes


def test_download_listings_keeps_the_five_percent_guard_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_quality_dataset(monkeypatch)

    with pytest.raises(TooManyInvalidRowsError):
        download_listings()


def test_sample_fixture_has_no_quality_problems(
    monkeypatch: pytest.MonkeyPatch, raw_rows: list[dict[str, Any]]
) -> None:
    splits = {"train": raw_rows[:20], "validation": raw_rows[20:]}
    monkeypatch.setattr(kagglex_cohort4, "load_dataset", lambda path, revision: splits)

    results = download_listings()

    assert all(result.rows_skipped == 0 for result in results.values())
    assert all(result.rows_discarded == 0 for result in results.values())
