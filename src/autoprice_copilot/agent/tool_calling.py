"""A minimal, bounded function-calling loop (the LangGraph agent replaces it in phase 4).

question -> LLM -> requested tools run -> results back to the LLM -> ... -> answer.
Sources found by ``search_docs`` are appended to a completed answer by code.
The original ``AIMessage`` objects stay in the history untouched: Gemini 3 needs the
"thought signatures" they carry when the conversation continues after a tool call.
"""

import logging
from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.messages.tool import ToolCall
from langchain_core.tools import BaseTool
from pydantic import BaseModel, ConfigDict, Field

from autoprice_copilot.agent.citations import append_sources, collect_sources
from autoprice_copilot.agent.prompts import SYSTEM_PROMPT
from autoprice_copilot.tools.models import DocumentSource, ToolError

logger = logging.getLogger(__name__)

# Rounds of tool execution. After the last one the LLM gets one more call to answer;
# if it still asks for tools, they are not run and the result is marked incomplete.
MAX_TOOL_ROUNDS = 3
# Shown to the user (in Spanish, like every answer) when the loop ends without a usable
# answer. The reason goes to the log, not to the user.
INCOMPLETE_ANSWER = "No pude completar la respuesta. Intenta de nuevo o reformula la pregunta."


class ToolCallRecord(BaseModel):
    """One tool call the LLM asked for, with the JSON the tool returned."""

    model_config = ConfigDict(frozen=True)

    name: str
    arguments: dict[str, Any]
    output: str


class ToolCallingResult(BaseModel):
    """The final answer plus what happened on the way (for scripts and tests).

    ``sources`` are the document fragments cited at the end of ``answer``; they are only
    set when the answer is ``completed``.
    """

    model_config = ConfigDict(frozen=True)

    answer: str
    tool_calls: list[ToolCallRecord]
    rounds: int
    completed: bool
    sources: list[DocumentSource] = Field(default_factory=list)


def answer_with_tools(
    chat_model: BaseChatModel, tools: Sequence[BaseTool], question: str
) -> ToolCallingResult:
    """Answer ``question`` letting the LLM call ``tools``, for at most ``MAX_TOOL_ROUNDS``."""
    model = chat_model.bind_tools(list(tools))
    tools_by_name = {tool.name: tool for tool in tools}
    messages: list[BaseMessage] = [SystemMessage(SYSTEM_PROMPT), HumanMessage(question)]
    records: list[ToolCallRecord] = []
    for rounds in range(MAX_TOOL_ROUNDS + 1):
        response: AIMessage = model.invoke(messages)
        messages.append(response)
        if not response.tool_calls:
            if response.invalid_tool_calls:
                logger.warning(
                    "LLM sent tool calls with invalid arguments: %s", response.invalid_tool_calls
                )
                return _incomplete(records, rounds)
            if not response.text.strip():
                logger.warning("LLM returned an empty answer without tool calls")
                return _incomplete(records, rounds)
            sources = collect_sources(records)
            return ToolCallingResult(
                answer=append_sources(response.text, sources),
                tool_calls=records,
                rounds=rounds,
                completed=True,
                sources=sources,
            )
        if rounds == MAX_TOOL_ROUNDS:
            break
        for call in response.tool_calls:
            record = _run_tool_call(tools_by_name, call)
            records.append(record)
            messages.append(ToolMessage(record.output, tool_call_id=call["id"], name=call["name"]))
    logger.warning("Stopped after %d tool rounds without a final answer", MAX_TOOL_ROUNDS)
    return _incomplete(records, MAX_TOOL_ROUNDS)


def _incomplete(records: list[ToolCallRecord], rounds: int) -> ToolCallingResult:
    """A result the caller can tell apart from a real answer (``completed=False``)."""
    return ToolCallingResult(
        answer=INCOMPLETE_ANSWER, tool_calls=records, rounds=rounds, completed=False
    )


def _run_tool_call(tools_by_name: dict[str, BaseTool], call: ToolCall) -> ToolCallRecord:
    """Run one requested tool; an unknown name becomes a ``ToolError`` the LLM can fix."""
    tool = tools_by_name.get(call["name"])
    if tool is None:
        error = ToolError(
            error_code="unknown_tool",
            message=f"There is no tool named {call['name']!r}. "
            f"Available tools: {', '.join(sorted(tools_by_name))}.",
        )
        output = error.model_dump_json()
    else:
        output = str(tool.invoke(call["args"]))
    logger.info("Tool %s(%s) -> %s", call["name"], call["args"], output)
    return ToolCallRecord(name=call["name"], arguments=call["args"], output=output)
