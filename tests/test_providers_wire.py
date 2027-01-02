"""Wire-level tests: agent turns through the real provider SDKs.

They cover one turn of each phase 6 provider, the fallback from Gemini to NVIDIA NIM, and
NVIDIA NIM's own malformed tool calls.

The adapter builds the model with our settings and the real SDK class; only the provider's
API is fake (an HTTP ``MockTransport``, botocore's ``Stubber`` for Bedrock, or a replaced
``requests.Session.send`` for NVIDIA NIM). So these tests check what the SDK really sends
(our three tool schemas, the tool result) and what it really parses (the provider-native
tool call, a 429), with the network blocked. Vertex AI has no test here: see
docs/PROVIDERS.md.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any
from urllib.parse import urlsplit

import httpx
import httpx2
import pytest
import requests
from botocore.stub import Stubber
from fakes import (
    FakePriceModel,
    FakeRetriever,
    FakeToolCallingModel,
    RecordingSleep,
    isolate_provider_sdks,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.load import dumpd
from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool

from autoprice_copilot.agent.copilot import AgentAnswer, CopilotAgent
from autoprice_copilot.agent.resilience import RetryPolicy
from autoprice_copilot.config import Settings
from autoprice_copilot.pricing.base import PriceEstimate, PriceModel
from autoprice_copilot.providers import anthropic, azure_foundry, gemini, openai
from autoprice_copilot.providers.factory import get_chat_model
from autoprice_copilot.schema import CarFeatures, CarListing
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_TOOL_NAME,
    SEARCH_DOCS_TOOL_NAME,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
)
from autoprice_copilot.tools.toolbox import Toolbox

AZURE_ENDPOINT = "https://fake-resource.services.ai.azure.com/openai/v1"
# A real model name on purpose: the SDK and our adapter choose what to send by its prefix.
GPT_6_MODEL_ID = "gpt-6-luna"
OPENAI_RESPONSES_ENDPOINT = "https://api.openai.com/v1/responses"
# Also a real one: with an ID it does not know, ``ChatNVIDIA`` asks the API for its models.
NVIDIA_MODEL_ID = "nvidia/nemotron-3.5-lightning-30b-a3b"
NVIDIA_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
# Built into ``Settings`` inside ``serve()``, after ``isolated_sdks`` has cleared the shell.
CONFIGURED: dict[str, Any] = {
    "openai_api_key": "fake-openai-key",
    "openai_model_id": "gpt-fake",
    "anthropic_api_key": "fake-anthropic-key",
    "anthropic_model_id": "claude-fake",
    "bedrock_model_id": "anthropic.claude-fake-v1:0",
    "aws_region": "us-east-1",
    "azure_foundry_endpoint": AZURE_ENDPOINT,
    "azure_foundry_api_key": "fake-azure-key",
    "azure_foundry_model_id": "fake-deployment",
    "google_api_key": "fake-google-key",
    "gemini_model_id": "gemini-fake",
    "nvidia_api_key": "fake-nvidia-key",
    "nvidia_model_id": NVIDIA_MODEL_ID,
    "fallback_provider": "none",
}
EXPECTED_ENDPOINTS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "azure_foundry": f"{AZURE_ENDPOINT}/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
    "bedrock": "https://bedrock-runtime.us-east-1.amazonaws.com",
}
ALL_TOOLS = {ESTIMATE_PRICE_TOOL_NAME, SEARCH_SIMILAR_LISTINGS_TOOL_NAME, SEARCH_DOCS_TOOL_NAME}
QUESTION = "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
CAMRY = {
    "make": "Toyota",
    "model": "Camry",
    "year": 2018,
    "mileage_km": 80_000,
    "transmission": "automatic",
}
# The accent shows whether the arguments keep their text when they are written as JSON.
CITROEN = {
    "make": "Citroën",
    "model": "C3",
    "year": 2015,
    "mileage_km": 150_000,
    "transmission": "automatic",
}
PRICE_BY_MODEL = {"Camry": 21_500.0, "C3": 13_250.0}
TWO_CARS_QUESTION = f"{QUESTION} ¿Y un Citroën C3 2015 automático con 150,000 km?"
CALL_ID = "call-fake-1"
FINAL_TEXT = "Un Camry 2018 vale unos 20,000 USD (datos de EE. UU. como referencia)."
POLICY = RetryPolicy(max_attempts=3, initial_wait_seconds=2.0, max_wait_seconds=30.0)


# What the fake provider answers, in a provider-neutral form.
@dataclass(frozen=True)
class ToolCallReply:
    name: str
    arguments: dict[str, Any]
    call_id: str = CALL_ID


@dataclass(frozen=True)
class RawToolCallsReply:
    """Tool calls in the Chat Completions format, sent as they are, malformed or not."""

    calls: list[dict[str, Any]]
    text: str | None = None


@dataclass(frozen=True)
class TextReply:
    text: str


@dataclass(frozen=True)
class RateLimitReply:
    pass


Reply = ToolCallReply | RawToolCallsReply | TextReply | RateLimitReply


@dataclass
class FakeProvider:
    """A provider API that answers ``replies`` in order and records every request."""

    replies: list[Reply]
    requests: list[dict[str, Any]] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)

    def next_reply(self) -> Reply:
        assert len(self.requests) <= len(self.replies), "unexpected extra request"
        return self.replies[len(self.requests) - 1]


class OpenAIWire:
    """Chat Completions format: Azure AI Foundry, and OpenAI models other than ``gpt-6*``.

    https://platform.openai.com/docs/api-reference/chat/object
    https://learn.microsoft.com/azure/ai-foundry/openai/latest
    """

    def __init__(self, adapter_module: Any, class_name: str) -> None:
        self.adapter_module = adapter_module
        self.class_name = class_name

    def install(self, monkeypatch: pytest.MonkeyPatch, fake: FakeProvider) -> None:
        def handle(request: httpx.Request) -> httpx.Response:
            fake.urls.append(str(request.url))
            fake.requests.append(json.loads(request.content))
            return self.answer(fake.requests[-1], fake)

        real_class = getattr(self.adapter_module, self.class_name)
        client = httpx.Client(transport=httpx.MockTransport(handle))
        monkeypatch.setattr(
            self.adapter_module, self.class_name, partial(real_class, http_client=client)
        )

    def answer(self, request: dict[str, Any], fake: FakeProvider) -> httpx.Response:
        """The API's answer to ``request``: here, always the next reply."""
        return self.response(fake.next_reply())

    @staticmethod
    def response(reply: Reply) -> httpx.Response:
        if isinstance(reply, RateLimitReply):
            error = {"message": "Rate limit reached", "type": "requests", "code": "rate_limit"}
            return httpx.Response(429, json={"error": error})
        if isinstance(reply, ToolCallReply):
            call = {
                "id": reply.call_id,
                "type": "function",
                "function": {"name": reply.name, "arguments": json.dumps(reply.arguments)},
            }
            message: dict[str, Any] = {"role": "assistant", "content": None, "tool_calls": [call]}
            finish_reason = "tool_calls"
        elif isinstance(reply, RawToolCallsReply):
            message = {"role": "assistant", "content": reply.text, "tool_calls": reply.calls}
            finish_reason = "tool_calls"
        else:
            message, finish_reason = {"role": "assistant", "content": reply.text}, "stop"
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-fake",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-fake",
                "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    @staticmethod
    def tool_names(request: dict[str, Any]) -> set[str]:
        return {tool["function"]["name"] for tool in request["tools"]}

    @staticmethod
    def tool_result(request: dict[str, Any]) -> tuple[str, str]:
        [message] = [m for m in request["messages"] if m["role"] == "tool"]
        return message["tool_call_id"], message["content"]


