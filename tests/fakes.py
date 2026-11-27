"""Test doubles that replace the ports: chat model, price models, embedder and retrievers.

Imported as ``from fakes import ...``: ``pythonpath = ["tests"]`` in ``pyproject.toml``
makes this work with ``--import-mode=importlib``.
"""

import hashlib
import itertools
import math
import re
import socket
from collections import Counter
from collections.abc import Sequence
from typing import Any

import numpy as np
import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import BaseTool
from pydantic import Field

from autoprice_copilot.agent.copilot import CopilotAgent
from autoprice_copilot.agent.resilience import RetryPolicy
from autoprice_copilot.pricing.base import PriceEstimate
from autoprice_copilot.rag.base import RetrievedChunk, RetrieverNotAvailableError
from autoprice_copilot.schema import CarFeatures, Currency


class FakeToolCallingModel(BaseChatModel):
    """Answers with ``responses`` in order and records every list of messages it got.

    A response that is an exception is raised instead, like a failing provider.
    """

    responses: list[Any]
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[Any] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-tool-calling"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "FakeToolCallingModel":
        self.bound_tools = list(tools)
        return self

    def _generate(
        self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any
    ) -> ChatResult:
        self.calls.append(list(messages))
        if len(self.calls) > len(self.responses):
            raise AssertionError(f"Unexpected call #{len(self.calls)} to the fake model")
        response = self.responses[len(self.calls) - 1]
        if isinstance(response, BaseException):
            raise response
        return ChatResult(generations=[ChatGeneration(message=response)])


def tool_call_message(*calls: tuple[str, dict[str, Any]]) -> AIMessage:
    """An ``AIMessage`` that asks for the given ``(name, arguments)`` tool calls.

    Call ids are unique across messages, as real providers make them: the agent's memory
    pairs every call with its ``ToolMessage`` by id.
    """
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": arguments, "id": f"call-{next(_CALL_IDS)}", "type": "tool_call"}
            for name, arguments in calls
        ],
    )


_CALL_IDS = itertools.count()


class RecordingSleep:
    """Stands in for ``time.sleep``: records the seconds instead of waiting."""

    def __init__(self) -> None:
        self.waits: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


class FakePriceModel:
    """Returns a fixed estimate in ``currency`` and records the features it received."""

    def __init__(self, currency: Currency = "USD") -> None:
        self.currency = currency
        self.received: list[CarFeatures] = []

    def estimate(self, features: CarFeatures) -> PriceEstimate:
        self.received.append(features)
        return PriceEstimate(
            estimated_price=20_000.0,
            min_price=17_000.0,
            max_price=23_000.0,
            currency=self.currency,
            model_name="fake-price-model",
        )


class FailingPriceModel:
    """Raises ``error`` from ``estimate``, like an unavailable price model."""

    def __init__(self, error: Exception) -> None:
        self.error = error

    def estimate(self, features: CarFeatures) -> PriceEstimate:
        raise self.error


# Every variable Settings reads. Tests clear them so a developer's shell (for example,
# PRICE_MODEL=radar exported) cannot change their result.
SETTINGS_ENV_VARS = (
    "PRICE_MODEL",
    "LISTINGS_DIR",
    "PRICE_MODEL_PATH",
    "DEFAULT_PROVIDER",
    "NVIDIA_API_KEY",
    "NVIDIA_MODEL_ID",
    "NVIDIA_BASE_URL",
    "GOOGLE_API_KEY",
    "GEMINI_MODEL_ID",
    "LLM_TEMPERATURE",
    "NVIDIA_ENABLE_THINKING",
    "FALLBACK_PROVIDER",
    "LLM_MAX_ATTEMPTS",
    "LLM_RETRY_INITIAL_SECONDS",
    "LLM_RETRY_MAX_SECONDS",
    "LLM_TIMEOUT_SECONDS",
    "SIMILAR_LISTINGS_LIMIT",
    "SIMILAR_LISTINGS_YEAR_WINDOW",
    "DOCS_DIR",
    "CHROMA_DIR",
    "EMBEDDING_MODEL_ID",
    "EMBEDDING_MODEL_REVISION",
    "EMBEDDING_QUERY_PREFIX",
    "EMBEDDING_DOCUMENT_PREFIX",
    "RAG_TOP_K",
    "RAG_MIN_SCORE",
    "RAG_CHUNK_MAX_CHARS",
    "OPENAI_API_KEY",
    "OPENAI_MODEL_ID",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_MODEL_ID",
    "BEDROCK_MODEL_ID",
    "AWS_REGION",
    "VERTEX_MODEL_ID",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_LOCATION",
    "AZURE_FOUNDRY_ENDPOINT",
    "AZURE_FOUNDRY_API_KEY",
    "AZURE_FOUNDRY_MODEL_ID",
)

# Variables the provider SDKs read on their own, beyond Settings. Tests that build a real
# SDK class clear them, so the shell can never change a result or reach a real account.
SDK_ENV_VARS = (
    "OPENAI_BASE_URL",
    "OPENAI_ORG_ID",
    "OPENAI_PROJECT_ID",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_AUTH_TOKEN",
    "AWS_PROFILE",
    "AWS_DEFAULT_REGION",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AWS_BEARER_TOKEN_BEDROCK",
    "AWS_CONFIG_FILE",
    "AWS_SHARED_CREDENTIALS_FILE",
    "GOOGLE_GENAI_USE_VERTEXAI",
    "GEMINI_API_KEY",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "AZURE_AI_PROJECT_ENDPOINT",
    "AZURE_AI_OPENAI_ENDPOINT",
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_VERSION",
    "AZURE_OPENAI_DEPLOYMENT_NAME",
)


