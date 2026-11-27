"""The ``search_similar_listings`` tool. Works only with ``CarListing`` from the schema."""

import re
import statistics
import unicodedata
from collections.abc import Sequence

from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.models import SimilarListingsInput, SimilarListingsResult

_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)+|[a-z0-9]+")


def search_similar_listings(
    listings: Sequence[CarListing], request: SimilarListingsInput, limit: int, year_window: int
) -> SimilarListingsResult:
    """Listings of the same make and model within ``year_window`` years, closest first.

    The median is computed over all matches, not only the ``limit`` returned, and only
    when they share one currency: a median across USD and MXN would be meaningless.
    A make or model with no letters or digits (``"---"``, ``"?"``) matches nothing.
    """
    make_tokens = _tokens(request.make)
    model_tokens = _tokens(request.model)
    if not make_tokens or not model_tokens:
        # An empty set is a subset of every set: without this, "?" would match everything.
        return SimilarListingsResult(total_matches=0, median_price=None, currency=None, listings=[])
    matches = [
        listing
        for listing in listings
        if abs(listing.year - request.year) <= year_window
        and (request.transmission is None or listing.transmission == request.transmission)
        and make_tokens <= _tokens(listing.make)
        and model_tokens <= _tokens(listing.model)
    ]
    matches.sort(key=lambda listing: _distance(listing, request))
    currencies = {listing.currency for listing in matches}
    currency = currencies.pop() if len(currencies) == 1 else None
    median = statistics.median(listing.price for listing in matches) if currency else None
    return SimilarListingsResult(
        total_matches=len(matches),
        median_price=median,
        currency=currency,
        listings=matches[:limit],
    )


def _tokens(text: str) -> set[str]:
    """Whole words without accents, so "RS" does not match "Versa", "F-150" matches "F 150"
    and "Huracán" matches "Huracan" (without this, "á" would split it into "hurac" + "n").

    A decimal number such as an engine displacement ("2.5") is one token: split into "2"
    and "5", its "5" would complete "CX-5" and "CX-30 2.5" would match it. Only a dot
    between digits is kept, so "ID.4" still splits and matches "ID 4".
    """
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return set(_TOKEN.findall(without_accents))


def _distance(listing: CarListing, request: SimilarListingsInput) -> tuple[int, int]:
    """Year difference first, then mileage difference (when the user gave mileage)."""
    mileage_gap = 0 if request.mileage_km is None else abs(listing.mileage_km - request.mileage_km)
    return abs(listing.year - request.year), mileage_gap
