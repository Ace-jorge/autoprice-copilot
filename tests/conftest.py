"""Shared fixtures: raw rows from the offline sample and the listings mapped from them."""

import csv
from pathlib import Path
from typing import Any

import pytest

from autoprice_copilot.data.kagglex_cohort4 import map_rows
from autoprice_copilot.schema import CarListing

SAMPLE_CSV = Path(__file__).parent / "fixtures" / "kagglex_cohort4_sample.csv"


def read_sample_rows() -> list[dict[str, Any]]:
    """Raw rows of the hand-written sample, as text values (like a CSV gives them)."""
    with SAMPLE_CSV.open(encoding="utf-8", newline="") as sample:
        return list(csv.DictReader(sample))


@pytest.fixture
def raw_rows() -> list[dict[str, Any]]:
    return read_sample_rows()


@pytest.fixture(scope="session")
def sample_listings() -> list[CarListing]:
    return map_rows(read_sample_rows()).listings
