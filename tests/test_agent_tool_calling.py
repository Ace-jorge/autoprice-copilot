"""Tests for the minimal function-calling loop, with a scripted fake chat model."""

import json
from typing import Any

import pytest
from fakes import (
    FakePriceModel,
    FakeRetriever,
    FakeToolCallingModel,
    retrieved_chunk,
    tool_call_message,
)
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from autoprice_copilot.agent.prompts import SYSTEM_PROMPT
from autoprice_copilot.agent.tool_calling import (
    INCOMPLETE_ANSWER,
    MAX_TOOL_ROUNDS,
    answer_with_tools,
)
from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
from autoprice_copilot.tools.models import SEARCH_DOCS_TOOL_NAME

QUESTION = "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
CAMRY: dict[str, Any] = {
    "make": "Toyota",
    "model": "Camry",
    "year": 2018,
    "mileage_km": 80_000,
    "transmission": "automatic",
}


@pytest.fixture
def tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    return build_langchain_tools(
        price_model=FakePriceModel(),
        listings=sample_listings,
        similar_listings_limit=3,
        similar_listings_year_window=2,
        retriever=FakeRetriever([]),
        docs_min_score=0.8,
    )


def tool_messages(model: FakeToolCallingModel, call_number: int) -> list[ToolMessage]:
    return [message for message in model.calls[call_number] if isinstance(message, ToolMessage)]


def test_answer_with_tools_executes_requested_tool_and_returns_final_answer(
    tools: list[BaseTool],
) -> None:
    model = FakeToolCallingModel(
        responses=[tool_call_message(("estimate_price", CAMRY)), AIMessage("Vale 20,000 USD.")]
    )

    result = answer_with_tools(model, tools, QUESTION)

    assert result.completed
    assert result.answer == "Vale 20,000 USD."
    assert result.rounds == 1
    assert [call.name for call in result.tool_calls] == ["estimate_price"]
    [tool_message] = tool_messages(model, 1)
    assert tool_message.tool_call_id == "call-0"
    assert json.loads(tool_message.content)["estimated_price"] == 20_000


def test_two_tool_calls_in_one_response_run_in_order(tools: list[BaseTool]) -> None:
    search = {"make": "Toyota", "model": "Camry", "year": 2018}
    model = FakeToolCallingModel(
        responses=[
            tool_call_message(("estimate_price", CAMRY), ("search_similar_listings", search)),
            AIMessage("Listo."),
        ]
    )

    result = answer_with_tools(model, tools, QUESTION)

    assert [call.name for call in result.tool_calls] == [
        "estimate_price",
        "search_similar_listings",
    ]
    assert [message.tool_call_id for message in tool_messages(model, 1)] == ["call-0", "call-1"]


