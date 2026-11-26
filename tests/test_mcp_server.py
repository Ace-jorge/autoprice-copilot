"""Tests for the MCP server through the real MCP client, connected in memory.

The protocol is real (``mcp.Client`` against ``create_server``); only the ports behind the
``Toolbox`` are test doubles, so no network, keys, model or index are needed.
"""

import json
from typing import Any

import pytest
from fakes import FailingRetriever, FakePriceModel, FakeRetriever, retrieved_chunk
from mcp import Client
from mcp.types import CallToolResult, Tool
from pydantic import BaseModel

from autoprice_copilot.agent.prompts import MCP_SERVER_INSTRUCTIONS, SYSTEM_PROMPT_VERSION
from autoprice_copilot.mcp_server.server import create_server
from autoprice_copilot.pricing.radar import AutoPriceRadarModel
from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.docs import NOT_FOUND_NOTE
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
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
)
from autoprice_copilot.tools.pricing import US_PROXY_NOTE
from autoprice_copilot.tools.toolbox import Toolbox

pytestmark = pytest.mark.anyio

CAMRY: dict[str, Any] = {
    "make": "Toyota",
    "model": "Camry",
    "year": 2018,
    "mileage_km": 80_000,
    "transmission": "automatic",
}
HURACAN = CarListing(
    make="Lamborghini",
    model="Huracan EVO",
    year=2020,
    mileage_km=15_000,
    transmission="automatic",
    price=250_000.0,
    currency="USD",
    source="test",
)
INPUT_MODELS: dict[str, type[BaseModel]] = {
    ESTIMATE_PRICE_TOOL_NAME: EstimatePriceInput,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME: SimilarListingsInput,
    SEARCH_DOCS_TOOL_NAME: SearchDocsInput,
}


def make_toolbox(listings: list[CarListing], **overrides: Any) -> Toolbox:
    values: dict[str, Any] = {
        "price_model": FakePriceModel(),
        "listings": listings,
        "similar_listings_limit": 3,
        "similar_listings_year_window": 2,
        "retriever": FakeRetriever([retrieved_chunk(0.9)]),
        "docs_min_score": 0.8,
    }
    values.update(overrides)
    return Toolbox(**values)


async def call(toolbox: Toolbox, name: str, arguments: dict[str, Any]) -> CallToolResult:
    async with Client(create_server(toolbox)) as client:
        return await client.call_tool(name, arguments)


async def list_tools(toolbox: Toolbox) -> dict[str, Tool]:
    async with Client(create_server(toolbox)) as client:
        return {tool.name: tool for tool in (await client.list_tools()).tools}


def text_of(result: CallToolResult) -> str:
    return "".join(block.text for block in result.content if block.type == "text")


def assert_project_error(result: CallToolResult, error_code: str) -> None:
    """A business error: flagged for the client, with the project's ``error_code``."""
    assert result.is_error is True
    assert result.structured_content is None
    assert json.loads(text_of(result))["error_code"] == error_code


# Discovery


async def test_lists_exactly_the_three_project_tools(sample_listings: list[CarListing]) -> None:
    tools = await list_tools(make_toolbox(sample_listings))

    assert set(tools) == {
        ESTIMATE_PRICE_TOOL_NAME,
        SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
        SEARCH_DOCS_TOOL_NAME,
    }


async def test_tool_descriptions_match_function_calling_descriptions(
    sample_listings: list[CarListing],
) -> None:
    tools = await list_tools(make_toolbox(sample_listings))
    langchain = {tool.name: tool for tool in build_langchain_tools(make_toolbox(sample_listings))}

    assert tools[ESTIMATE_PRICE_TOOL_NAME].description == ESTIMATE_PRICE_DESCRIPTION
    assert tools[SEARCH_SIMILAR_LISTINGS_TOOL_NAME].description == (
        SEARCH_SIMILAR_LISTINGS_DESCRIPTION
    )
    assert tools[SEARCH_DOCS_TOOL_NAME].description == SEARCH_DOCS_DESCRIPTION
    assert all(tools[name].description == tool.description for name, tool in langchain.items())


