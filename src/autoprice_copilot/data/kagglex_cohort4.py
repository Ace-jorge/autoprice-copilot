"""Mapping of the ``vumichien/kagglex-cohort4`` Hugging Face dataset to ``CarListing``.

Everything specific to this source lives here: its id and pinned revision, its raw
column names and the normalization of its free-text values. The dataset card does
not declare units; prices are assumed to be USD and ``milage`` to be miles because
the listings are from the United States (see ``docs/DATOS.md``).
"""

import logging
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from datasets import load_dataset
from pydantic import ValidationError

from autoprice_copilot.schema import CarListing, Transmission

logger = logging.getLogger(__name__)

SOURCE_ID = "vumichien/kagglex-cohort4"
# Pinned commit so the metrics in docs/DATOS.md stay reproducible.
REVISION = "03b105ba360d73ae648c78bea7a817ae70b84e70"
TRAIN_SPLIT = "train"
VALIDATION_SPLIT = "validation"
SPLITS = (TRAIN_SPLIT, VALIDATION_SPLIT)

CURRENCY = "USD"
KM_PER_MILE = 1.609344
# Above this, the mapping is probably broken rather than the data being noisy.
MAX_SKIPPED_FRACTION = 0.05

MISSING_FUEL_MARKERS = frozenset({"–", "-", "not supported"})
_AUTOMATIC_MARKERS = re.compile(r"\b(?:a/t|at|automatic|cvt|dct)\b", re.IGNORECASE)
_MANUAL_MARKERS = re.compile(r"\b(?:m/t|mt|manual)\b", re.IGNORECASE)


class TooManyInvalidRowsError(RuntimeError):
    """Raised when too many raw rows fail to map, which points to a broken mapping."""


@dataclass(frozen=True)
class MappingResult:
    """Listings mapped from one split, plus how many raw rows were read and skipped."""

    listings: list[CarListing]
    rows_read: int
    rows_skipped: int

    @property
    def skipped_fraction(self) -> float:
        """Share of raw rows that could not be mapped."""
        return self.rows_skipped / self.rows_read if self.rows_read else 0.0


def normalize_transmission(raw: str | None) -> Transmission:
    """Map free-text transmission to manual/automatic/other without guessing.

    A value counts as manual or automatic only when it names one kind and not the
    other. Ambiguous values (``6 Speed At/Mt``, ``Transmission w/Dual Shift Mode``)
    are ``other``.
    """
    text = raw or ""
    is_automatic = bool(_AUTOMATIC_MARKERS.search(text))
    is_manual = bool(_MANUAL_MARKERS.search(text))
    if is_automatic and not is_manual:
        return "automatic"
    if is_manual and not is_automatic:
        return "manual"
    return "other"


def normalize_fuel_type(raw: str | None) -> str | None:
    """Lower-case the fuel type; placeholders such as an en dash mean missing data."""
    if raw is None:
        return None
    text = raw.strip().lower()
    if not text or text in MISSING_FUEL_MARKERS:
        return None
    return text


def _parse_number(value: Any, column: str) -> float:
    """Read a finite number from an int, float or numeric text (CSV fixtures give text)."""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError(f"{column} is missing")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{column} is not finite")
    return number


def _parse_integer(value: Any, column: str) -> int:
    """Read a whole number; fractional values are rejected instead of being rounded."""
    number = _parse_number(value, column)
    if not number.is_integer():
        raise ValueError(f"{column} is not a whole number")
    return int(number)


def map_row(raw: Mapping[str, Any]) -> CarListing:
    """Map one raw dataset row to a validated ``CarListing``.

    Raises ``ValueError`` (``ValidationError`` included) or ``TypeError`` when the
    row cannot be mapped. Values are never adjusted to make a row pass.
    """
    miles = _parse_number(raw.get("milage"), "milage")
    return CarListing(
        make=raw.get("brand"),
        model=raw.get("model"),
        year=_parse_integer(raw.get("model_year"), "model_year"),
        mileage_km=round(miles * KM_PER_MILE),
        transmission=normalize_transmission(raw.get("transmission")),
        fuel_type=normalize_fuel_type(raw.get("fuel_type")),
        price=_parse_number(raw.get("target"), "target"),
        currency=CURRENCY,
        source=SOURCE_ID,
    )


def _describe(error: ValueError | TypeError) -> str:
    """Short reason for the log: failing field names instead of the full error text."""
    if isinstance(error, ValidationError):
        return "invalid " + ", ".join(str(item["loc"][0]) for item in error.errors())
    return str(error)


def map_rows(
    rows: Iterable[Mapping[str, Any]],
    max_skipped_fraction: float = MAX_SKIPPED_FRACTION,
) -> MappingResult:
    """Map raw rows, skipping and counting the ones that fail.

    Raises ``TooManyInvalidRowsError`` if the skipped share exceeds
    ``max_skipped_fraction``.
    """
    listings: list[CarListing] = []
    rows_read = 0
    for raw in rows:
        rows_read += 1
        try:
            listings.append(map_row(raw))
        except (ValueError, TypeError) as error:
            logger.warning("Skipping row id=%s: %s", raw.get("id"), _describe(error))
    result = MappingResult(listings, rows_read, rows_read - len(listings))
    if result.skipped_fraction > max_skipped_fraction:
        raise TooManyInvalidRowsError(
            f"Skipped {result.rows_skipped} of {result.rows_read} rows "
            f"({result.skipped_fraction:.1%}), above the {max_skipped_fraction:.0%} limit"
        )
    return result


def download_listings(revision: str = REVISION) -> dict[str, MappingResult]:
    """Download the dataset from Hugging Face and map each split to listings."""
    dataset = load_dataset(SOURCE_ID, revision=revision)
    return {split: map_rows(dataset[split]) for split in SPLITS}