class OpenAIResponsesWire(OpenAIWire):
    """Responses API format: the SDK uses it for ``gpt-6*`` when the request has tools.

    Like the real API, it rejects ``temperature`` with a 400 while the model reasons, which is
    always except with effort ``none`` (issue #36).
    https://developers.openai.com/api/docs/guides/deployment-checklist
    """

    def answer(self, request: dict[str, Any], fake: FakeProvider) -> httpx.Response:
        effort = request.get("reasoning", {}).get("effort")
        if "temperature" in request and effort != "none":
            message = "Unsupported parameter: 'temperature' is not supported with this model."
            error = {"message": message, "type": "invalid_request_error", "param": "temperature"}
            return httpx.Response(400, json={"error": error})
        return super().answer(request, fake)

    @staticmethod
    def response(reply: Reply) -> httpx.Response:
        assert not isinstance(reply, RateLimitReply), "not used with this wire"
        if isinstance(reply, ToolCallReply):
            item: dict[str, Any] = {
                "type": "function_call",
                "id": "fc_fake",
                "call_id": reply.call_id,
                "name": reply.name,
                "arguments": json.dumps(reply.arguments),
                "status": "completed",
            }
        else:
            item = {
                "type": "message",
                "id": "msg_fake",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": reply.text, "annotations": []}],
            }
        return httpx.Response(
            200,
            json={
                # Unique per response, as in the real API: it becomes the message's ID, and
                # LangGraph replaces a message that repeats one.
                "id": f"resp_{item['id']}",
                "object": "response",
                "created_at": 0,
                "model": GPT_6_MODEL_ID,
                "status": "completed",
                "output": [item],
                "parallel_tool_calls": True,
                "tool_choice": "auto",
                "tools": [],
                "usage": {
                    "input_tokens": 10,
                    "input_tokens_details": {"cached_tokens": 0},
                    "output_tokens": 5,
                    "output_tokens_details": {"reasoning_tokens": 0},
                    "total_tokens": 15,
                },
            },
        )

    @staticmethod
    def tool_names(request: dict[str, Any]) -> set[str]:
        return {tool["name"] for tool in request["tools"]}

    @staticmethod
    def tool_result(request: dict[str, Any]) -> tuple[str, str]:
        [item] = [i for i in request["input"] if i.get("type") == "function_call_output"]
        return item["call_id"], item["output"]


