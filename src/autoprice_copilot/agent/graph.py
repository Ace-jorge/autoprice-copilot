"""The LangGraph agent: four nodes and two conditional edges.

    START -> call_llm --(route_after_llm)--> run_tools --(route_after_tools)--> call_llm
                     |                                 '-> answer_no_docs -> END
                     |-> give_up -> END
                     '-> END   (final answer, or every provider failed)

The checkpointer stores each session's messages under its ``thread_id``: that is the
memory. The system prompt is not stored; it is prepended on every LLM call. The original
``AIMessage`` objects stay untouched in memory: Gemini 3 needs the "thought signatures"
they carry when the conversation continues after a tool call.

Memory invariant, kept by ``give_up``: every tool-call id has exactly one ``ToolMessage``,
and no empty ``AIMessage`` or invalid call without id is left. Without it, the next turn
of the session would be rejected by the provider.
"""

import logging
import time
from collections.abc import Sequence
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    BaseMessage,
    HumanMessage,
    RemoveMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.messages.tool import InvalidToolCall, ToolCall
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from pydantic import ValidationError

from autoprice_copilot.agent.prompts import (
    INCOMPLETE_ANSWER,
    NO_DOCS_ANSWER,
    PROVIDERS_FAILED_ANSWER,
    SYSTEM_PROMPT,
)
from autoprice_copilot.agent.resilience import (
    AllProvidersFailedError,
    ProviderAttempt,
    RetryPolicy,
    Sleep,
    invoke_with_fallback,
)
from autoprice_copilot.tools.models import SEARCH_DOCS_TOOL_NAME, SearchDocsResult, ToolError

logger = logging.getLogger(__name__)

# Rounds of tool execution per turn. If the LLM asks for tools once more after the last
# one, they are not run and the turn ends as incomplete.
MAX_TOOL_ROUNDS = 3

TurnStatus = Literal["answered", "no_docs", "incomplete", "providers_failed"]
# The reason given for an invalid tool call when the provider gives none.
UNPARSED_ARGUMENTS_ERROR = "invalid JSON"
CALL_LLM = "call_llm"
RUN_TOOLS = "run_tools"
ANSWER_NO_DOCS = "answer_no_docs"
GIVE_UP = "give_up"


class AgentState(TypedDict):
    """``messages`` accumulate across turns (memory). The other channels have no reducer and
    last one turn: ``CopilotAgent`` resets them when a turn starts. ``attempts`` grows within
    the turn (``call_llm`` returns the previous attempts plus the new ones); ``status`` and
    ``discarded`` are overwritten by the node that sets them.

    ``status`` stays ``"answered"`` unless a node says otherwise. ``discarded`` keeps the
    unusable LLM response that ``give_up`` removed from memory, so its calls still count
    in the metrics.
    """

    messages: Annotated[list[AnyMessage], add_messages]
    attempts: list[ProviderAttempt]
    status: TurnStatus
    discarded: list[AIMessage]


def build_agent_graph(
    chat_models: Sequence[tuple[str, BaseChatModel]],
    tools: Sequence[BaseTool],
    retry_policy: RetryPolicy,
    *,
    checkpointer: BaseCheckpointSaver | None = None,
    sleep: Sleep = time.sleep,
) -> CompiledStateGraph:
    """Compile the agent. ``chat_models`` are tried in order on every LLM call."""
    models = [(name, model.bind_tools(list(tools))) for name, model in chat_models]
    tools_by_name = {tool.name: tool for tool in tools}

    def call_llm(state: AgentState) -> dict[str, Any]:
        messages = [SystemMessage(SYSTEM_PROMPT), *state["messages"]]
        try:
            response, attempts = invoke_with_fallback(models, messages, retry_policy, sleep)
        except AllProvidersFailedError as error:
            logger.error("%s", error)
            return {
                "messages": [AIMessage(PROVIDERS_FAILED_ANSWER)],
                "attempts": [*state["attempts"], *error.attempts],
                "status": "providers_failed",
            }
        return {"messages": [response], "attempts": [*state["attempts"], *attempts]}

    def run_tools(state: AgentState) -> dict[str, Any]:
        request = _last_ai_message(state)
        answers = [_run_tool_call(tools_by_name, call) for call in request.tool_calls]
        answers += [_invalid_call_answer(call) for call in request.invalid_tool_calls]
        return {"messages": answers}

    graph = StateGraph(AgentState)
    graph.add_node(CALL_LLM, call_llm)
    graph.add_node(RUN_TOOLS, run_tools)
    graph.add_node(ANSWER_NO_DOCS, answer_no_docs)
    graph.add_node(GIVE_UP, give_up)
    graph.add_edge(START, CALL_LLM)
    graph.add_conditional_edges(CALL_LLM, route_after_llm, [RUN_TOOLS, GIVE_UP, END])
    graph.add_conditional_edges(RUN_TOOLS, route_after_tools, [CALL_LLM, ANSWER_NO_DOCS])
    graph.add_edge(ANSWER_NO_DOCS, END)
    graph.add_edge(GIVE_UP, END)
    return graph.compile(checkpointer=checkpointer or new_memory())


