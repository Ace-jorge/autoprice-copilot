"""Mapping of the ``vumichien/kagglex-cohort4`` Hugging Face dataset to ``CarListing``.

Everything specific to this source lives here: its id and pinned revision, its raw
column names, the normalization of its free-text values and the repair of its known
quality problems (split two-word makes and rows with a model of another make). The
dataset card does not declare units; prices are assumed to be USD and ``milage`` to be
miles because the listings are from the United States (see ``docs/DATOS.md``).
"""

import logging
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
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

# The source took the first word of the car's name as the make: "Land Rover Range Rover"
# became "Land" + "Rover Range Rover". These three are the only makes split that way.
TWO_WORD_MAKES = {"Land": "Land Rover", "Alfa": "Alfa Romeo", "Aston": "Aston Martin"}
_FULL_MAKE_BY_SECOND_WORD = {full.split()[1]: full for full in TWO_WORD_MAKES.values()}

# Some rows carry the exact model text of another make ("Mazda" + "Santa Fe SE"). A row
# is discarded only with strong evidence: another make has at least HOME_MAKE_MIN_ROWS
# rows with the same text, and at least HOME_MAKE_MIN_RATIO times as many as this make.
HOME_MAKE_MIN_ROWS = 5
HOME_MAKE_MIN_RATIO = 5

MISSING_FUEL_MARKERS = frozenset({"–", "-", "not supported"})
_AUTOMATIC_MARKERS = re.compile(r"\b(?:a/t|at|automatic|cvt|dct)\b", re.IGNORECASE)
_MANUAL_MARKERS = re.compile(r"\b(?:m/t|mt|manual)\b", re.IGNORECASE)


class TooManyInvalidRowsError(RuntimeError):
    """Raised when too many raw rows fail to map, which points to a broken mapping."""


@dataclass(frozen=True)
class MappingResult:
    """Listings mapped from one split, plus how many raw rows were read and left out.

    ``rows_skipped`` counts rows that failed to map (the 5 % guard applies to them);
    ``rows_discarded`` counts mapped rows removed because their model belongs to
    another make.
    """

    listings: list[CarListing]
    rows_read: int
    rows_skipped: int
    rows_discarded: int = 0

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


def rejoin_two_word_make(brand: Any, model: Any) -> tuple[Any, Any]:
    """Repair a make that the source split in two ("Land" + "Rover Range Rover Sport").

    Raises ``ValueError`` when the repair would need a guess: a split make whose model
    does not start with its second word ("Land" + "Tahoe LT"), or a model that starts
    with that word under another make ("Ford" + "Rover LR2 Base"). Values that are not
    text are returned unchanged, so the schema rejects them as before.
    """
    if not isinstance(brand, str) or not isinstance(model, str):
        return brand, model
    make = brand.strip()
    words = model.split(maxsplit=1)
    first_word = words[0] if words else ""
    rest = words[1] if len(words) > 1 else ""
    if make in TWO_WORD_MAKES:
        full_make = TWO_WORD_MAKES[make]
        if first_word != full_make.split()[1]:
            raise ValueError(f"make {make!r} is not followed by the rest of {full_make!r}")
        return full_make, rest
    if first_word in _FULL_MAKE_BY_SECOND_WORD:
        full_make = _FULL_MAKE_BY_SECOND_WORD[first_word]
        raise ValueError(f"model {model.strip()!r} belongs to {full_make!r}, not {make!r}")
    return make, model


def map_row(raw: Mapping[str, Any]) -> CarListing:
    """Map one raw dataset row to a validated ``CarListing``.

    Raises ``ValueError`` (``ValidationError`` included) or ``TypeError`` when the
    row cannot be mapped. Values are never adjusted to make a row pass; rejoining a
    split make is a repair of the source's format, not an adjustment.
    """
    miles = _parse_number(raw.get("milage"), "milage")
    make, model = rejoin_two_word_make(raw.get("brand"), raw.get("model"))
    return CarListing(
        make=make,
        model=model,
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


def discard_wrong_make_listings(results: Mapping[str, MappingResult]) -> dict[str, MappingResult]:
    """Remove listings whose exact model text belongs to another make, in every split.

    Makes are counted over all splits together: the rule reads only make and model
    texts (never the price), and the app serves all splits as one set of listings.
    """
    make_counts = _count_makes_per_model(results.values())
    return {
        split: _discard_from_split(split, result, make_counts) for split, result in results.items()
    }


def _count_makes_per_model(results: Iterable[MappingResult]) -> dict[str, Counter[str]]:
    """Rows of each make for each exact model text."""
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for result in results:
        for listing in result.listings:
            counts[listing.model][listing.make] += 1
    return counts


def _home_make(make_counts: Counter[str]) -> str:
    """The make with most rows of a model text; a tie goes to the first name, for stable logs."""
    return min(make_counts, key=lambda make: (-make_counts[make], make))


def _belongs_to_another_make(listing: CarListing, make_counts: Counter[str]) -> bool:
    """Whether another make has strong evidence of owning this listing's model text."""
    home_make = _home_make(make_counts)
    home_rows = make_counts[home_make]
    return (
        home_make != listing.make
        and home_rows >= HOME_MAKE_MIN_ROWS
        and home_rows >= HOME_MAKE_MIN_RATIO * make_counts[listing.make]
    )


def _discard_from_split(
    split: str, result: MappingResult, make_counts: Mapping[str, Counter[str]]
) -> MappingResult:
    """Filter one split, logging each discarded listing at DEBUG and the total at INFO."""
    kept: list[CarListing] = []
    for listing in result.listings:
        counts = make_counts[listing.model]
        if not _belongs_to_another_make(listing, counts):
            kept.append(listing)
            continue
        home_make = _home_make(counts)
        logger.debug(
            "Discarding %s %r: %d rows under %s, %d under %s",
            listing.make,
            listing.model,
            counts[home_make],
            home_make,
            counts[listing.make],
            listing.make,
        )
    discarded = len(result.listings) - len(kept)
    logger.info("%s: discarded %d rows whose model belongs to another make", split, discarded)
    return replace(result, listings=kept, rows_discarded=result.rows_discarded + discarded)


def download_listings(
    revision: str = REVISION, max_skipped_fraction: float = MAX_SKIPPED_FRACTION
) -> dict[str, MappingResult]:
    """Download the dataset from Hugging Face, map each split and discard wrong-make rows."""
    dataset = load_dataset(SOURCE_ID, revision=revision)
    results = {split: map_rows(dataset[split], max_skipped_fraction) for split in SPLITS}
    return discard_wrong_make_listings(results)
