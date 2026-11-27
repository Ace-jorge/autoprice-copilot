"""Download the used-car dataset from Hugging Face and store it as CarListing Parquet files.

Usage: uv run python scripts/download_data.py
Writes one file per split to LISTINGS_DIR (default: data/listings/, outside git).
"""

import logging
from collections import Counter

from autoprice_copilot.config import Settings
from autoprice_copilot.data.kagglex_cohort4 import REVISION, SOURCE_ID, download_listings
from autoprice_copilot.data.storage import save_listings, split_path

logger = logging.getLogger("download_data")


def main() -> None:
    """Download, map and save every split, logging what was kept, skipped and discarded."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings()
    logger.info("Downloading %s at revision %s", SOURCE_ID, REVISION)
    for split, result in download_listings().items():
        path = split_path(settings.listings_dir, split)
        save_listings(result.listings, path)
        logger.info(
            "%s: read=%d mapped=%d skipped=%d discarded=%d -> %s",
            split,
            result.rows_read,
            len(result.listings),
            result.rows_skipped,
            result.rows_discarded,
            path,
        )
        transmissions = Counter(listing.transmission for listing in result.listings)
        logger.info("%s transmission: %s", split, dict(transmissions.most_common()))


if __name__ == "__main__":
    main()
