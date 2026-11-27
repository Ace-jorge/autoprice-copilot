"""Tests for the per-session memory (LangGraph checkpointer) and the per-turn bookkeeping."""

from typing import Any

import pytest
from fakes import (
    FakePriceModel,
    FakeRetriever,
    FakeToolCallingModel,
    assert_memory_well_formed,
    build_test_agent,
    retrieved_chunk,
    tool_call_message,
)
from langchain_core.exceptions import ModelRateLimitError
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from autoprice_copilot.agent.prompts import PROVIDERS_FAILED_ANSWER
from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
from autoprice_copilot.tools.models import ESTIMATE_PRICE_TOOL_NAME as ESTIMATE
from autoprice_copilot.tools.models import SEARCH_DOCS_TOOL_NAME as DOCS
from autoprice_copilot.tools.toolbox import Toolbox

CIVIC: dict[str, Any] = {
    "make": "Honda",
    "model": "Civic",
    "year": 2019,
    "mileage_km": 60_000,
    "transmission": "automatic",
}


@pytest.fixture
def tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    return build_langchain_tools(
        Toolbox(
            price_model=FakePriceModel(),
            listings=sample_listings,
            similar_listings_limit=3,
            similar_listings_year_window=2,
            retriever=FakeRetriever([retrieved_chunk(0.9)]),
            docs_min_score=0.8,
        )
    )


def rate_limit() -> ModelRateLimitError:
    return ModelRateLimitError("429 quota exceeded")


def test_second_turn_sees_first_turn_messages(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[
            tool_call_message((ESTIMATE, CIVIC)),
            AIMessage("Vale 20,000 USD."),
            tool_call_message((ESTIMATE, CIVIC | {"mileage_km": 120_000})),
            AIMessage("Con 120,000 km vale 20,000 USD."),
        ]
    )
    agent = build_test_agent(tools, ("nvidia_nim", model))

    agent.ask("¿Cuánto vale un Honda Civic 2019 automático con 60,000 km?", "chat")
    second = agent.ask("¿Y si tuviera 120,000 km?", "chat")

    third_call = model.calls[2]
    assert [m.content for m in third_call if isinstance(m, HumanMessage)] == [
        "¿Cuánto vale un Honda Civic 2019 automático con 60,000 km?",
        "¿Y si tuviera 120,000 km?",
    ]
    assert [call.arguments["mileage_km"] for call in second.tool_calls] == [120_000]


def test_sessions_do_not_share_history(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Hola, Ana."), AIMessage("Hola.")])
    agent = build_test_agent(tools, ("nvidia_nim", model))

    agent.ask("Soy Ana", "session-a")
    agent.ask("Hola", "session-b")

    assert [m.content for m in model.calls[1] if isinstance(m, HumanMessage)] == ["Hola"]
    assert len(agent.history("session-a")) == 2
    assert agent.history("unknown") == []


def test_system_prompt_is_not_stored_in_memory(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Uno."), AIMessage("Dos.")])
    agent = build_test_agent(tools, ("nvidia_nim", model))

    agent.ask("Primera", "chat")
    agent.ask("Segunda", "chat")

    assert not any(isinstance(m, SystemMessage) for m in agent.history("chat"))
    assert sum(isinstance(m, SystemMessage) for m in model.calls[1]) == 1


def test_sources_are_only_from_the_current_turn(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[
            tool_call_message((DOCS, {"query": "REPUVE"})),
            AIMessage("Revisa el reporte de robo."),
            AIMessage("De nada."),
        ]
    )
    agent = build_test_agent(tools, ("nvidia_nim", model))

    first = agent.ask("¿Qué reviso en el REPUVE?", "chat")
    second = agent.ask("Gracias", "chat")

    assert first.sources and "Fuentes:" in first.answer
    assert second.sources == [] and second.answer == "De nada."
    assert second.tool_calls == []


def test_attempts_accumulate_across_rounds_of_one_turn(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(
        responses=[rate_limit(), tool_call_message((ESTIMATE, CIVIC)), AIMessage("Vale.")]
    )

    result = build_test_agent(tools, ("nvidia_nim", model)).ask("¿Cuánto vale?", "chat")

    assert [(a.outcome, a.error_kind) for a in result.attempts] == [
        ("error", "rate_limit"),
        ("ok", None),
        ("ok", None),
    ]


def test_next_turn_starts_with_no_attempts(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[rate_limit(), AIMessage("Uno."), AIMessage("Dos.")])
    agent = build_test_agent(tools, ("nvidia_nim", model))

    agent.ask("Primera", "chat")
    second = agent.ask("Segunda", "chat")

    assert [a.outcome for a in second.attempts] == ["ok"]


def test_fallback_mid_turn_keeps_previous_tool_messages(tools: list[BaseTool]) -> None:
    request = tool_call_message((ESTIMATE, CIVIC))
    primary = FakeToolCallingModel(responses=[request, *[rate_limit()] * 3])
    fallback = FakeToolCallingModel(responses=[AIMessage("Vale 20,000 USD (respaldo).")])
    agent = build_test_agent(tools, ("nvidia_nim", primary), ("gemini", fallback))

    result = agent.ask("¿Cuánto vale un Civic?", "chat")

    assert result.answer == "Vale 20,000 USD (respaldo)."
    assert result.provider == "gemini"
    [sent_to_fallback] = fallback.calls
    assert any(
        isinstance(m, AIMessage) and m.tool_calls == request.tool_calls for m in sent_to_fallback
    )
    assert any(isinstance(m, ToolMessage) for m in sent_to_fallback)


def test_agent_reports_providers_failed_with_fixed_answer(tools: list[BaseTool]) -> None:
    primary = FakeToolCallingModel(responses=[Exception("[401] Unauthorized")])
    fallback = FakeToolCallingModel(responses=[rate_limit()] * 3)
    agent = build_test_agent(tools, ("nvidia_nim", primary), ("gemini", fallback))

    result = agent.ask("Hola", "chat")

    assert result.status == "providers_failed" and not result.completed
    assert result.answer == PROVIDERS_FAILED_ANSWER
    assert result.provider is None
    assert len(result.attempts) == 4


def test_turn_after_providers_failed_still_works(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[*[rate_limit()] * 3, AIMessage("Ya regresé.")])
    agent = build_test_agent(tools, ("nvidia_nim", model))

    agent.ask("Hola", "chat")
    assert_memory_well_formed(agent.history("chat"))
    result = agent.ask("¿Sigues ahí?", "chat")

    assert result.status == "answered" and result.answer == "Ya regresé."
    assert_memory_well_formed(agent.history("chat"))