class AnthropicWire:
    """Messages API format. https://docs.anthropic.com/en/api/messages"""

    def install(self, monkeypatch: pytest.MonkeyPatch, fake: FakeProvider) -> None:
        def handle(request: httpx2.Request) -> httpx2.Response:
            fake.urls.append(str(request.url))
            fake.requests.append(json.loads(request.content))
            return self.response(fake.next_reply())

        client = httpx2.Client(transport=httpx2.MockTransport(handle))
        monkeypatch.setattr(
            anthropic, "ChatAnthropic", partial(anthropic.ChatAnthropic, http_client=client)
        )

    @staticmethod
    def response(reply: Reply) -> httpx2.Response:
        if isinstance(reply, RateLimitReply):
            error = {"type": "rate_limit_error", "message": "Rate limit reached"}
            return httpx2.Response(429, json={"type": "error", "error": error})
        if isinstance(reply, ToolCallReply):
            content: list[dict[str, Any]] = [
                {
                    "type": "tool_use",
                    "id": reply.call_id,
                    "name": reply.name,
                    "input": reply.arguments,
                }
            ]
            stop_reason = "tool_use"
        else:
            content, stop_reason = [{"type": "text", "text": reply.text}], "end_turn"
        return httpx2.Response(
            200,
            json={
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": "claude-fake",
                "content": content,
                "stop_reason": stop_reason,
                "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 5},
            },
        )

    @staticmethod
    def tool_names(request: dict[str, Any]) -> set[str]:
        return {tool["name"] for tool in request["tools"]}

    @staticmethod
    def tool_result(request: dict[str, Any]) -> tuple[str, str]:
        blocks = [
            block
            for message in request["messages"]
            if isinstance(message["content"], list)
            for block in message["content"]
            if block.get("type") == "tool_result"
        ]
        [block] = blocks
        content = block["content"]
        text = content if isinstance(content, str) else "".join(c["text"] for c in content)
        return block["tool_use_id"], text


class BedrockWire:
    """Converse API format, served by botocore's ``Stubber`` instead of AWS.

    https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html
    """

    def install_on(self, model: Any, fake: FakeProvider) -> None:
        def record(params: dict[str, Any], **kwargs: Any) -> None:
            fake.urls.append(model.client.meta.endpoint_url)
            fake.requests.append(params)

        # Runs before the Stubber answers, with the parameters the SDK built.
        model.client.meta.events.register("provide-client-params.bedrock-runtime.Converse", record)
        stubber = Stubber(model.client)
        for reply in fake.replies:
            self.queue(stubber, reply)
        stubber.activate()

    @staticmethod
    def queue(stubber: Stubber, reply: Reply) -> None:
        if isinstance(reply, RateLimitReply):
            stubber.add_client_error(
                "converse",
                service_error_code="ThrottlingException",
                service_message="Too many requests",
                http_status_code=429,
            )
            return
        if isinstance(reply, ToolCallReply):
            tool_use = {"toolUseId": reply.call_id, "name": reply.name, "input": reply.arguments}
            content: list[dict[str, Any]] = [{"toolUse": tool_use}]
            stop_reason = "tool_use"
        else:
            content, stop_reason = [{"text": reply.text}], "end_turn"
        stubber.add_response(
            "converse",
            {
                "output": {"message": {"role": "assistant", "content": content}},
                "stopReason": stop_reason,
                "usage": {"inputTokens": 10, "outputTokens": 5, "totalTokens": 15},
                "metrics": {"latencyMs": 1},
            },
        )

    @staticmethod
    def tool_names(request: dict[str, Any]) -> set[str]:
        return {tool["toolSpec"]["name"] for tool in request["toolConfig"]["tools"]}

    @staticmethod
    def tool_result(request: dict[str, Any]) -> tuple[str, str]:
        results = [
            block["toolResult"]
            for message in request["messages"]
            for block in message["content"]
            if "toolResult" in block
        ]
        [result] = results
        [content] = result["content"]
        text = content["text"] if "text" in content else json.dumps(content["json"])
        return result["toolUseId"], text