MISSING_FILE = "this-file-does-not-exist.ini"


class NetworkBlockedError(AssertionError):
    """A test tried to open a network connection or resolve a host name."""


def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every connection and DNS lookup fail, to prove a test never leaves the machine.

    The provider SDKs can look for credentials on the network when they find none locally
    (the EC2 and GCE metadata services), so tests that build them use this as a guard.
    """

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise NetworkBlockedError(f"network access attempted: {args!r}")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def isolate_provider_sdks(monkeypatch: pytest.MonkeyPatch, *, aws_credentials: bool = True) -> None:
    """Clear the settings and SDK variables, turn off cloud metadata lookups, block the network.

    With ``aws_credentials``, boto3 gets dummy static keys, so it never walks the rest of its
    credential chain. Google's ADC skips the GCE metadata server with ``NO_GCE_CHECK``.
    """
    for name in (*SETTINGS_ENV_VARS, *SDK_ENV_VARS):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    # The developer's own ~/.aws profiles must not be read either.
    monkeypatch.setenv("AWS_CONFIG_FILE", MISSING_FILE)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", MISSING_FILE)
    monkeypatch.setenv("NO_GCE_CHECK", "True")
    if aws_credentials:
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fake-access-key-id")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fake-secret-access-key")
    block_network(monkeypatch)


FAKE_EMBEDDING_DIMENSIONS = 64
_WORD = re.compile(r"\w+")


class FakeEmbedder:
    """Deterministic bag-of-words vectors: texts that share words end up close.

    Good enough to test search order without downloading a model. Records every text.
    """

    def __init__(self) -> None:
        self.documents: list[str] = []
        self.queries: list[str] = []

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.documents.extend(texts)
        return [_bag_of_words(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return _bag_of_words(text)


class FailingEmbedder:
    """Fails like a model that cannot be loaded or run."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        raise RuntimeError("embedding model failed")

    def embed_query(self, text: str) -> list[float]:
        raise RuntimeError("embedding model failed")


class FakeSentenceTransformer:
    """Stands in for ``sentence_transformers.SentenceTransformer``: bag-of-words, no download."""

    def __init__(self, model_name_or_path: str, **kwargs: Any) -> None:
        self.model_name_or_path = model_name_or_path

    def encode(self, texts: list[str], **kwargs: Any) -> np.ndarray:
        return np.array([_bag_of_words(text) for text in texts], dtype=np.float32)


def _bag_of_words(text: str) -> list[float]:
    vector = [0.0] * FAKE_EMBEDDING_DIMENSIONS
    for word in _WORD.findall(text.lower()):
        bucket = int(hashlib.sha256(word.encode()).hexdigest(), 16) % FAKE_EMBEDDING_DIMENSIONS
        vector[bucket] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def retrieved_chunk(
    score: float, document_id: str = "repuve-consulta", **fields: Any
) -> RetrievedChunk:
    """A ``RetrievedChunk`` with sensible defaults; override any field by name."""
    values: dict[str, Any] = {
        "document_id": document_id,
        "title": "Consulta en el REPUVE",
        "section": "Qué revisar",
        "chunk_index": 1,
        "text": "Que el auto no tenga reporte de robo.",
        "score": score,
    }
    values.update(fields)
    return RetrievedChunk(**values)


class FakeRetriever:
    """Returns ``chunks`` for every query and records the queries."""

    def __init__(self, chunks: Sequence[RetrievedChunk]) -> None:
        self.chunks = list(chunks)
        self.queries: list[str] = []

    def search(self, query: str) -> list[RetrievedChunk]:
        self.queries.append(query)
        return list(self.chunks)


class FailingRetriever:
    """Raises ``RetrieverNotAvailableError``, like a missing index."""

    def search(self, query: str) -> list[RetrievedChunk]:
        raise RetrieverNotAvailableError("There is no document index. Rebuild it.")


def assert_memory_well_formed(messages: Sequence[BaseMessage]) -> None:
    """The agent's memory invariant: the next turn can always be sent to a provider.

    Every tool-call id of an ``AIMessage`` has exactly one ``ToolMessage``, and no empty
    ``AIMessage`` or invalid tool call without id is left in the history.
    """
    answered = Counter(m.tool_call_id for m in messages if isinstance(m, ToolMessage))
    for message in messages:
        if not isinstance(message, AIMessage):
            continue
        calls = [*message.tool_calls, *message.invalid_tool_calls]
        assert calls or message.text.strip(), f"empty AIMessage left in memory: {message!r}"
        for call in calls:
            assert call.get("id"), f"tool call without id left in memory: {call!r}"
            count = answered[call["id"]]
            assert count == 1, f"call {call['id']} has {count} ToolMessages"


TEST_RETRY_POLICY = RetryPolicy(max_attempts=3, initial_wait_seconds=2.0, max_wait_seconds=30.0)


def build_test_agent(
    tools: Sequence[BaseTool],
    *models: tuple[str, BaseChatModel],
    sleep: RecordingSleep | None = None,
) -> CopilotAgent:
    """A ``CopilotAgent`` over fake chat models, with waits recorded instead of slept."""
    return CopilotAgent(list(models), tools, TEST_RETRY_POLICY, sleep=sleep or RecordingSleep())
