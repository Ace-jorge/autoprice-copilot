"""Tests for storing listings as Parquet."""

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pydantic import ValidationError

from autoprice_copilot.data.storage import load_listings, save_listings, split_path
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
