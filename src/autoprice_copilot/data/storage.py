"""Local storage of listings as Parquet files.

``pyarrow`` is used directly (not pandas) so missing values come back as ``None``
instead of ``NaN``, which is what the Pydantic schema expects.
"""

from collections.abc import Sequence
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from autoprice_copilot.schema import CarListing

LISTINGS_FILE_SUFFIX = ".parquet"
DOWNLOAD_INSTRUCTIONS = "Run: uv run python scripts/download_data.py"


class ListingsNotAvailableError(RuntimeError):
    """Raised when there are no stored listings to load (they were never downloaded)."""


def split_path(listings_dir: Path, split: str) -> Path:
    """Path of the Parquet file that stores one split of listings."""
    return listings_dir / f"{split}{LISTINGS_FILE_SUFFIX}"


def save_listings(listings: Sequence[CarListing], path: Path) -> None:
    """Write listings to a Parquet file, creating its folder if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist([listing.model_dump() for listing in listings])
    pq.write_table(table, path)


def load_listings(path: Path) -> list[CarListing]:
    """Read listings from a Parquet file, validating every row against the schema."""
    if not path.is_file():
        raise FileNotFoundError(f"{path} not found. {DOWNLOAD_INSTRUCTIONS}")
    rows = pq.read_table(path).to_pylist()
    return [CarListing.model_validate(row) for row in rows]


def load_all_listings(listings_dir: Path) -> list[CarListing]:
    """Read every Parquet file in ``listings_dir`` (all splits), in alphabetical order.

    Reading "whatever is there" keeps callers independent of the split names, which
    belong to each source's mapping module.
    """
    paths = sorted(listings_dir.glob(f"*{LISTINGS_FILE_SUFFIX}")) if listings_dir.is_dir() else []
    if not paths:
        raise ListingsNotAvailableError(f"No listings in {listings_dir}. {DOWNLOAD_INSTRUCTIONS}")
    listings = [listing for path in paths for listing in load_listings(path)]
    if not listings:
        raise ListingsNotAvailableError(
            f"The listing files in {listings_dir} are empty. {DOWNLOAD_INSTRUCTIONS}"
        )
    return listings