def new_memory() -> InMemorySaver:
    """In-process memory. LangGraph only deserializes the project's own types it is told
    about (it warns now and will refuse in a future version), so ``ProviderAttempt`` is
    registered explicitly.
    """
    return InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=[ProviderAttempt]))


def route_after_llm(state: AgentState) -> str:
    """Run the requested tools, give up, or end with the LLM's answer."""
    if state["status"] == "providers_failed":
        return END
    response = _last_ai_message(state)
    calls = _all_calls(response)
    if calls:
        if not all(call.get("id") for call in calls):
            return GIVE_UP  # a call without id cannot get its ToolMessage
        requests_in_turn = sum(1 for m in current_turn(state["messages"]) if _is_tool_request(m))
        return RUN_TOOLS if requests_in_turn <= MAX_TOOL_ROUNDS else GIVE_UP
    return END if response.text.strip() else GIVE_UP


def route_after_tools(state: AgentState) -> str:
    """Answer "no sé" from code when the turn only searched the documents and found nothing.

    Only a parsed ``SearchDocsResult`` with ``found=False`` counts. A ``ToolError`` goes back
    to the LLM: with ``invalid_input`` it can fix the call, and with ``docs_unavailable``
    saying "nothing in my documents" would be false, because nothing was searched.
    """
    outputs = [m for m in current_turn(state["messages"]) if isinstance(m, ToolMessage)]
    if outputs and all(_is_docs_not_found(message) for message in outputs):
        return ANSWER_NO_DOCS
    return CALL_LLM


def answer_no_docs(state: AgentState) -> dict[str, Any]:
    """The documents do not cover the question: a fixed answer, so nothing is invented."""
    return {"messages": [AIMessage(NO_DOCS_ANSWER)], "status": "no_docs"}


def give_up(state: AgentState) -> dict[str, Any]:
    """End the turn as incomplete, leaving the memory well formed for the next turn."""
    response = _last_ai_message(state)
    calls = _all_calls(response)
    final = AIMessage(INCOMPLETE_ANSWER)
    if calls and all(call.get("id") for call in calls):
        logger.warning("Stopped after %d tool rounds without a final answer", MAX_TOOL_ROUNDS)
        answers = [_round_limit_answer(call) for call in calls]
        return {"messages": [*answers, final], "status": "incomplete"}
    logger.warning("Dropping an unusable LLM response: %r", response)
    return {
        "messages": [RemoveMessage(id=response.id), final],
        "status": "incomplete",
        "discarded": [response],
    }


def current_turn(messages: Sequence[BaseMessage]) -> list[BaseMessage]:
    """The messages after the last ``HumanMessage``: what this turn added."""
    for index in range(len(messages) - 1, -1, -1):
        if isinstance(messages[index], HumanMessage):
            return list(messages[index + 1 :])
    return list(messages)


def _last_ai_message(state: AgentState) -> AIMessage:
    message = state["messages"][-1]
    if not isinstance(message, AIMessage):
        raise TypeError(f"Expected the LLM's AIMessage last, got {type(message).__name__}")
    return message


def _all_calls(message: AIMessage) -> list[ToolCall | InvalidToolCall]:
    return [*message.tool_calls, *message.invalid_tool_calls]


def _is_tool_request(message: BaseMessage) -> bool:
    return isinstance(message, AIMessage) and bool(_all_calls(message))


def _is_docs_not_found(message: ToolMessage) -> bool:
    if (message.name or "").strip() != SEARCH_DOCS_TOOL_NAME:
        return False
    try:
        return not SearchDocsResult.model_validate_json(message.text).found
    except ValidationError:
        return False  # a ToolError, not an empty search


def _run_tool_call(tools_by_name: dict[str, BaseTool], call: ToolCall) -> ToolMessage:
    """Run one requested tool; an unknown name becomes a ``ToolError`` the LLM can fix.

    The name is looked up without surrounding spaces (Gemini sometimes sends
    ``" estimate_price"``). The ``ToolMessage`` keeps the name as sent, so the provider
    pairs the answer with its own call.
    """
    tool = tools_by_name.get(call["name"].strip())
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
    return ToolMessage(output, tool_call_id=call["id"], name=call["name"])


def _invalid_call_answer(call: InvalidToolCall) -> ToolMessage:
    """Arguments the provider could not parse: tell the LLM why, so it can retry."""
    reason = call.get("error") or UNPARSED_ARGUMENTS_ERROR
    error = ToolError(
        error_code="invalid_input",
        message=f"The arguments could not be parsed: {reason}. "
        "Call the tool again with valid JSON arguments.",
    )
    logger.info("Invalid tool call %s(%s): %s", call.get("name"), call.get("args"), error)
    return ToolMessage(error.model_dump_json(), tool_call_id=call["id"], name=call.get("name"))


def _round_limit_answer(call: ToolCall | InvalidToolCall) -> ToolMessage:
    error = ToolError(
        error_code="tool_round_limit",
        message=f"Not run: the limit of {MAX_TOOL_ROUNDS} tool rounds per question was reached.",
    )
    return ToolMessage(error.model_dump_json(), tool_call_id=call["id"], name=call.get("name"))
