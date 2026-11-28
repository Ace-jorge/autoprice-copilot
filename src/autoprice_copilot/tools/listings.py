"""The ``search_similar_listings`` tool. Works only with ``CarListing`` from the schema."""

import re
import statistics
import unicodedata
from collections.abc import Sequence
from itertools import pairwise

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
        # Nothing to look for: without this, "?" would match everything.
        return SimilarListingsResult(total_matches=0, median_price=None, currency=None, listings=[])
    matches = [
        listing
        for listing in listings
        if abs(listing.year - request.year) <= year_window
        and (request.transmission is None or listing.transmission == request.transmission)
        and _matches(make_tokens, _tokens(listing.make))
        and _matches(model_tokens, _tokens(listing.model))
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


def _matches(requested: list[str], listed: list[str]) -> bool:
    """Every requested word is in the listing, by itself or glued to a neighbour.

    Gluing lets "CX5", "CX-5" and "CX 5" be the same word, and "Mazda 3" find "Mazda3"
    (issue #20). Only neighbours glue, on both sides: if a letter and a number could come
    from anywhere in the listing, "S3" would find "Q3 45 S line". A request that matched
    before still matches, because each of its words still covers itself.
    """
    if not requested:
        return False
    glued = {left + right for left, right in pairwise(listed) if _glues(left, right)}
    listed_words = set(listed) | glued
    covered = [word in listed_words for word in requested]
    for index, (left, right) in enumerate(pairwise(requested)):
        if _glues(left, right) and left + right in listed_words:
            covered[index] = covered[index + 1] = True
    return all(covered)


def _glues(left: str, right: str) -> bool:
    """A letter group and the number next to it read as one word ("cx" + "5", "335" + "i").

    Decimal numbers never glue: "2.5" is an engine displacement, not part of a name (#6).
    """
    return "." not in left and "." not in right and left[-1].isdigit() != right[0].isdigit()


def _tokens(text: str) -> list[str]:
    """Whole words without accents, so "RS" does not match "Versa", "F-150" matches "F 150"
    and "Huracán" matches "Huracan" (without this, "á" would split it into "hurac" + "n").

    A decimal number such as an engine displacement ("2.5") is one token: split into "2"
    and "5", its "5" would complete "CX-5" and "CX-30 2.5" would match it. Only a dot
    between digits is kept, so "ID.4" still splits and matches "ID 4". The order is kept
    because ``_matches`` glues neighbouring words.
    """
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return _TOKEN.findall(without_accents)


def _distance(listing: CarListing, request: SimilarListingsInput) -> tuple[int, int]:
    """Year difference first, then mileage difference (when the user gave mileage)."""
    mileage_gap = 0 if request.mileage_km is None else abs(listing.mileage_km - request.mileage_km)
    return abs(listing.year - request.year), mileage_gap