async def test_tools_are_annotated_read_only_idempotent_and_closed_world(
    sample_listings: list[CarListing],
) -> None:
    tools = await list_tools(make_toolbox(sample_listings))

    for tool in tools.values():
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.idempotent_hint is True
        assert tool.annotations.open_world_hint is False


def _shape(schema: dict[str, Any]) -> dict[str, Any]:
    """What the client relies on: description, enum and base type(s) of one property.

    Constraints (``minimum``, ``minLength``) are left out on purpose: they live only in the
    Pydantic models, so a violation comes back as the project's ``invalid_input`` error.
    """
    variants = schema.get("anyOf", [schema])
    enums = [value for variant in variants for value in variant.get("enum", [])]
    return {
        "description": schema.get("description"),
        "enum": sorted(enums),
        "types": sorted(variant.get("type", "") for variant in variants),
    }


async def test_input_schemas_match_pydantic_input_models(
    sample_listings: list[CarListing],
) -> None:
    tools = await list_tools(make_toolbox(sample_listings))

    for name, input_model in INPUT_MODELS.items():
        expected = input_model.model_json_schema()
        actual = tools[name].input_schema
        assert set(actual["properties"]) == set(expected["properties"]), name
        assert set(actual.get("required", [])) == set(expected.get("required", [])), name
        for field, field_schema in expected["properties"].items():
            assert _shape(actual["properties"][field]) == _shape(field_schema), (name, field)


async def test_tools_publish_their_result_schemas(sample_listings: list[CarListing]) -> None:
    tools = await list_tools(make_toolbox(sample_listings))

    assert "estimated_price" in tools[ESTIMATE_PRICE_TOOL_NAME].output_schema["properties"]
    assert "total_matches" in tools[SEARCH_SIMILAR_LISTINGS_TOOL_NAME].output_schema["properties"]
    assert "sources" in tools[SEARCH_DOCS_TOOL_NAME].output_schema["properties"]


async def test_server_sends_instructions_on_connect(sample_listings: list[CarListing]) -> None:
    async with Client(create_server(make_toolbox(sample_listings))) as client:
        assert client.instructions == MCP_SERVER_INSTRUCTIONS


def test_mcp_instructions_do_not_change_the_system_prompt_version() -> None:
    # The phase 4 evaluation was run with this prompt; MCP must not alter it.
    assert SYSTEM_PROMPT_VERSION == "c261f27c47a9"


# Successful calls


async def test_estimate_price_returns_structured_estimate_with_us_proxy_note(
    sample_listings: list[CarListing],
) -> None:
    result = await call(make_toolbox(sample_listings), ESTIMATE_PRICE_TOOL_NAME, CAMRY)

    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["currency"] == "USD"
    assert result.structured_content["estimated_price"] == 20_000.0
    assert result.structured_content["data_note"] == US_PROXY_NOTE


async def test_estimate_price_text_matches_langchain_tool_output(
    sample_listings: list[CarListing],
) -> None:
    toolbox = make_toolbox(sample_listings)
    langchain = {tool.name: tool for tool in build_langchain_tools(toolbox)}

    result = await call(toolbox, ESTIMATE_PRICE_TOOL_NAME, CAMRY)

    assert text_of(result) == langchain[ESTIMATE_PRICE_TOOL_NAME].invoke(CAMRY)


async def test_search_similar_listings_matches_accented_model_names(
    sample_listings: list[CarListing],
) -> None:
    toolbox = make_toolbox([*sample_listings, HURACAN])
    arguments = {"make": "Lamborghini", "model": "Huracán", "year": 2020}

    result = await call(toolbox, SEARCH_SIMILAR_LISTINGS_TOOL_NAME, arguments)

    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["total_matches"] == 1
    assert result.structured_content["listings"][0]["model"] == "Huracan EVO"