class NvidiaWire:
    """Chat Completions format, through ``requests``, which is what ``ChatNVIDIA`` uses.

    Like the real API, it validates the calls in the history. It answers 400 only to what the
    API rejected live (issues #38 and #41): a missing field, a null name, null arguments, and
    text that is not a JSON object or has a ``NaN``. Arguments sent as an object are accepted.
    """

    def install(self, monkeypatch: pytest.MonkeyPatch, fake: FakeProvider) -> None:
        def send(
            session: requests.Session, request: requests.PreparedRequest, **kwargs: Any
        ) -> requests.Response:
            fake.urls.append(str(request.url))
            fake.requests.append(json.loads(request.body or b""))
            answer = self.answer(fake.requests[-1], fake)
            response = requests.Response()
            response.status_code = answer.status_code
            response.headers.update(answer.headers)
            response.request = request
            response._content = answer.content
            return response

        monkeypatch.setattr(requests.Session, "send", send)

    @staticmethod
    def answer(request: dict[str, Any], fake: FakeProvider) -> httpx.Response:
        for call in sent_calls(request):
            error = NvidiaWire.rejection(call)
            if error:
                return httpx.Response(400, json={"detail": f"Invalid tool call: {error}"})
        return OpenAIWire.response(fake.next_reply())

    @staticmethod
    def rejection(call: dict[str, Any]) -> str | None:
        """Why the API would reject ``call``, or ``None`` if it accepts it."""

        def refuse_constant(name: str) -> None:
            raise ValueError(f"{name} is not JSON")

        function = call.get("function", {})
        arguments = function.get("arguments")
        if function.get("name") is None or arguments is None:
            return "a field is missing or null"
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments, parse_constant=refuse_constant)
            except ValueError as error:
                return str(error)
        return None if isinstance(arguments, dict) else "the arguments are not an object"


def sent_calls(request: dict[str, Any]) -> list[dict[str, Any]]:
    """Every tool call in the history of a Chat Completions request."""
    return [call for message in request["messages"] for call in message.get("tool_calls", [])]


def assert_calls_and_results_are_paired(request: dict[str, Any]) -> None:
    """Every call has its result right after it, and every result has its call."""
    pending: list[str] = []
    for message in request["messages"]:
        if message["role"] == "tool":
            assert message["tool_call_id"] in pending, "a result without its call"
            pending.remove(message["tool_call_id"])
            continue
        assert pending == [], "calls without their result"
        pending = [call["id"] for call in message.get("tool_calls", [])]
    assert pending == [], "calls without their result"


def nvidia_call(call_id: str = "bad-1", **function: Any) -> dict[str, Any]:
    """A call to ``estimate_price`` as NVIDIA's API sends it; ``function`` replaces its fields."""
    fields = {"name": ESTIMATE_PRICE_TOOL_NAME, **function}
    return {"id": call_id, "type": "function", "function": fields}


def gemini_call(arguments: dict[str, Any]) -> dict[str, Any]:
    """A call to ``estimate_price`` in Gemini's format: no id, and a thought signature."""
    call = {"name": ESTIMATE_PRICE_TOOL_NAME, "args": arguments}
    return {"functionCall": call, "thoughtSignature": "c2lnbmF0dXJl"}


def serve_gemini(monkeypatch: pytest.MonkeyPatch, replies: list[list[dict[str, Any]]]) -> Any:
    """Gemini answering ``replies`` (the parts of each response) and failing after the last.

    The failure is a 400, which the agent does not retry: it goes straight to the fallback.
    https://ai.google.dev/api/generate-content
    """
    pending = iter(replies)

    def handle(request: httpx.Request) -> httpx.Response:
        parts = next(pending, None)
        if parts is None:
            error = {"code": 400, "message": "fake failure", "status": "INVALID_ARGUMENT"}
            return httpx.Response(400, json={"error": error})
        content = {"role": "model", "parts": parts}
        return httpx.Response(
            200, json={"candidates": [{"content": content, "finishReason": "STOP"}]}
        )

    client_args = {"transport": httpx.MockTransport(handle)}
    real_class = gemini.ChatGoogleGenerativeAI
    monkeypatch.setattr(
        gemini, "ChatGoogleGenerativeAI", partial(real_class, client_args=client_args)
    )
    return get_chat_model("gemini", Settings(**CONFIGURED))


def serve_nvidia(monkeypatch: pytest.MonkeyPatch, fake: FakeProvider) -> BaseChatModel:
    NvidiaWire().install(monkeypatch, fake)
    return get_chat_model("nvidia_nim", Settings(**CONFIGURED))


WIRES: dict[str, Any] = {
    "openai": OpenAIWire(openai, "ChatOpenAI"),
    "azure_foundry": OpenAIWire(azure_foundry, "AzureAIOpenAIApiChatModel"),
    "anthropic": AnthropicWire(),
    "bedrock": BedrockWire(),
}
PROVIDERS = list(WIRES)


