"""LangChain wrappers of the tools, for function calling.

The wrappers only parse arguments and serialize results to JSON; the logic lives in
``tools.pricing``, ``tools.listings`` and ``tools.docs``. Dependencies are injected, never
created here.
"""

from collections.abc import Callable, Sequence
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, ValidationError

from autoprice_copilot.pricing.base import PriceModel
from autoprice_copilot.rag.base import Retriever
from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.docs import search_docs
from autoprice_copilot.tools.listings import search_similar_listings
from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_TOOL_NAME,
    SEARCH_DOCS_TOOL_NAME,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
    EstimatePriceInput,
    SearchDocsInput,
    SimilarListingsInput,
    ToolError,
)
from autoprice_copilot.tools.pricing import estimate_price

ESTIMATE_PRICE_DESCRIPTION = (
    "Estimate the fair market price of a used car from its features. Returns the "
    "estimated price, a min-max range, the currency and an optional data note. Use it "
    "when the user asks how much a car is worth or what a fair price is."
)
SEARCH_SIMILAR_LISTINGS_DESCRIPTION = (
    "Find real used-car listings similar to a car: same make and model, nearby model "
    "years. Returns the closest listings with their asking prices, the total number of "
    "matches and their median price. Use it to compare a car against the market."
)
SEARCH_DOCS_DESCRIPTION = (
    "Search the assistant's documents about used cars: buying paperwork in Mexico "
    "(REPUVE, invoices, ownership transfer, emissions checks), inspection, maintenance "
    "and technical concepts. Returns relevant fragments with their source, or found=false "
    "when the documents do not cover the question. Use it for technical or buying questions."
)


def build_langchain_tools(
    price_model: PriceModel,
    listings: Sequence[CarListing],
    similar_listings_limit: int,
    similar_listings_year_window: int,
    retriever: Retriever,
    docs_min_score: float,
) -> list[BaseTool]:
    """Build ``estimate_price``, ``search_similar_listings`` and ``search_docs``."""

    def run_estimate_price(**arguments: Any) -> str:
        return estimate_price(price_model, EstimatePriceInput(**arguments)).model_dump_json()

    def run_search_similar_listings(**arguments: Any) -> str:
        result = search_similar_listings(
            listings,
            SimilarListingsInput(**arguments),
            limit=similar_listings_limit,
            year_window=similar_listings_year_window,
        )
        return result.model_dump_json()

    def run_search_docs(**arguments: Any) -> str:
        result = search_docs(retriever, SearchDocsInput(**arguments), min_score=docs_min_score)
        return result.model_dump_json()

    return [
        _structured_tool(
            run_estimate_price,
            ESTIMATE_PRICE_TOOL_NAME,
            ESTIMATE_PRICE_DESCRIPTION,
            EstimatePriceInput,
        ),
        _structured_tool(
            run_search_similar_listings,
            SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
            SEARCH_SIMILAR_LISTINGS_DESCRIPTION,
            SimilarListingsInput,
        ),
        _structured_tool(
            run_search_docs, SEARCH_DOCS_TOOL_NAME, SEARCH_DOCS_DESCRIPTION, SearchDocsInput
        ),
    ]


def _structured_tool(
    function: Callable[..., str], name: str, description: str, args_schema: type[BaseModel]
) -> StructuredTool:
    return StructuredTool.from_function(
        func=function,
        name=name,
        description=description,
        args_schema=args_schema,
        handle_validation_error=_validation_error_json,
    )


def _validation_error_json(error: ValidationError) -> str:
    """Arguments rejected before the tool runs reach the LLM as the same ``ToolError``."""
    return ToolError.from_validation_error(error).model_dump_json()
