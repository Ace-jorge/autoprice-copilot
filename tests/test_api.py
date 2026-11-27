"""Tests for the FastAPI app, with a real ``CopilotAgent`` over fake chat models."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fakes import (
    FakePriceModel,
    FakeRetriever,
    FakeToolCallingModel,
    build_test_agent,
    retrieved_chunk,
    tool_call_message,
)
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool

from autoprice_copilot.agent.copilot import CopilotAgent
from autoprice_copilot.agent.prompts import NO_DOCS_ANSWER, PROVIDERS_FAILED_ANSWER
from autoprice_copilot.api.app import MAX_QUESTION_CHARS, create_app
from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
from autoprice_copilot.tools.models import ESTIMATE_PRICE_TOOL_NAME as ESTIMATE
from autoprice_copilot.tools.models import SEARCH_DOCS_TOOL_NAME as DOCS
from autoprice_copilot.tools.toolbox import Toolbox

QUESTION = "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?"
CAMRY: dict[str, Any] = {
    "make": "Toyota",
    "model": "Camry",
    "year": 2018,
    "mileage_km": 80_000,
    "transmission": "automatic",
}
DOC_TEXT = "Que el auto no tenga reporte de robo."


def make_tools(listings: list[CarListing], chunks: list[Any]) -> list[BaseTool]:
    return build_langchain_tools(
        Toolbox(
            price_model=FakePriceModel(),
            listings=listings,
            similar_listings_limit=3,
            similar_listings_year_window=2,
            retriever=FakeRetriever(chunks),
            docs_min_score=0.8,
        )
    )


@pytest.fixture
def tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    """The retriever finds one fragment above the threshold."""
    return make_tools(sample_listings, [retrieved_chunk(0.9, text=DOC_TEXT)])


@pytest.fixture
def no_docs_tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    """The retriever finds nothing above the threshold."""
    return make_tools(sample_listings, [])


ClientFor = Callable[..., TestClient]


@pytest.fixture
def client_for() -> Iterator[ClientFor]:
    """``client_for(agent)``: a started ``TestClient`` (lifespan run) over that agent."""
    clients: list[TestClient] = []

    def start(agent: CopilotAgent, **options: Any) -> TestClient:
        client = TestClient(create_app(lambda: agent), **options)
        clients.append(client.__enter__())
        return client

    yield start
    for client in clients:
        client.__exit__(None, None, None)


def docs_model(*answers: str) -> FakeToolCallingModel:
    """Searches the documents, then answers; once per answer given."""
    responses: list[Any] = []
    for answer in answers:
        responses += [tool_call_message((DOCS, {"query": "REPUVE"})), AIMessage(answer)]
    return FakeToolCallingModel(responses=responses)


def test_chat_returns_answer_sources_and_a_new_session_id(
    tools: list[BaseTool], client_for: ClientFor
) -> None:
    client = client_for(build_test_agent(tools, ("gemini", docs_model("Revisa el REPUVE."))))

    response = client.post("/chat", json={"question": QUESTION})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"].startswith("Revisa el REPUVE.")
    assert "Consulta en el REPUVE" in body["answer"]  # sources appended by code
    assert body["status"] == "answered" and body["completed"] is True
    assert body["provider"] == "gemini"
    [source] = body["sources"]
    assert source["document_id"] == "repuve-consulta" and source["text"] == DOC_TEXT
    assert body["tool_calls"] == [{"name": DOCS, "arguments": {"query": "REPUVE"}}]
    assert len(body["session_id"]) == 32


def test_chat_with_the_same_session_id_continues_the_conversation(
    tools: list[BaseTool], client_for: ClientFor
) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Hola."), AIMessage("Sigo aquí.")])
    client = client_for(build_test_agent(tools, ("gemini", model)))

    first = client.post("/chat", json={"question": "Hola"}).json()
    second = client.post(
        "/chat", json={"question": "¿Sigues ahí?", "session_id": first["session_id"]}
    ).json()

    assert second["session_id"] == first["session_id"]
    assert second["answer"] == "Sigo aquí."
    humans = [m.text for m in model.calls[1] if isinstance(m, HumanMessage)]
    assert humans == ["Hola", "¿Sigues ahí?"]


def test_chat_with_a_new_session_id_does_not_see_other_sessions(
    tools: list[BaseTool], client_for: ClientFor
) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Hola."), AIMessage("Hola de nuevo.")])
    client = client_for(build_test_agent(tools, ("gemini", model)))

    client.post("/chat", json={"question": "Hola", "session_id": "chat-a"})
    client.post("/chat", json={"question": "Otra vez", "session_id": "chat-b"})

    humans = [m.text for m in model.calls[1] if isinstance(m, HumanMessage)]
    assert humans == ["Otra vez"]


@pytest.mark.parametrize("question", ["", "   ", "a" * (MAX_QUESTION_CHARS + 1)])
def test_chat_rejects_blank_or_too_long_questions(
    tools: list[BaseTool], client_for: ClientFor, question: str
) -> None:
    model = FakeToolCallingModel(responses=[])
    client = client_for(build_test_agent(tools, ("gemini", model)))

    response = client.post("/chat", json={"question": question})

    assert response.status_code == 422
    assert model.calls == []


@pytest.mark.parametrize("session_id", ["two words", "x" * 65, "../x", ""])
def test_chat_rejects_malformed_session_ids(
    tools: list[BaseTool], client_for: ClientFor, session_id: str
) -> None:
    model = FakeToolCallingModel(responses=[])
    client = client_for(build_test_agent(tools, ("gemini", model)))

    response = client.post("/chat", json={"question": "Hola", "session_id": session_id})

    assert response.status_code == 422
    assert model.calls == []


def test_chat_rejects_unknown_fields(tools: list[BaseTool], client_for: ClientFor) -> None:
    """A typo like ``sesion_id`` must not silently start a new conversation."""
    model = FakeToolCallingModel(responses=[])
    client = client_for(build_test_agent(tools, ("gemini", model)))

    response = client.post("/chat", json={"question": "Hola", "sesion_id": "chat-1"})

    assert response.status_code == 422
    assert model.calls == []


def test_chat_accepts_the_longest_allowed_question_and_session_id(
    tools: list[BaseTool], client_for: ClientFor
) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Listo.")])
    client = client_for(build_test_agent(tools, ("gemini", model)))

    response = client.post(
        "/chat", json={"question": "a" * MAX_QUESTION_CHARS, "session_id": "A_b-9" * 12 + "abcd"}
    )

    assert response.status_code == 200


def test_chat_reports_failed_providers_as_an_incomplete_answer(
    tools: list[BaseTool], client_for: ClientFor
) -> None:
    model = FakeToolCallingModel(responses=[TypeError("secret internal detail")])
    client = client_for(build_test_agent(tools, ("gemini", model)))

    response = client.post("/chat", json={"question": QUESTION})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "providers_failed" and body["completed"] is False
    assert body["answer"] == PROVIDERS_FAILED_ANSWER
    assert body["provider"] is None and body["sources"] == []


def test_chat_response_hides_provider_errors_and_raw_tool_outputs(
    tools: list[BaseTool], client_for: ClientFor
) -> None:
    model = FakeToolCallingModel(
        responses=[
            TypeError("secret internal detail"),
            tool_call_message((ESTIMATE, CAMRY)),
            AIMessage("Vale unos 20,000 USD."),
        ]
    )
    agent = build_test_agent(tools, ("gemini", model), ("nvidia_nim", model))
    client = client_for(agent)

    response = client.post("/chat", json={"question": "¿Cuánto vale mi Camry?"})

    assert response.json()["status"] == "answered"
    assert "secret internal detail" not in response.text
    assert "fake-price-model" not in response.text  # only in the tool's raw output
    assert "attempts" not in response.json()


def test_invalid_tool_call_the_agent_recovered_from_is_listed_without_arguments(
    tools: list[BaseTool], client_for: ClientFor
) -> None:
    broken = AIMessage(
        content="",
        invalid_tool_calls=[
            {
                "type": "invalid_tool_call",
                "name": None,
                "args": '{"make": "Toyota", "year": 20',
                "id": "bad-1",
                "error": "Malformed JSON",
            }
        ],
    )
    model = FakeToolCallingModel(
        responses=[broken, tool_call_message((ESTIMATE, CAMRY)), AIMessage("Vale 20,000 USD.")]
    )
    client = client_for(build_test_agent(tools, ("gemini", model)))

    response = client.post("/chat", json={"question": "¿Cuánto vale mi Camry?"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["tool_calls"] == [
        {"name": None, "arguments": None},
        {"name": ESTIMATE, "arguments": CAMRY},
    ]
    assert "Malformed JSON" not in response.text


def test_no_docs_turn_answers_i_do_not_know_without_sources(
    no_docs_tools: list[BaseTool], client_for: ClientFor
) -> None:
    model = FakeToolCallingModel(responses=[tool_call_message((DOCS, {"query": "Countach"}))])
    client = client_for(build_test_agent(no_docs_tools, ("gemini", model)))

    response = client.post("/chat", json={"question": "¿Cuántos caballos tiene un Countach?"})

    body = response.json()
    assert body["status"] == "no_docs" and body["completed"] is True
    assert body["answer"] == NO_DOCS_ANSWER
    assert body["sources"] == []


def test_unexpected_error_is_a_500_without_details(
    tools: list[BaseTool], client_for: ClientFor, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = build_test_agent(tools, ("gemini", FakeToolCallingModel(responses=[])))

    def broken_ask(question: str, session_id: str) -> None:
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(agent, "ask", broken_ask)
    client = client_for(agent, raise_server_exceptions=False)

    response = client.post("/chat", json={"question": QUESTION})

    assert response.status_code == 500
    assert "secret internal detail" not in response.text
    assert "Traceback" not in response.text


def test_agent_is_built_once_at_startup(tools: list[BaseTool]) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Uno."), AIMessage("Dos.")])
    built: list[CopilotAgent] = []

    def factory() -> CopilotAgent:
        built.append(build_test_agent(tools, ("gemini", model)))
        return built[-1]

    with TestClient(create_app(factory)) as client:
        assert len(built) == 1
        client.post("/chat", json={"question": "Hola"})
        client.post("/chat", json={"question": "Hola"})

    assert len(built) == 1


def test_startup_error_stops_the_app() -> None:
    def factory() -> CopilotAgent:
        raise RuntimeError("There is no document index. Run scripts/build_index.py.")

    with (
        pytest.raises(RuntimeError, match="scripts/build_index.py"),
        TestClient(create_app(factory)),
    ):
        pass


def test_health_lists_the_providers_without_calling_the_llm(
    tools: list[BaseTool], client_for: ClientFor
) -> None:
    model = FakeToolCallingModel(responses=[])
    client = client_for(build_test_agent(tools, ("gemini", model), ("nvidia_nim", model)))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "providers": ["gemini", "nvidia_nim"]}
    assert model.calls == []


def test_openapi_documents_the_chat_endpoint(tools: list[BaseTool], client_for: ClientFor) -> None:
    client = client_for(build_test_agent(tools, ("gemini", FakeToolCallingModel(responses=[]))))

    schema = client.get("/openapi.json").json()

    chat = schema["paths"]["/chat"]["post"]
    assert chat["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/ChatRequest"
    )
    assert {"ChatRequest", "ChatResponse", "ToolCallSummary"} <= set(
        schema["components"]["schemas"]
    )
