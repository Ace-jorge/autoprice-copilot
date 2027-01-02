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
# Sent instead of arguments that the API would reject with a 400.
NO_ARGUMENTS = "{}"


class StandardToolCallsChatNVIDIA(ChatNVIDIA):
    """``ChatNVIDIA`` that sends every tool call of the history in a form the API accepts.

    The SDK builds the history from ``additional_kwargs``, in OpenAI's format, and ignores
    the standard ``AIMessage.tool_calls``. That fails in two cases:

    - Calls made by another provider were lost after a fallback, and NVIDIA got tool results
      without their calls: with two cars, it could swap their prices (issue #38).
    - NVIDIA's own malformed calls went back as they came, and the API rejected every later
      request of the session (issue #41).

    Only ``invoke`` is covered: the project does not use streaming or async calls. Remove
    this class when the SDK reads ``AIMessage.tool_calls``, if the NVIDIA tests in
    ``tests/test_providers_wire.py``, those of malformed calls included, pass without it.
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

    A message without calls, or with NVIDIA's own calls if the API accepts them all, is
    returned as it is. Any other is copied with the calls that LangChain read, which are the
    ones with a tool result. The copy has a new ``additional_kwargs``, because the original
    stays in the agent's memory and Gemini needs its own fields.
    """
    if not isinstance(message, AIMessage):
        return message
    own_calls = message.additional_kwargs.get("tool_calls")
    if own_calls and all(_is_accepted(call) for call in own_calls):
        return message
    # Same order as the tool results, which already tell the model why an invalid call failed.
    calls = [_openai_tool_call(call, _arguments_json(call["args"])) for call in message.tool_calls]
    calls += [_openai_tool_call(call, NO_ARGUMENTS) for call in message.invalid_tool_calls]
    if not calls and not own_calls:
        return message
    additional_kwargs = {
        key: value
        for key, value in message.additional_kwargs.items()
        if key not in ("tool_calls", "function_call")  # the second is the old format
    }
    if calls:
        additional_kwargs["tool_calls"] = calls
    return message.model_copy(update={"additional_kwargs": additional_kwargs})


def _is_accepted(raw_call: Any) -> bool:
    """Whether the API accepts this call in the history: a name, and a JSON object as text.

    It never raises: an error here would repeat in every later request of the session.
    """
    try:
        function = raw_call["function"]
        arguments = json.loads(function["arguments"])
        json.dumps(arguments, allow_nan=False)  # json.loads accepts NaN; the API does not
        return isinstance(function["name"], str) and isinstance(arguments, dict)
    except (KeyError, TypeError, ValueError):
        return False


def _arguments_json(arguments: dict[str, Any]) -> str:
    try:
        return json.dumps(arguments, ensure_ascii=False, allow_nan=False)
    except ValueError:
        return NO_ARGUMENTS


def _openai_tool_call(call: ToolCall | InvalidToolCall, arguments: str) -> dict[str, Any]:
    function = {"name": call.get("name") or "", "arguments": arguments}
    return {"id": call["id"], "type": "function", "function": function}


def _thinking_kwargs(enabled: bool) -> dict[str, dict[str, bool]]:
    return {"chat_template_kwargs": {THINKING_TEMPLATE_KEY: enabled}}
