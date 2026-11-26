"""Tests for the routes of the LangGraph agent, with scripted fake chat models.

They replace the phase 2 tests of the minimal tool-calling loop; its cases are kept here.
"""

import json
from typing import Any

import pytest
from fakes import (
    FailingRetriever,
    FakePriceModel,
    FakeRetriever,
    FakeToolCallingModel,
    assert_memory_well_formed,
    build_test_agent,
    retrieved_chunk,
    tool_call_message,
)
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from autoprice_copilot.agent.graph import MAX_TOOL_ROUNDS, UNPARSED_ARGUMENTS_ERROR
from autoprice_copilot.agent.prompts import INCOMPLETE_ANSWER, NO_DOCS_ANSWER, SYSTEM_PROMPT
from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
from autoprice_copilot.tools.models import ESTIMATE_PRICE_TOOL_NAME as ESTIMATE
from autoprice_copilot.tools.models import SEARCH_DOCS_TOOL_NAME
from autoprice_copilot.tools.models import SEARCH_SIMILAR_LISTINGS_TOOL_NAME as SEARCH
from autoprice_copilot.tools.toolbox import Toolbox

DOCS = SEARCH_DOCS_TOOL_NAME
QUESTION = "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
SESSION = "session-1"
CAMRY: dict[str, Any] = {
    "make": "Toyota",
    "model": "Camry",
    "year": 2018,
    "mileage_km": 80_000,
    "transmission": "automatic",
}


def make_tools(listings: list[CarListing], retriever: Any) -> list[BaseTool]:
    return build_langchain_tools(
        Toolbox(
            price_model=FakePriceModel(),
            listings=listings,
            similar_listings_limit=3,
            similar_listings_year_window=2,
            retriever=retriever,
            docs_min_score=0.8,
        )
    )


@pytest.fixture
def tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    """The retriever finds nothing above the threshold."""
    return make_tools(sample_listings, FakeRetriever([]))


@pytest.fixture
def docs_tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    """The retriever finds one fragment above the threshold."""
    return make_tools(sample_listings, FakeRetriever([retrieved_chunk(0.9)]))


def tool_messages(model: FakeToolCallingModel, call_number: int) -> list[ToolMessage]:
    return [message for message in model.calls[call_number] if isinstance(message, ToolMessage)]


def invalid_call(call_id: str | None, name: str = ESTIMATE) -> dict[str, Any]:
    return {
        "type": "invalid_tool_call",
        "name": name,
        "args": '{"make": "Toyota", "year": 20',
        "id": call_id,
        "error": "Malformed JSON",
    }


