"""``CopilotAgent``: the one entry point to the agent for scripts, evaluation and the API.

It runs one turn of a session through the graph and turns that turn's messages into an
``AgentAnswer``: the answer with its citations, the tools called, the provider attempts and
how the turn ended. Citations only come from the current turn, never from earlier ones.
"""

import time
from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from autoprice_copilot.agent.citations import append_sources, collect_sources
from autoprice_copilot.agent.graph import (
    UNPARSED_ARGUMENTS_ERROR,
    TurnStatus,
    build_agent_graph,
    current_turn,
)
from autoprice_copilot.agent.resilience import ProviderAttempt, RetryPolicy, Sleep
from autoprice_copilot.tools.models import DocumentSource, ToolError

COMPLETED_STATUSES: frozenset[TurnStatus] = frozenset({"answered", "no_docs"})


class ToolCallRecord(BaseModel):
    """One tool call the LLM asked for, valid or not, with the JSON the tool returned.

    An invalid call (arguments the provider could not parse) has ``raw_arguments`` and
    ``parse_error`` instead of ``arguments``. ``output`` is ``None`` if no ``ToolMessage``
    answered the call.
    """

    model_config = ConfigDict(frozen=True)

    name: str | None
    arguments: dict[str, Any] | None
    raw_arguments: str | None = None
    parse_error: str | None = None
    output: str | None


class AgentAnswer(BaseModel):
    """The answer of one turn plus what happened on the way (for scripts, evals and tests).

    ``sources`` are the document fragments cited at the end of ``answer``; only an
    ``answered`` turn has them. ``provider`` is the one that wrote the last LLM response.
    ``rounds`` counts the tool rounds that actually ran.
    """

    model_config = ConfigDict(frozen=True)

    answer: str
    status: TurnStatus
    tool_calls: list[ToolCallRecord]
    sources: list[DocumentSource] = Field(default_factory=list)
    attempts: list[ProviderAttempt] = Field(default_factory=list)
    provider: str | None = None
    rounds: int = Field(ge=0)

    @property
    def completed(self) -> bool:
        """``True`` for a real answer, including the "no sé" written by code."""
        return self.status in COMPLETED_STATUSES


class CopilotAgent:
    """The LangGraph agent with per-session memory and provider fallback."""

    def __init__(
        self,
        chat_models: Sequence[tuple[str, BaseChatModel]],
        tools: Sequence[BaseTool],
        retry_policy: RetryPolicy,
        *,
        checkpointer: BaseCheckpointSaver | None = None,
        sleep: Sleep = time.sleep,
    ) -> None:
        self.providers = [name for name, _ in chat_models]
        self._graph = build_agent_graph(
            chat_models, tools, retry_policy, checkpointer=checkpointer, sleep=sleep
        )

    def ask(self, question: str, session_id: str) -> AgentAnswer:
        """Answer ``question`` as the next turn of ``session_id`` (a new id = a new chat)."""
        turn_start = {
            "messages": [HumanMessage(question)],
            "attempts": [],
            "status": "answered",
            "discarded": [],
        }
        state = self._graph.invoke(turn_start, _session_config(session_id))
        return _answer_from_turn(current_turn(state["messages"]), state)

    def history(self, session_id: str) -> list[BaseMessage]:
        """The messages stored for ``session_id`` (empty for an unknown session)."""
        snapshot = self._graph.get_state(_session_config(session_id))
        return list(snapshot.values.get("messages", []))


def _session_config(session_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": session_id}}


def _answer_from_turn(turn: list[BaseMessage], state: dict[str, Any]) -> AgentAnswer:
    status: TurnStatus = state["status"]
    attempts: list[ProviderAttempt] = state["attempts"]
    records = tool_call_records([*turn, *state["discarded"]])
    sources = collect_sources(records) if status == "answered" else []
    final = turn[-1]
    successful = [attempt.provider for attempt in attempts if attempt.outcome == "ok"]
    return AgentAnswer(
        answer=append_sources(final.text, sources),
        status=status,
        tool_calls=records,
        sources=sources,
        attempts=attempts,
        provider=successful[-1] if successful and status != "providers_failed" else None,
        rounds=_executed_rounds(turn),
    )


def tool_call_records(turn: Sequence[BaseMessage]) -> list[ToolCallRecord]:
    """Every call, valid or invalid, of the turn's ``AIMessage`` objects, with its output."""
    outputs = {m.tool_call_id: m.text for m in turn if isinstance(m, ToolMessage)}
    records: list[ToolCallRecord] = []
    for message in turn:
        if not isinstance(message, AIMessage):
            continue
        records += [
            ToolCallRecord(
                name=call["name"], arguments=call["args"], output=outputs.get(call["id"])
            )
            for call in message.tool_calls
        ]
        records += [
            ToolCallRecord(
                name=call.get("name"),
                arguments=None,
                raw_arguments=call.get("args"),
                parse_error=call.get("error") or UNPARSED_ARGUMENTS_ERROR,
                output=outputs.get(call["id"]) if call.get("id") else None,
            )
            for call in message.invalid_tool_calls
        ]
    return records


def _executed_rounds(turn: Sequence[BaseMessage]) -> int:
    """Tool requests whose calls ran: those cut by the round limit do not count."""
    not_run = {
        m.tool_call_id
        for m in turn
        if isinstance(m, ToolMessage) and _error_code(m.text) == "tool_round_limit"
    }
    return sum(
        1
        for m in turn
        if isinstance(m, AIMessage)
        and m.tool_calls + m.invalid_tool_calls
        and not any(call.get("id") in not_run for call in [*m.tool_calls, *m.invalid_tool_calls])
    )


def _error_code(output: str) -> str | None:
    try:
        return ToolError.model_validate_json(output).error_code
    except ValidationError:
        return None
