"""Tests for storing listings as Parquet."""

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pydantic import ValidationError

from autoprice_copilot.data.storage import (
    ListingsNotAvailableError,
    load_all_listings,
    load_listings,
    save_listings,
    split_path,
)
from autoprice_copilot.schema import CarListing


def test_listings_round_trip_through_parquet_keeping_none(
    tmp_path: Path, sample_listings: list[CarListing]
) -> None:
    path = split_path(tmp_path / "listings", "train")

    save_listings(sample_listings, path)
    loaded = load_listings(path)

    assert loaded == sample_listings
    assert any(listing.fuel_type is None for listing in loaded)


def test_split_path_names_the_file_after_the_split(tmp_path: Path) -> None:
    assert split_path(tmp_path, "validation") == tmp_path / "validation.parquet"


def test_load_listings_rejects_rows_that_break_the_schema(
    tmp_path: Path, sample_listings: list[CarListing]
) -> None:
    row = sample_listings[0].model_dump() | {"price": -1.0}
    path = tmp_path / "broken.parquet"
    pq.write_table(pa.Table.from_pylist([row]), path)

    with pytest.raises(ValidationError):
        load_listings(path)


def test_load_listings_explains_how_to_get_missing_data(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="download_data.py"):
        load_listings(tmp_path / "missing.parquet")


def test_load_all_listings_joins_every_split(
    tmp_path: Path, sample_listings: list[CarListing]
) -> None:
    save_listings(sample_listings[:10], split_path(tmp_path, "train"))
    save_listings(sample_listings[10:], split_path(tmp_path, "validation"))

    loaded = load_all_listings(tmp_path)

    assert sorted(loaded, key=repr) == sorted(sample_listings, key=repr)


def test_load_all_listings_fails_clearly_when_folder_is_missing(tmp_path: Path) -> None:
    with pytest.raises(ListingsNotAvailableError, match="download_data.py"):
        load_all_listings(tmp_path / "missing")


def test_load_all_listings_fails_clearly_when_folder_has_no_parquet(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("not listings", encoding="utf-8")

    with pytest.raises(ListingsNotAvailableError, match="download_data.py"):
        load_all_listings(tmp_path)


def test_load_all_listings_fails_clearly_when_files_have_no_rows(tmp_path: Path) -> None:
    save_listings([], split_path(tmp_path, "train"))

    with pytest.raises(ListingsNotAvailableError, match="empty"):
        load_all_listings(tmp_path)
