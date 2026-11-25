"""Test doubles that replace the ports: a scripted chat model and price models.

Imported as ``from fakes import ...``: ``pythonpath = ["tests"]`` in ``pyproject.toml``
makes this work with ``--import-mode=importlib``.
"""

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from autoprice_copilot.pricing.base import PriceEstimate
from autoprice_copilot.schema import CarFeatures, Currency


class FakeToolCallingModel(BaseChatModel):
    """Answers with ``responses`` in order and records every list of messages it got."""

    responses: list[AIMessage]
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
        return ChatResult(generations=[ChatGeneration(message=self.responses[len(self.calls) - 1])])


def tool_call_message(*calls: tuple[str, dict[str, Any]]) -> AIMessage:
    """An ``AIMessage`` that asks for the given ``(name, arguments)`` tool calls."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": arguments, "id": f"call-{index}", "type": "tool_call"}
            for index, (name, arguments) in enumerate(calls)
        ],
    )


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
