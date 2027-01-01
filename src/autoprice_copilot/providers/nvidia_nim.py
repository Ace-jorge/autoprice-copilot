"""NVIDIA NIM adapter (build.nvidia.com free endpoint, OpenAI-compatible API).

The only module that imports ``langchain_nvidia_ai_endpoints``.
"""

import json
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.messages.tool import InvalidToolCall, ToolCall
from langchain_core.outputs import ChatResult
from langchain_nvidia_ai_endpoints import ChatNVIDIA

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "nvidia_nim"
# Nemotron "thinks" before answering unless told not to. It is off by default because it
# multiplies latency; NVIDIA_ENABLE_THINKING turns it on to measure the trade-off. Documented
# in the model's API reference:
# https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/apireference
# Chat templates ignore keys they do not know, so other NIM models are not affected.
THINKING_TEMPLATE_KEY = "enable_thinking"
# ChatNVIDIA sends usage telemetry to NVIDIA by default; this project does not opt in.
USAGE_TELEMETRY_ENABLED = False


class StandardToolCallsChatNVIDIA(ChatNVIDIA):
    """``ChatNVIDIA`` that also sends the tool calls made by another provider.

    The SDK builds the history from ``additional_kwargs``, in OpenAI's format, and ignores
    the standard ``AIMessage.tool_calls``. After a fallback, the calls made by Gemini or
    OpenAI were lost and NVIDIA got tool results without their calls: with two cars, it could
    swap their prices (issue #38).

    Only ``invoke`` is covered: the project does not use streaming or async calls. Remove
    this class when the SDK reads ``AIMessage.tool_calls``; the fallback tests in
    ``tests/test_providers_wire.py`` will pass without it.
    """

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        return super()._generate([_with_openai_tool_calls(m) for m in messages], *args, **kwargs)


def build_chat_model(settings: Settings) -> ChatNVIDIA:
    """Build ``ChatNVIDIA`` with the model, key, base URL and temperature from settings."""
    api_key = required_setting(settings.nvidia_api_key, "NVIDIA_API_KEY", PROVIDER)
    model_id = required_setting(settings.nvidia_model_id, "NVIDIA_MODEL_ID", PROVIDER)
    return StandardToolCallsChatNVIDIA(
        model=model_id,
        api_key=api_key.get_secret_value(),
        base_url=settings.nvidia_base_url,
        temperature=settings.llm_temperature,
        model_kwargs=_thinking_kwargs(settings.nvidia_enable_thinking),
        usage_telemetry_enabled=USAGE_TELEMETRY_ENABLED,
    )


def _with_openai_tool_calls(message: BaseMessage) -> BaseMessage:
    """``message`` with its tool calls where the SDK looks for them.

    A message without calls, or with the calls already there (NVIDIA's own), is returned as
    it is. Any other is copied with a new ``additional_kwargs``, because the original stays in
    the agent's memory and Gemini needs its own fields.
    """
    if not isinstance(message, AIMessage) or message.additional_kwargs.get("tool_calls"):
        return message
    # Same order as the tool results. The API answers 400 to arguments that are not valid JSON
    # and to a null name; the tool result already tells the model why an invalid call failed.
    calls = [
        _openai_tool_call(call, json.dumps(call["args"], ensure_ascii=False))
        for call in message.tool_calls
    ]
    calls += [_openai_tool_call(call, "{}") for call in message.invalid_tool_calls]
    if not calls:
        return message
    additional_kwargs = {**message.additional_kwargs, "tool_calls": calls}
    additional_kwargs.pop("function_call", None)  # the old format, with only the last call
    return message.model_copy(update={"additional_kwargs": additional_kwargs})


def _openai_tool_call(call: ToolCall | InvalidToolCall, arguments: str) -> dict[str, Any]:
    function = {"name": call.get("name") or "", "arguments": arguments}
    return {"id": call["id"], "type": "function", "function": function}


def _thinking_kwargs(enabled: bool) -> dict[str, dict[str, bool]]:
    return {"chat_template_kwargs": {THINKING_TEMPLATE_KEY: enabled}}