def test_answer_without_tool_calls_is_returned_directly(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Hola, puedo estimar precios.")])

    result = answer_with_tools(model, tools, "Hola")

    assert result.completed
    assert result.answer == "Hola, puedo estimar precios."
    assert result.tool_calls == []
    assert len(model.calls) == 1


def test_tool_errors_are_given_back_to_the_llm(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[
            tool_call_message(("estimate_price", CAMRY | {"year": 1850})),
            AIMessage("El año no es válido."),
        ]
    )

    result = answer_with_tools(model, tools, QUESTION)

    assert result.completed
    [tool_message] = tool_messages(model, 1)
    assert json.loads(tool_message.content)["error_code"] == "invalid_input"


def test_unknown_tool_becomes_a_structured_error(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[tool_call_message(("get_weather", {"city": "CDMX"})), AIMessage("Perdón.")]
    )

    answer_with_tools(model, tools, QUESTION)

    [tool_message] = tool_messages(model, 1)
    error = json.loads(tool_message.content)
    assert error["error_code"] == "unknown_tool"
    assert "estimate_price" in error["message"]


def test_loop_stops_after_max_tool_rounds(tools: list[BaseTool]) -> None:
    endless = [tool_call_message(("estimate_price", CAMRY)) for _ in range(MAX_TOOL_ROUNDS + 1)]
    model = FakeToolCallingModel(responses=endless)

    result = answer_with_tools(model, tools, QUESTION)

    assert not result.completed
    assert result.answer == INCOMPLETE_ANSWER
    assert len(model.calls) == MAX_TOOL_ROUNDS + 1 == 4
    assert len(result.tool_calls) == MAX_TOOL_ROUNDS


def test_invalid_tool_call_arguments_end_the_loop_as_incomplete(tools: list[BaseTool]) -> None:
    broken = AIMessage(
        content="",
        invalid_tool_calls=[
            {
                "type": "invalid_tool_call",
                "name": "estimate_price",
                "args": '{"make": "Toyota", "year": 20',
                "id": "call-0",
                "error": "Malformed JSON",
            }
        ],
    )
    model = FakeToolCallingModel(responses=[broken])

    result = answer_with_tools(model, tools, QUESTION)

    assert result.completed is False
    assert result.answer == INCOMPLETE_ANSWER
    assert len(model.calls) == 1
    assert result.tool_calls == []


def test_empty_answer_without_tool_calls_is_incomplete(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[AIMessage(content="")])

    result = answer_with_tools(model, tools, QUESTION)

    assert result.completed is False
    assert result.answer == INCOMPLETE_ANSWER


def test_answer_text_ignores_non_text_content_blocks(tools: list[BaseTool]) -> None:
    blocks = [{"type": "thinking", "thinking": "internal"}, {"type": "text", "text": "Hola"}]
    model = FakeToolCallingModel(responses=[AIMessage(content=blocks)])

    result = answer_with_tools(model, tools, "Hola")

    assert result.answer == "Hola"


def test_original_ai_message_stays_untouched_in_history(tools: list[BaseTool]) -> None:
    signed = AIMessage(
        content=[{"type": "text", "text": ""}],
        tool_calls=tool_call_message(("estimate_price", CAMRY)).tool_calls,
        additional_kwargs={"signature": "opaque-thought-signature"},
    )
    model = FakeToolCallingModel(responses=[signed, AIMessage("Listo.")])

    answer_with_tools(model, tools, QUESTION)

    [sent_back] = [message for message in model.calls[1] if isinstance(message, AIMessage)]
    assert sent_back.content == signed.content
    assert sent_back.additional_kwargs == signed.additional_kwargs
    assert sent_back.tool_calls == signed.tool_calls


def test_first_message_is_the_system_prompt_and_tools_are_bound(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Hola.")])

    answer_with_tools(model, tools, "Hola")

    first = model.calls[0][0]
    assert isinstance(first, SystemMessage)
    assert first.content == SYSTEM_PROMPT
    assert [tool.name for tool in model.bound_tools] == [tool.name for tool in tools]


@pytest.fixture
def docs_tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    """Tools whose retriever finds one fragment above the threshold."""
    return build_langchain_tools(
        price_model=FakePriceModel(),
        listings=sample_listings,
        similar_listings_limit=3,
        similar_listings_year_window=2,
        retriever=FakeRetriever([retrieved_chunk(0.9)]),
        docs_min_score=0.8,
    )


def test_document_answer_gets_sources_appended(docs_tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[
            tool_call_message((SEARCH_DOCS_TOOL_NAME, {"query": "REPUVE"})),
            AIMessage("Revisa que no tenga reporte de robo."),
        ]
    )

    result = answer_with_tools(model, docs_tools, "Que reviso en el REPUVE?")

    assert result.completed
    assert result.sources == [retrieved_chunk(0.9)]
    assert result.answer.startswith("Revisa que no tenga reporte de robo.\n\nFuentes:\n1. ")
    assert "(repuve-consulta)" in result.answer


def test_not_found_document_answer_has_no_sources(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[
            tool_call_message((SEARCH_DOCS_TOOL_NAME, {"query": "Countach"})),
            AIMessage("No tengo informacion sobre eso en mis documentos."),
        ]
    )

    result = answer_with_tools(model, tools, "Cuantos caballos tiene un Countach?")

    assert result.completed
    assert result.sources == []
    assert result.answer == "No tengo informacion sobre eso en mis documentos."


def test_incomplete_answer_carries_no_sources(docs_tools: list[BaseTool]) -> None:
    endless = [
        tool_call_message((SEARCH_DOCS_TOOL_NAME, {"query": "REPUVE"}))
        for _ in range(MAX_TOOL_ROUNDS + 1)
    ]
    model = FakeToolCallingModel(responses=endless)

    result = answer_with_tools(model, docs_tools, "Que reviso en el REPUVE?")

    assert result.completed is False
    assert result.answer == INCOMPLETE_ANSWER
    assert result.sources == []
