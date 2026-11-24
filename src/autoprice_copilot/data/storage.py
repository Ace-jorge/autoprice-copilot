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
        raise FileNotFoundError(f"{path} not found. Run: uv run python scripts/download_data.py")
    rows = pq.read_table(path).to_pylist()
    return [CarListing.model_validate(row) for row in rows]