async def test_search_similar_listings_with_no_matches_is_not_an_error(
    sample_listings: list[CarListing],
) -> None:
    arguments = {"make": "Pegassi", "model": "Zentorno", "year": 2020}

    result = await call(make_toolbox(sample_listings), SEARCH_SIMILAR_LISTINGS_TOOL_NAME, arguments)

    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["total_matches"] == 0
    assert result.structured_content["listings"] == []


async def test_search_docs_returns_sources_with_citation_metadata(
    sample_listings: list[CarListing],
) -> None:
    result = await call(make_toolbox(sample_listings), SEARCH_DOCS_TOOL_NAME, {"query": "REPUVE"})

    assert result.is_error is False
    assert result.structured_content is not None
    source = result.structured_content["sources"][0]
    assert result.structured_content["found"] is True
    assert source["document_id"] == "repuve-consulta"
    assert source["title"] == "Consulta en el REPUVE"
    assert source["section"] == "Qué revisar"
    assert source["text"]


async def test_search_docs_below_threshold_returns_not_found_with_note(
    sample_listings: list[CarListing],
) -> None:
    toolbox = make_toolbox(sample_listings, retriever=FakeRetriever([retrieved_chunk(0.5)]))

    result = await call(toolbox, SEARCH_DOCS_TOOL_NAME, {"query": "caballos Countach 1985"})

    assert result.is_error is False
    assert result.structured_content == {"found": False, "sources": [], "note": NOT_FOUND_NOTE}


# Errors


async def test_estimate_price_with_unavailable_model_returns_is_error_with_error_code(
    sample_listings: list[CarListing],
) -> None:
    toolbox = make_toolbox(sample_listings, price_model=AutoPriceRadarModel())

    result = await call(toolbox, ESTIMATE_PRICE_TOOL_NAME, CAMRY)

    assert_project_error(result, "price_model_unavailable")


async def test_estimate_price_with_invalid_year_returns_invalid_input_error(
    sample_listings: list[CarListing],
) -> None:
    arguments = {**CAMRY, "year": 1850}

    result = await call(make_toolbox(sample_listings), ESTIMATE_PRICE_TOOL_NAME, arguments)

    assert_project_error(result, "invalid_input")
    assert "year" in json.loads(text_of(result))["message"]


async def test_search_similar_listings_with_empty_make_returns_invalid_input_error(
    sample_listings: list[CarListing],
) -> None:
    arguments = {"make": "  ", "model": "Camry", "year": 2018}

    result = await call(make_toolbox(sample_listings), SEARCH_SIMILAR_LISTINGS_TOOL_NAME, arguments)

    assert_project_error(result, "invalid_input")
    assert "make" in json.loads(text_of(result))["message"]


async def test_search_docs_with_blank_query_returns_invalid_input_error(
    sample_listings: list[CarListing],
) -> None:
    retriever = FakeRetriever([retrieved_chunk(0.9)])
    toolbox = make_toolbox(sample_listings, retriever=retriever)

    result = await call(toolbox, SEARCH_DOCS_TOOL_NAME, {"query": "   "})

    assert_project_error(result, "invalid_input")
    assert retriever.queries == []


async def test_search_docs_with_unavailable_index_returns_docs_unavailable_error(
    sample_listings: list[CarListing],
) -> None:
    toolbox = make_toolbox(sample_listings, retriever=FailingRetriever())

    result = await call(toolbox, SEARCH_DOCS_TOOL_NAME, {"query": "REPUVE"})

    assert_project_error(result, "docs_unavailable")


async def test_wrong_argument_type_is_rejected_without_traceback(
    sample_listings: list[CarListing],
) -> None:
    arguments = {**CAMRY, "year": "two thousand"}

    result = await call(make_toolbox(sample_listings), ESTIMATE_PRICE_TOOL_NAME, arguments)

    assert result.is_error is True
    assert "year" in text_of(result)
    assert "Traceback" not in text_of(result)


async def test_unknown_tool_is_rejected(sample_listings: list[CarListing]) -> None:
    result = await call(make_toolbox(sample_listings), "convert_to_pesos", {"amount": 1})

    assert result.is_error is True
    assert "convert_to_pesos" in text_of(result)
