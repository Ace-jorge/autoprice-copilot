"""LangChain wrappers of the tools, for function calling.

The wrappers only parse arguments and serialize results to JSON; the logic lives in
``tools.pricing``, ``tools.listings`` and ``tools.docs``, reached through the injected
``Toolbox``. Dependencies are never created here.
"""

from collections.abc import Callable
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, ValidationError

from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_DESCRIPTION,
    ESTIMATE_PRICE_TOOL_NAME,
    SEARCH_DOCS_DESCRIPTION,
    SEARCH_DOCS_TOOL_NAME,
    SEARCH_SIMILAR_LISTINGS_DESCRIPTION,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
    EstimatePriceInput,
    SearchDocsInput,
    SimilarListingsInput,
    ToolError,
)
from autoprice_copilot.tools.toolbox import Toolbox


def build_langchain_tools(toolbox: Toolbox) -> list[BaseTool]:
    """Build ``estimate_price``, ``search_similar_listings`` and ``search_docs``."""

    def run_estimate_price(**arguments: Any) -> str:
        return toolbox.estimate_price(EstimatePriceInput(**arguments)).model_dump_json()

    def run_search_similar_listings(**arguments: Any) -> str:
        return toolbox.search_similar_listings(SimilarListingsInput(**arguments)).model_dump_json()

    def run_search_docs(**arguments: Any) -> str:
        return toolbox.search_docs(SearchDocsInput(**arguments)).model_dump_json()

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
