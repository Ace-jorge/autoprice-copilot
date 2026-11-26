"""``Toolbox``: the tools' dependencies and settings, gathered once for every entry point.

``wiring.build_toolbox`` builds it; the LangChain wrappers (``tools.langchain_tools``) and
the MCP server receive it already built. That way neither entry point needs the port
types, and limits and thresholds are passed in a single place.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from autoprice_copilot.pricing.base import PriceModel
from autoprice_copilot.rag.base import Retriever
from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.docs import search_docs
from autoprice_copilot.tools.listings import search_similar_listings
from autoprice_copilot.tools.models import (
    EstimatePriceInput,
    PriceEstimateResult,
    SearchDocsInput,
    SearchDocsResult,
    SimilarListingsInput,
    SimilarListingsResult,
    ToolError,
)
from autoprice_copilot.tools.pricing import estimate_price


@dataclass(frozen=True, kw_only=True)
class Toolbox:
    """The three tools over injected ports. Each method only delegates to the tool's logic."""

    price_model: PriceModel
    listings: Sequence[CarListing]
    similar_listings_limit: int
    similar_listings_year_window: int
    retriever: Retriever
    docs_min_score: float

    def estimate_price(self, request: EstimatePriceInput) -> PriceEstimateResult | ToolError:
        """Estimate the price of a car, or explain why it cannot be estimated."""
        return estimate_price(self.price_model, request)

    def search_similar_listings(self, request: SimilarListingsInput) -> SimilarListingsResult:
        """Listings of the same make and model, with the configured limit and year window."""
        return search_similar_listings(
            self.listings,
            request,
            limit=self.similar_listings_limit,
            year_window=self.similar_listings_year_window,
        )

    def search_docs(self, request: SearchDocsInput) -> SearchDocsResult | ToolError:
        """Document fragments above the configured minimum score."""
        return search_docs(self.retriever, request, min_score=self.docs_min_score)