def test_answer_without_tools_ends_after_one_llm_call(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Hola, puedo estimar precios.")])

    result = build_test_agent(tools, ("nvidia_nim", model)).ask("Hola", SESSION)

    assert result.status == "answered" and result.completed
    assert result.answer == "Hola, puedo estimar precios."
    assert result.tool_calls == [] and result.rounds == 0
    assert result.provider == "nvidia_nim"
    assert len(model.calls) == 1


def test_tool_call_runs_tool_and_returns_final_answer(tools: list[BaseTool]) -> None:
    request = tool_call_message((ESTIMATE, CAMRY))
    model = FakeToolCallingModel(responses=[request, AIMessage("Vale 20,000 USD.")])

    result = build_test_agent(tools, ("nvidia_nim", model)).ask(QUESTION, SESSION)

    assert result.completed
    assert result.answer == "Vale 20,000 USD."
    assert result.rounds == 1
    assert [call.name for call in result.tool_calls] == [ESTIMATE]
    assert result.tool_calls[0].arguments == CAMRY
    [tool_message] = tool_messages(model, 1)
    assert tool_message.tool_call_id == request.tool_calls[0]["id"]
    assert json.loads(tool_message.content)["estimated_price"] == 20_000


def test_parallel_tool_calls_all_run_in_the_same_round(tools: list[BaseTool]) -> None:
    search = {"make": "Toyota", "model": "Camry", "year": 2018}
    request = tool_call_message((ESTIMATE, CAMRY), (SEARCH, search))
    model = FakeToolCallingModel(responses=[request, AIMessage("Listo.")])

    result = build_test_agent(tools, ("nvidia_nim", model)).ask(QUESTION, SESSION)

    assert [call.name for call in result.tool_calls] == [ESTIMATE, SEARCH]
    assert result.rounds == 1
    assert [m.tool_call_id for m in tool_messages(model, 1)] == [
        call["id"] for call in request.tool_calls
    ]


def test_tool_errors_are_given_back_to_the_llm(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[
            tool_call_message((ESTIMATE, CAMRY | {"year": 1850})),
            AIMessage("El año no es válido."),
        ]
    )

    result = build_test_agent(tools, ("nvidia_nim", model)).ask(QUESTION, SESSION)

    assert result.completed
    [tool_message] = tool_messages(model, 1)
    assert json.loads(tool_message.content)["error_code"] == "invalid_input"


def test_unknown_tool_returns_structured_error_to_llm(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[tool_call_message(("get_weather", {"city": "CDMX"})), AIMessage("Perdón.")]
    )

    build_test_agent(tools, ("nvidia_nim", model)).ask(QUESTION, SESSION)

    [tool_message] = tool_messages(model, 1)
    error = json.loads(tool_message.content)
    assert error["error_code"] == "unknown_tool"
    assert ESTIMATE in error["message"]


def test_invalid_tool_call_gets_error_message_and_llm_can_retry(tools: list[BaseTool]) -> None:
    broken = AIMessage(content="", invalid_tool_calls=[invalid_call("bad-1")])
    model = FakeToolCallingModel(
        responses=[broken, tool_call_message((ESTIMATE, CAMRY)), AIMessage("Vale 20,000 USD.")]
    )
    agent = build_test_agent(tools, ("nvidia_nim", model))

    result = agent.ask(QUESTION, SESSION)

    assert result.status == "answered"
    assert result.rounds == 2
    [error_message] = tool_messages(model, 1)
    assert error_message.tool_call_id == "bad-1"
    assert json.loads(error_message.content)["error_code"] == "invalid_input"
    invalid, valid = result.tool_calls
    assert invalid.arguments is None and invalid.parse_error == "Malformed JSON"
    assert invalid.raw_arguments == '{"make": "Toyota", "year": 20'
    assert valid.arguments == CAMRY
    assert_memory_well_formed(agent.history(SESSION))


def test_valid_and_invalid_calls_in_one_message_are_all_answered(tools: list[BaseTool]) -> None:
    mixed = tool_call_message((ESTIMATE, CAMRY))
    mixed.invalid_tool_calls = [invalid_call("bad-2", SEARCH)]
    model = FakeToolCallingModel(responses=[mixed, AIMessage("Listo.")])
    agent = build_test_agent(tools, ("nvidia_nim", model))

    agent.ask(QUESTION, SESSION)

    assert len(tool_messages(model, 1)) == 2
    assert_memory_well_formed(agent.history(SESSION))


def test_invalid_tool_call_without_id_gives_up_and_still_counts(tools: list[BaseTool]) -> None:
    broken = AIMessage(content="", invalid_tool_calls=[invalid_call(None)])
    model = FakeToolCallingModel(responses=[broken, AIMessage("Hola de nuevo.")])
    agent = build_test_agent(tools, ("nvidia_nim", model))

    result = agent.ask(QUESTION, SESSION)

    assert result.status == "incomplete" and not result.completed
    assert result.answer == INCOMPLETE_ANSWER
    assert [call.parse_error for call in result.tool_calls] == ["Malformed JSON"]
    assert result.tool_calls[0].output is None
    assert_memory_well_formed(agent.history(SESSION))
    assert agent.ask("Hola", SESSION).answer == "Hola de nuevo."


def test_round_limit_answers_pending_calls_and_marks_incomplete(tools: list[BaseTool]) -> None:
    endless = [tool_call_message((ESTIMATE, CAMRY)) for _ in range(MAX_TOOL_ROUNDS + 1)]
    model = FakeToolCallingModel(responses=[*endless, AIMessage("Siguiente turno.")])
    agent = build_test_agent(tools, ("nvidia_nim", model))

    result = agent.ask(QUESTION, SESSION)

    assert result.status == "incomplete"
    assert result.answer == INCOMPLETE_ANSWER
    assert len(model.calls) == MAX_TOOL_ROUNDS + 1 == 4
    assert result.rounds == MAX_TOOL_ROUNDS
    not_run = json.loads(result.tool_calls[-1].output or "")
    assert not_run["error_code"] == "tool_round_limit"
    assert_memory_well_formed(agent.history(SESSION))
    assert agent.ask("¿Y ahora?", SESSION).answer == "Siguiente turno."


def test_empty_answer_is_incomplete_and_removed_from_memory(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[AIMessage(content=""), AIMessage("Ahora sí.")])
    agent = build_test_agent(tools, ("nvidia_nim", model))

    result = agent.ask(QUESTION, SESSION)

    assert result.status == "incomplete"
    assert result.answer == INCOMPLETE_ANSWER
    assert_memory_well_formed(agent.history(SESSION))
    assert agent.ask("¿Otra vez?", SESSION).answer == "Ahora sí."


def test_answer_text_ignores_non_text_content_blocks(tools: list[BaseTool]) -> None:
    blocks = [{"type": "thinking", "thinking": "internal"}, {"type": "text", "text": "Hola"}]
    model = FakeToolCallingModel(responses=[AIMessage(content=blocks)])

    result = build_test_agent(tools, ("nvidia_nim", model)).ask("Hola", SESSION)

    assert result.answer == "Hola"


def test_docs_not_found_answers_from_code_without_calling_llm_again(
    tools: list[BaseTool],
) -> None:
    # A second LLM call would raise: the fake model has a single response.
    model = FakeToolCallingModel(responses=[tool_call_message((DOCS, {"query": "Countach"}))])

    result = build_test_agent(tools, ("nvidia_nim", model)).ask("¿Caballos del Countach?", SESSION)

    assert result.status == "no_docs" and result.completed
    assert result.answer == NO_DOCS_ANSWER
    assert result.sources == []
    assert len(model.calls) == 1


def test_docs_not_found_with_other_tool_returns_to_llm(tools: list[BaseTool]) -> None:
    request = tool_call_message((ESTIMATE, CAMRY), (DOCS, {"query": "qué revisar"}))
    model = FakeToolCallingModel(responses=[request, AIMessage("Vale 20,000 USD.")])

    result = build_test_agent(tools, ("nvidia_nim", model)).ask(QUESTION, SESSION)

    assert result.status == "answered"
    assert result.answer == "Vale 20,000 USD."


def test_docs_invalid_input_error_returns_to_llm(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[tool_call_message((DOCS, {"query": ""})), AIMessage("Reformulo la búsqueda.")]
    )

    result = build_test_agent(tools, ("nvidia_nim", model)).ask("¿Y el REPUVE?", SESSION)

    assert result.status == "answered"
    [tool_message] = tool_messages(model, 1)
    assert json.loads(tool_message.content)["error_code"] == "invalid_input"


def test_docs_unavailable_returns_to_llm_without_saying_nothing_was_found(
    sample_listings: list[CarListing],
) -> None:
    tools = make_tools(sample_listings, FailingRetriever())
    model = FakeToolCallingModel(
        responses=[tool_call_message((DOCS, {"query": "REPUVE"})), AIMessage("No pude buscar.")]
    )

    result = build_test_agent(tools, ("nvidia_nim", model)).ask("¿Y el REPUVE?", SESSION)

    assert result.status == "answered"
    assert result.answer == "No pude buscar."
    assert NO_DOCS_ANSWER not in result.answer
    [tool_message] = tool_messages(model, 1)
    assert json.loads(tool_message.content)["error_code"] == "docs_unavailable"


def test_docs_found_answer_has_sources_block(docs_tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[
            tool_call_message((DOCS, {"query": "REPUVE"})),
            AIMessage("Revisa que no tenga reporte de robo."),
        ]
    )

    result = build_test_agent(docs_tools, ("nvidia_nim", model)).ask("¿Y el REPUVE?", SESSION)

    assert result.status == "answered"
    assert result.sources == [retrieved_chunk(0.9)]
    assert result.answer.startswith("Revisa que no tenga reporte de robo.\n\nFuentes:\n1. ")
    assert "(repuve-consulta)" in result.answer


def test_incomplete_answer_carries_no_sources(docs_tools: list[BaseTool]) -> None:
    endless = [tool_call_message((DOCS, {"query": "REPUVE"})) for _ in range(MAX_TOOL_ROUNDS + 1)]
    model = FakeToolCallingModel(responses=endless)

    result = build_test_agent(docs_tools, ("nvidia_nim", model)).ask("¿Y el REPUVE?", SESSION)

    assert result.status == "incomplete"
    assert result.answer == INCOMPLETE_ANSWER
    assert result.sources == []


def test_system_prompt_is_sent_first_on_every_llm_call(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[tool_call_message((ESTIMATE, CAMRY)), AIMessage("Listo.")]
    )

    build_test_agent(tools, ("nvidia_nim", model)).ask(QUESTION, SESSION)

    for call in model.calls:
        assert isinstance(call[0], SystemMessage) and call[0].content == SYSTEM_PROMPT
        assert sum(isinstance(message, SystemMessage) for message in call) == 1
    assert [tool.name for tool in model.bound_tools] == [tool.name for tool in tools]


def test_original_ai_messages_are_kept_unchanged(tools: list[BaseTool]) -> None:
    signed = AIMessage(
        content=[{"type": "text", "text": ""}],
        tool_calls=tool_call_message((ESTIMATE, CAMRY)).tool_calls,
        additional_kwargs={"signature": "opaque-thought-signature"},
    )
    model = FakeToolCallingModel(responses=[signed, AIMessage("Listo.")])

    build_test_agent(tools, ("nvidia_nim", model)).ask(QUESTION, SESSION)

    [sent_back] = [message for message in model.calls[1] if isinstance(message, AIMessage)]
    assert sent_back.content == signed.content
    assert sent_back.additional_kwargs == signed.additional_kwargs
    assert sent_back.tool_calls == signed.tool_calls


def test_tool_name_with_spaces_runs_the_tool(tools: list[BaseTool]) -> None:
    request = tool_call_message((f" {ESTIMATE} ", CAMRY))
    model = FakeToolCallingModel(responses=[request, AIMessage("Vale 20,000 USD.")])

    result = build_test_agent(tools, ("gemini", model)).ask(QUESTION, SESSION)

    assert result.status == "answered"
    [tool_message] = tool_messages(model, 1)
    assert json.loads(tool_message.content)["estimated_price"] == 20_000
    assert tool_message.name == f" {ESTIMATE} "  # the provider pairs it with its own call
    assert result.tool_calls[0].name == f" {ESTIMATE} "  # recorded as the LLM sent it


def test_unknown_name_after_removing_spaces_is_still_unknown(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[tool_call_message((" get_weather ", {"city": "CDMX"})), AIMessage("Perdón.")]
    )

    build_test_agent(tools, ("gemini", model)).ask(QUESTION, SESSION)

    [tool_message] = tool_messages(model, 1)
    assert json.loads(tool_message.content)["error_code"] == "unknown_tool"


def test_docs_search_with_spaced_name_is_cited_and_can_answer_no_docs(
    tools: list[BaseTool], docs_tools: list[BaseTool]
) -> None:
    found_model = FakeToolCallingModel(
        responses=[tool_call_message((f" {DOCS}", {"query": "REPUVE"})), AIMessage("Revisa.")]
    )
    empty_model = FakeToolCallingModel(responses=[tool_call_message((f" {DOCS}", {"query": "x"}))])

    found = build_test_agent(docs_tools, ("gemini", found_model)).ask("¿REPUVE?", SESSION)
    empty = build_test_agent(tools, ("gemini", empty_model)).ask("¿Countach?", SESSION)

    assert found.sources == [retrieved_chunk(0.9)]
    assert empty.status == "no_docs"


def test_invalid_call_without_error_text_gets_the_shared_reason(tools: list[BaseTool]) -> None:
    broken = AIMessage(content="", invalid_tool_calls=[invalid_call(None) | {"error": None}])
    model = FakeToolCallingModel(responses=[broken])

    result = build_test_agent(tools, ("gemini", model)).ask(QUESTION, SESSION)

    assert [call.parse_error for call in result.tool_calls] == [UNPARSED_ARGUMENTS_ERROR]
