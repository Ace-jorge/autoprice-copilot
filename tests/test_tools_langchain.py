"""Tests for the LangChain wrappers: the schema the LLM sees and how calls run."""

import json
from typing import Any

import pytest
from fakes import FakePriceModel, FakeRetriever, retrieved_chunk
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool

from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
from autoprice_copilot.tools.models import (
    PriceEstimateResult,
    SearchDocsResult,
    SimilarListingsResult,
    ToolError,
)
from autoprice_copilot.tools.toolbox import Toolbox

CAMRY_ARGUMENTS: dict[str, Any] = {
    "make": "Toyota",
    "model": "Camry",
    "year": 2018,
    "mileage_km": 80_000,
    "transmission": "automatic",
}


@pytest.fixture
def tools(sample_listings: list[CarListing]) -> dict[str, BaseTool]:
    built = build_langchain_tools(
        Toolbox(
            price_model=FakePriceModel(),
            listings=sample_listings,
            similar_listings_limit=3,
            similar_listings_year_window=2,
            retriever=FakeRetriever([retrieved_chunk(0.9)]),
            docs_min_score=0.8,
        )
    )
    return {tool.name: tool for tool in built}


def test_tools_have_the_expected_names_and_descriptions(tools: dict[str, BaseTool]) -> None:
    assert set(tools) == {"estimate_price", "search_similar_listings", "search_docs"}
    assert all(tool.description for tool in tools.values())


def test_estimate_price_schema_for_the_llm(tools: dict[str, BaseTool]) -> None:
    parameters = convert_to_openai_tool(tools["estimate_price"])["function"]["parameters"]

    assert set(parameters["required"]) == {"make", "model", "year", "mileage_km", "transmission"}
    assert parameters["properties"]["transmission"]["enum"] == ["manual", "automatic", "other"]
    assert "kilometers" in parameters["properties"]["mileage_km"]["description"]


def test_search_similar_listings_schema_for_the_llm(tools: dict[str, BaseTool]) -> None:
    function = convert_to_openai_tool(tools["search_similar_listings"])["function"]

    assert set(function["parameters"]["required"]) == {"make", "model", "year"}


def test_search_docs_schema_for_the_llm(tools: dict[str, BaseTool]) -> None:
    parameters = convert_to_openai_tool(tools["search_docs"])["function"]["parameters"]

    assert parameters["required"] == ["query"]
    assert parameters["properties"]["query"]["type"] == "string"


def test_search_docs_tool_returns_result_json(tools: dict[str, BaseTool]) -> None:
    output = tools["search_docs"].invoke({"query": "¿Qué reviso en el REPUVE?"})

    result = SearchDocsResult.model_validate_json(output)
    assert result.found is True
    assert result.sources == [retrieved_chunk(0.9)]


def test_estimate_price_tool_returns_result_json(tools: dict[str, BaseTool]) -> None:
    output = tools["estimate_price"].invoke(CAMRY_ARGUMENTS)

    result = PriceEstimateResult.model_validate_json(output)
    assert result.estimated_price == 20_000
    assert result.currency == "USD"


def test_search_similar_listings_tool_returns_result_json(
    tools: dict[str, BaseTool], sample_listings: list[CarListing]
) -> None:
    first = sample_listings[0]
    arguments = {"make": first.make, "model": first.model, "year": first.year}

    result = SimilarListingsResult.model_validate_json(
        tools["search_similar_listings"].invoke(arguments)
    )

    assert result.total_matches >= 1
    assert first in result.listings


@pytest.mark.parametrize(
    ("tool_name", "arguments", "field"),
    [
        pytest.param(
            "estimate_price",
            {key: value for key, value in CAMRY_ARGUMENTS.items() if key != "year"},
            "year",
            id="estimate-missing-year",
        ),
        pytest.param(
            "estimate_price",
            CAMRY_ARGUMENTS | {"transmission": "tiptronic"},
            "transmission",
            id="estimate-unknown-transmission",
        ),
        pytest.param(
            "search_similar_listings",
            {"make": "", "model": "Camry", "year": 2018},
            "make",
            id="search-empty-make",
        ),
        pytest.param("search_docs", {"query": "  "}, "query", id="docs-empty-query"),
    ],
)
def test_invalid_arguments_return_structured_error_json(
    tools: dict[str, BaseTool], tool_name: str, arguments: dict[str, Any], field: str
) -> None:
    output = tools[tool_name].invoke(arguments)

    error = ToolError.model_validate(json.loads(output))
    assert error.error_code == "invalid_input"
    assert field in error.message