@pytest.fixture(autouse=True)
def isolated_sdks(monkeypatch: pytest.MonkeyPatch) -> None:
    """No shell variables, no cloud metadata lookups and no network for any test here."""
    isolate_provider_sdks(monkeypatch)


@pytest.fixture
def tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    return build_tools(FakePriceModel(), sample_listings)


@pytest.fixture
def tools_with_a_price_per_car(sample_listings: list[CarListing]) -> list[BaseTool]:
    return build_tools(PricePerCar(), sample_listings)


class PricePerCar:
    """A different price for each car, so a result says which car it belongs to."""

    def estimate(self, features: CarFeatures) -> PriceEstimate:
        price = PRICE_BY_MODEL[features.model]
        return PriceEstimate(
            estimated_price=price,
            min_price=price,
            max_price=price,
            currency="USD",
            model_name="price-per-car",
        )


def build_tools(price_model: PriceModel, sample_listings: list[CarListing]) -> list[BaseTool]:
    return build_langchain_tools(
        Toolbox(
            price_model=price_model,
            listings=sample_listings,
            similar_listings_limit=3,
            similar_listings_year_window=2,
            retriever=FakeRetriever([]),
            docs_min_score=0.8,
        )
    )


def serve(monkeypatch: pytest.MonkeyPatch, provider: str, fake: FakeProvider) -> BaseChatModel:
    """The provider's model, built by its adapter, talking to ``fake`` instead of the API."""
    settings = Settings(**CONFIGURED)
    wire = WIRES[provider]
    if isinstance(wire, BedrockWire):
        model = get_chat_model("bedrock", settings)
        wire.install_on(model, fake)
        return model
    wire.install(monkeypatch, fake)
    return get_chat_model(provider, settings)  # type: ignore[arg-type]


def ask(
    provider: str, model: BaseChatModel, tools: list[BaseTool], sleep: Callable[[float], None]
) -> AgentAnswer:
    agent = CopilotAgent([(provider, model)], tools, POLICY, sleep=sleep)
    return agent.ask(QUESTION, "wire-session")


@pytest.mark.parametrize("provider", PROVIDERS)
def test_agent_turn_with_tool_call_through_real_sdk(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool], provider: str
) -> None:
    fake = FakeProvider([ToolCallReply(ESTIMATE_PRICE_TOOL_NAME, CAMRY), TextReply(FINAL_TEXT)])
    model = serve(monkeypatch, provider, fake)

    answer = ask(provider, model, tools, RecordingSleep())

    assert answer.completed
    assert answer.answer == FINAL_TEXT
    assert answer.provider == provider
    # What the SDK parsed from the provider-native tool call.
    assert [(call.name, call.arguments) for call in answer.tool_calls] == [
        (ESTIMATE_PRICE_TOOL_NAME, CAMRY)
    ]
    # What the SDK sent: our three tools, then the tool result for that same call.
    wire = WIRES[provider]
    assert len(fake.requests) == 2
    assert wire.tool_names(fake.requests[0]) == ALL_TOOLS
    call_id, result = wire.tool_result(fake.requests[1])
    assert call_id == CALL_ID
    assert json.loads(result)["estimated_price"] == 20_000
    # Every request went to the configured endpoint (Azure URL, Bedrock region), nowhere else.
    assert {urlsplit(url).geturl() for url in fake.urls} == {EXPECTED_ENDPOINTS[provider]}


@pytest.mark.parametrize("provider", PROVIDERS)
def test_rate_limit_from_provider_is_retried_by_the_agent(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool], provider: str
) -> None:
    fake = FakeProvider([RateLimitReply(), TextReply(FINAL_TEXT)])
    model = serve(monkeypatch, provider, fake)
    sleep = RecordingSleep()

    answer = ask(provider, model, tools, sleep)

    assert answer.answer == FINAL_TEXT
    assert [(a.provider, a.outcome, a.error_kind) for a in answer.attempts] == [
        (provider, "error", "rate_limit"),
        (provider, "ok", None),
    ]
    assert sleep.waits == [2.0]
    # One request per attempt: the SDK itself did not retry.
    assert len(fake.requests) == 2


