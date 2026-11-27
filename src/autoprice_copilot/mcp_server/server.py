"""The MCP server: the project's three tools over the Model Context Protocol.

Built with ``MCPServer`` (formerly FastMCP) from the official ``mcp`` SDK. Each tool
declares the same fields and descriptions the agent's LLM sees through function calling,
builds the existing input model (where the validation rules live) and calls the
``Toolbox``. The logic is never repeated here: this module only translates to MCP.
"""

from collections.abc import Callable
from typing import Annotated, Any, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel, Field, ValidationError

from autoprice_copilot.agent.prompts import MCP_SERVER_INSTRUCTIONS
from autoprice_copilot.schema import Transmission
from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_DESCRIPTION,
    ESTIMATE_PRICE_TOOL_NAME,
    FUEL_TYPE_DESCRIPTION,
    MAKE_DESCRIPTION,
    MILEAGE_DESCRIPTION,
    MODEL_DESCRIPTION,
    OPTIONAL_MILEAGE_DESCRIPTION,
    OPTIONAL_TRANSMISSION_DESCRIPTION,
    QUERY_DESCRIPTION,
    SEARCH_DOCS_DESCRIPTION,
    SEARCH_DOCS_TOOL_NAME,
    SEARCH_SIMILAR_LISTINGS_DESCRIPTION,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
    TRANSMISSION_DESCRIPTION,
    YEAR_DESCRIPTION,
    EstimatePriceInput,
    PriceEstimateResult,
    SearchDocsInput,
    SearchDocsResult,
    SimilarListingsInput,
    SimilarListingsResult,
    ToolError,
)
from autoprice_copilot.tools.toolbox import Toolbox

SERVER_NAME = "autoprice-copilot"
# The tools change nothing, give the same output for the same input and stay on this machine.
READ_ONLY_TOOL = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)

# Parameters carry only their type: the rules (minimum year, non-empty text) live in the
# input models, so a violation reaches the client as the project's ``invalid_input`` error.
Make = Annotated[str, Field(description=MAKE_DESCRIPTION)]
Model = Annotated[str, Field(description=MODEL_DESCRIPTION)]
Year = Annotated[int, Field(description=YEAR_DESCRIPTION)]

InputT = TypeVar("InputT", bound=BaseModel)


def create_server(toolbox: Toolbox) -> MCPServer:
    """An MCP server with ``estimate_price``, ``search_similar_listings`` and ``search_docs``."""
    server = MCPServer(name=SERVER_NAME, instructions=MCP_SERVER_INSTRUCTIONS)
    _add_estimate_price(server, toolbox)
    _add_search_similar_listings(server, toolbox)
    _add_search_docs(server, toolbox)
    return server


def _add_estimate_price(server: MCPServer, toolbox: Toolbox) -> None:
    @server.tool(
        name=ESTIMATE_PRICE_TOOL_NAME,
        description=ESTIMATE_PRICE_DESCRIPTION,
        annotations=READ_ONLY_TOOL,
    )
    def estimate_price(
        make: Make,
        model: Model,
        year: Year,
        mileage_km: Annotated[int, Field(description=MILEAGE_DESCRIPTION)],
        transmission: Annotated[Transmission, Field(description=TRANSMISSION_DESCRIPTION)],
        fuel_type: Annotated[str | None, Field(description=FUEL_TYPE_DESCRIPTION)] = None,
    ) -> Annotated[CallToolResult, PriceEstimateResult]:
        arguments = {
            "make": make,
            "model": model,
            "year": year,
            "mileage_km": mileage_km,
            "transmission": transmission,
            "fuel_type": fuel_type,
        }
        return _run(toolbox.estimate_price, EstimatePriceInput, arguments)


def _add_search_similar_listings(server: MCPServer, toolbox: Toolbox) -> None:
    @server.tool(
        name=SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
        description=SEARCH_SIMILAR_LISTINGS_DESCRIPTION,
        annotations=READ_ONLY_TOOL,
    )
    def search_similar_listings(
        make: Make,
        model: Model,
        year: Year,
        mileage_km: Annotated[int | None, Field(description=OPTIONAL_MILEAGE_DESCRIPTION)] = None,
        transmission: Annotated[
            Transmission | None, Field(description=OPTIONAL_TRANSMISSION_DESCRIPTION)
        ] = None,
    ) -> Annotated[CallToolResult, SimilarListingsResult]:
        arguments = {
            "make": make,
            "model": model,
            "year": year,
            "mileage_km": mileage_km,
            "transmission": transmission,
        }
        return _run(toolbox.search_similar_listings, SimilarListingsInput, arguments)


def _add_search_docs(server: MCPServer, toolbox: Toolbox) -> None:
    @server.tool(
        name=SEARCH_DOCS_TOOL_NAME, description=SEARCH_DOCS_DESCRIPTION, annotations=READ_ONLY_TOOL
    )
    def search_docs(
        query: Annotated[str, Field(description=QUERY_DESCRIPTION)],
    ) -> Annotated[CallToolResult, SearchDocsResult]:
        return _run(toolbox.search_docs, SearchDocsInput, {"query": query})


def _run(
    tool: Callable[[InputT], BaseModel], input_model: type[InputT], arguments: dict[str, Any]
) -> CallToolResult:
    """Validate ``arguments`` with the tool's input model, run the tool and translate to MCP."""
    try:
        request = input_model(**arguments)
    except ValidationError as error:
        return _error_result(ToolError.from_validation_error(error))
    return _to_call_result(tool(request))


def _to_call_result(result: BaseModel) -> CallToolResult:
    """A result as structured content plus the same JSON text the agent's LLM reads."""
    if isinstance(result, ToolError):
        return _error_result(result)
    return CallToolResult(
        content=[TextContent(type="text", text=result.model_dump_json())],
        structured_content=result.model_dump(mode="json"),
    )


def _error_result(error: ToolError) -> CallToolResult:
    """``isError: true`` so the client knows the tool failed. No structured content: the
    published output schema describes a successful result, not a ``ToolError``.
    """
    return CallToolResult(
        content=[TextContent(type="text", text=error.model_dump_json())], is_error=True
    )