@pytest.mark.parametrize(
    ("effort_setting", "expected"),
    [
        pytest.param(
            {"openai_reasoning_effort": "none"},
            {"temperature": 0.0, "reasoning": {"effort": "none"}},
            id="none-sends-temperature",
        ),
        pytest.param(
            {"openai_reasoning_effort": "low"},
            {"reasoning": {"effort": "low"}},
            id="low-omits-temperature",
        ),
        pytest.param({}, {}, id="unset-omits-both"),
    ],
)
def test_gpt_6_turn_sends_temperature_only_when_the_model_does_not_reason(
    monkeypatch: pytest.MonkeyPatch,
    tools: list[BaseTool],
    effort_setting: dict[str, str],
    expected: dict[str, Any],
) -> None:
    """Regression test for issue #36: ``gpt-6-luna`` answered every request with a 400."""
    fake = FakeProvider([ToolCallReply(ESTIMATE_PRICE_TOOL_NAME, CAMRY), TextReply(FINAL_TEXT)])
    wire = OpenAIResponsesWire(openai, "ChatOpenAI")
    wire.install(monkeypatch, fake)
    settings = Settings(**{**CONFIGURED, "openai_model_id": GPT_6_MODEL_ID, **effort_setting})

    answer = ask("openai", get_chat_model("openai", settings), tools, RecordingSleep())

    assert answer.completed, [attempt.error_message for attempt in answer.attempts]
    assert answer.answer == FINAL_TEXT
    # Both requests of the turn: the question, and the follow-up with the tool result.
    assert fake.urls == [OPENAI_RESPONSES_ENDPOINT] * 2
    for request in fake.requests:
        sent = {key: request[key] for key in ("temperature", "reasoning") if key in request}
        assert sent == expected
        assert wire.tool_names(request) == ALL_TOOLS
    call_id, result = wire.tool_result(fake.requests[1])
    assert call_id == CALL_ID
    assert json.loads(result)["estimated_price"] == 20_000


def test_other_openai_models_keep_temperature_and_get_no_effort_by_default(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    fake = FakeProvider([TextReply(FINAL_TEXT)])
    model = serve(monkeypatch, "openai", fake)

    answer = ask("openai", model, tools, RecordingSleep())

    assert answer.completed
    assert fake.urls == [EXPECTED_ENDPOINTS["openai"]]
    [request] = fake.requests
    assert request["temperature"] == 0.0
    assert "reasoning_effort" not in request
    assert "reasoning" not in request


@pytest.mark.parametrize(
    ("gemini_replies", "questions", "cars"),
    [
        pytest.param([[gemini_call(CAMRY)]], [QUESTION], [CAMRY], id="one-tool"),
        # In the opposite order to the question: the case that swapped the prices live.
        pytest.param(
            [[gemini_call(CITROEN), gemini_call(CAMRY)]],
            [TWO_CARS_QUESTION],
            [CITROEN, CAMRY],
            id="parallel-tools",
        ),
        pytest.param(
            [[gemini_call(CITROEN), gemini_call(CAMRY)], [{"text": FINAL_TEXT}]],
            [TWO_CARS_QUESTION, "¿Cuál es más caro?"],
            [CITROEN, CAMRY],
            id="later-turn",
        ),
    ],
)
def test_nvidia_fallback_gets_every_tool_call_made_by_gemini(
    monkeypatch: pytest.MonkeyPatch,
    tools_with_a_price_per_car: list[BaseTool],
    gemini_replies: list[list[dict[str, Any]]],
    questions: list[str],
    cars: list[dict[str, Any]],
) -> None:
    """Regression test for issue #38: NVIDIA got the tool results without their calls."""
    fake = FakeProvider([TextReply(FINAL_TEXT)])
    agent = CopilotAgent(
        [
            ("gemini", serve_gemini(monkeypatch, gemini_replies)),
            ("nvidia_nim", serve_nvidia(monkeypatch, fake)),
        ],
        tools_with_a_price_per_car,
        POLICY,
        sleep=RecordingSleep(),
    )

    answers = [agent.ask(question, "wire-session") for question in questions]

    assert answers[-1].provider == "nvidia_nim"
    assert answers[-1].answer == FINAL_TEXT
    assert fake.urls == [NVIDIA_ENDPOINT]
    [request] = fake.requests
    assert OpenAIWire.tool_names(request) == ALL_TOOLS
    # Every call Gemini made, with the same id, name and arguments.
    history = agent.history("wire-session")
    made = [call for m in history if isinstance(m, AIMessage) for call in m.tool_calls]
    assert [call["args"] for call in made] == cars
    assert [
        (
            call["id"],
            call["type"],
            call["function"]["name"],
            json.loads(call["function"]["arguments"]),
        )
        for call in sent_calls(request)
    ] == [(call["id"], "function", call["name"], call["args"]) for call in made]
    assert not any("function_call" in message for message in request["messages"])
    # Every result comes after its own call: the one for the car with that price.
    car_by_call_id: dict[str, dict[str, Any]] = {}
    priced = []
    for message in request["messages"]:
        for call in message.get("tool_calls", []):
            car_by_call_id[call["id"]] = json.loads(call["function"]["arguments"])
        if message["role"] == "tool":
            car = car_by_call_id[message["tool_call_id"]]
            price = json.loads(message["content"])["estimated_price"]
            assert price == PRICE_BY_MODEL[car["model"]]
            priced.append(car)
    assert priced == cars


def test_nvidia_fallback_gets_invalid_tool_calls_in_a_form_the_api_accepts(
    monkeypatch: pytest.MonkeyPatch, tools_with_a_price_per_car: list[BaseTool]
) -> None:
    valid = {"id": "valid-1", "name": ESTIMATE_PRICE_TOOL_NAME, "args": CITROEN}
    cut = {"id": "cut-1", "name": ESTIMATE_PRICE_TOOL_NAME, "args": '{"make": ', "error": None}
    nameless = {"id": "nameless-1", "name": None, "args": None, "error": None}
    request_from_primary = AIMessage("", tool_calls=[valid], invalid_tool_calls=[cut, nameless])
    primary = FakeToolCallingModel(responses=[request_from_primary, ValueError("fake failure")])
    fake = FakeProvider([TextReply(FINAL_TEXT)])
    agent = CopilotAgent(
        [("primary", primary), ("nvidia_nim", serve_nvidia(monkeypatch, fake))],
        tools_with_a_price_per_car,
        POLICY,
        sleep=RecordingSleep(),
    )

    answer = agent.ask(QUESTION, "wire-session")

    assert answer.completed, [attempt.error_message for attempt in answer.attempts]
    [request] = fake.requests
    assert [
        (call["id"], call["function"]["name"], call["function"]["arguments"])
        for call in sent_calls(request)
    ] == [
        ("valid-1", ESTIMATE_PRICE_TOOL_NAME, json.dumps(CITROEN, ensure_ascii=False)),
        ("cut-1", ESTIMATE_PRICE_TOOL_NAME, "{}"),
        ("nameless-1", "", "{}"),
    ]
    results = [m["tool_call_id"] for m in request["messages"] if m["role"] == "tool"]
    assert results == ["valid-1", "cut-1", "nameless-1"]


def test_nvidia_gets_its_own_tool_call_back_unchanged(
    monkeypatch: pytest.MonkeyPatch, tools_with_a_price_per_car: list[BaseTool]
) -> None:
    fake = FakeProvider([ToolCallReply(ESTIMATE_PRICE_TOOL_NAME, CITROEN), TextReply(FINAL_TEXT)])
    model = serve_nvidia(monkeypatch, fake)

    answer = ask("nvidia_nim", model, tools_with_a_price_per_car, RecordingSleep())

    assert answer.answer == FINAL_TEXT
    assert len(fake.requests) == 2
    [message] = [m for m in fake.requests[1]["messages"] if m["role"] == "assistant"]
    # The fake API escapes the accent and the adapter's conversion does not, so this is the
    # original text: NVIDIA's own message was not converted.
    arguments = json.dumps(CITROEN)
    assert "\\u00eb" in arguments
    function = {"name": ESTIMATE_PRICE_TOOL_NAME, "arguments": arguments}
    assert message == {
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": CALL_ID, "type": "function", "function": function}],
    }


@pytest.mark.parametrize(
    ("calls", "sent", "unparsed"),
    [
        pytest.param(
            [nvidia_call(arguments='{"make": ')],
            [("bad-1", ESTIMATE_PRICE_TOOL_NAME, {})],
            ['{"make": '],
            id="cut",
        ),
        pytest.param(
            [nvidia_call(arguments="")],
            [("bad-1", ESTIMATE_PRICE_TOOL_NAME, {})],
            [""],
            id="empty",
        ),
        # LangChain reads the next four as valid calls.
        pytest.param(
            [nvidia_call(arguments="[]")],
            [("bad-1", ESTIMATE_PRICE_TOOL_NAME, {})],
            [],
            id="list",
        ),
        pytest.param(
            [nvidia_call(arguments="null")],
            [("bad-1", ESTIMATE_PRICE_TOOL_NAME, {})],
            [],
            id="null-as-text",
        ),
        pytest.param(
            [nvidia_call(arguments=json.dumps({**CITROEN, "mileage_km": float("nan")}))],
            [("bad-1", ESTIMATE_PRICE_TOOL_NAME, {})],
            [],
            id="nan",
        ),
        pytest.param(
            [nvidia_call(name=None, arguments=json.dumps(CITROEN))],
            [("bad-1", "", CITROEN)],
            [],
            id="null-name",
        ),
        # The valid call goes first, like its result.
        pytest.param(
            [
                nvidia_call(arguments='{"make": '),
                nvidia_call("good-1", arguments=json.dumps(CITROEN)),
            ],
            [
                ("good-1", ESTIMATE_PRICE_TOOL_NAME, CITROEN),
                ("bad-1", ESTIMATE_PRICE_TOOL_NAME, {}),
            ],
            ['{"make": '],
            id="cut-next-to-a-valid-one",
        ),
    ],
)
def test_nvidia_can_retry_after_its_own_malformed_tool_call(
    monkeypatch: pytest.MonkeyPatch,
    tools_with_a_price_per_car: list[BaseTool],
    calls: list[dict[str, Any]],
    sent: list[tuple[str, str, dict[str, Any]]],
    unparsed: list[str],
) -> None:
    """Regression test for issue #41: the API rejected the history in every later request."""
    retry = ToolCallReply(ESTIMATE_PRICE_TOOL_NAME, CITROEN)
    fake = FakeProvider(
        [RawToolCallsReply(calls), retry, TextReply(FINAL_TEXT), TextReply(FINAL_TEXT)]
    )
    agent = CopilotAgent(
        [("nvidia_nim", serve_nvidia(monkeypatch, fake))],
        tools_with_a_price_per_car,
        POLICY,
        sleep=RecordingSleep(),
    )

    answers = [agent.ask(question, "wire-session") for question in (QUESTION, "¿Es caro?")]

    errors = [attempt.error_message for answer in answers for attempt in answer.attempts]
    assert [answer.status for answer in answers] == ["answered", "answered"], errors
    assert len(fake.requests) == 4
    for request in fake.requests:
        assert_calls_and_results_are_paired(request)
    first_retry, *_, last = fake.requests[1:]
    assert [
        (call["id"], call["function"]["name"], json.loads(call["function"]["arguments"]))
        for call in sent_calls(first_retry)
    ] == sent
    # The correct call of the retry goes back with its exact text, in the later turn too.
    assert sent_calls(last)[-1] == nvidia_call(CALL_ID, arguments=json.dumps(CITROEN))
    # The memory and the record of the turn keep what the model really sent.
    [stored, *_] = [m for m in agent.history("wire-session") if isinstance(m, AIMessage)]
    assert stored.additional_kwargs["tool_calls"] == calls
    raw_arguments = [call.raw_arguments for call in answers[0].tool_calls]
    assert [raw for raw in raw_arguments if raw is not None] == unparsed


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(nvidia_call(arguments=None), id="null-arguments"),
        pytest.param(nvidia_call(), id="no-arguments"),
        pytest.param({"id": "bad-1", "type": "function"}, id="no-function"),
        # The API accepts this one: the harm is the call without its result. Live, the model
        # gave that call the next result, which was the price of another car.
        pytest.param(nvidia_call(arguments=CITROEN), id="object-arguments"),
    ],
)
def test_nvidia_does_not_get_back_its_own_call_that_nobody_could_read(
    monkeypatch: pytest.MonkeyPatch,
    tools_with_a_price_per_car: list[BaseTool],
    call: dict[str, Any],
) -> None:
    """Issue #41: with text in the same response, the message stays in the session."""
    fake = FakeProvider([RawToolCallsReply([call], "Voy a calcularlo."), TextReply(FINAL_TEXT)])
    agent = CopilotAgent(
        [("nvidia_nim", serve_nvidia(monkeypatch, fake))],
        tools_with_a_price_per_car,
        POLICY,
        sleep=RecordingSleep(),
    )
    agent.ask(QUESTION, "wire-session")

    answer = agent.ask("¿Es caro?", "wire-session")

    assert answer.status == "answered", [attempt.error_message for attempt in answer.attempts]
    assert_calls_and_results_are_paired(fake.requests[1])
    [message] = [m for m in fake.requests[1]["messages"] if m["role"] == "assistant"]
    assert message == {"role": "assistant", "content": "Voy a calcularlo."}


def test_nvidia_fallback_does_not_change_the_messages_in_memory(
    monkeypatch: pytest.MonkeyPatch, tools_with_a_price_per_car: list[BaseTool]
) -> None:
    """Gemini needs its own fields (the thought signatures) when it answers again."""
    fake = FakeProvider([TextReply(FINAL_TEXT)])
    replies = [[gemini_call(CITROEN), gemini_call(CAMRY)], [{"text": FINAL_TEXT}]]
    agent = CopilotAgent(
        [
            ("gemini", serve_gemini(monkeypatch, replies)),
            ("nvidia_nim", serve_nvidia(monkeypatch, fake)),
        ],
        tools_with_a_price_per_car,
        POLICY,
        sleep=RecordingSleep(),
    )
    assert agent.ask(TWO_CARS_QUESTION, "wire-session").provider == "gemini"
    # Serialized, because comparing the objects with themselves would always pass.
    before = json.dumps([dumpd(message) for message in agent.history("wire-session")])
    assert '"function_call"' in before
    assert "c2lnbmF0dXJl" in before

    assert agent.ask("¿Cuál es más caro?", "wire-session").provider == "nvidia_nim"

    after = [dumpd(message) for message in agent.history("wire-session")]
    assert json.dumps(after[: len(json.loads(before))]) == before
