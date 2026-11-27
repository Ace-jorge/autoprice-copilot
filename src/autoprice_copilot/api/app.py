"""The FastAPI app: ``POST /chat`` and ``GET /health`` over a ``CopilotAgent``.

``create_app`` receives a factory instead of building the agent itself, so tests can pass
an agent over fake chat models; ``api/main.py`` passes the real one from ``wiring``. The
response is an explicit public model: provider error messages and raw tool outputs stay
inside the server.
"""

import logging
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, Request
from pydantic import BaseModel, ConfigDict, StringConstraints

from autoprice_copilot.agent.copilot import AgentAnswer, CopilotAgent
from autoprice_copilot.agent.graph import TurnStatus
from autoprice_copilot.tools.models import DocumentSource

logger = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 2000
# Session ids become memory keys, so only short, plain identifiers are accepted.
SESSION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"

AgentFactory = Callable[[], CopilotAgent]
Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)
]
SessionId = Annotated[str, StringConstraints(pattern=SESSION_ID_PATTERN)]


class ChatRequest(BaseModel):
    """One question. Without ``session_id`` the server starts a new conversation."""

    model_config = ConfigDict(extra="forbid")

    question: Question
    session_id: SessionId | None = None


class ToolCallSummary(BaseModel):
    """A tool the LLM asked for. Both fields are ``None``-able: an invalid call that the
    agent recovered from has no parsed arguments and may have no name.
    """

    name: str | None
    arguments: dict[str, Any] | None


class ChatResponse(BaseModel):
    """The turn's answer (sources already appended by code) and what the agent did.

    ``completed`` is ``False`` when the turn could not be answered (every provider failed,
    or the agent gave up); the request still succeeds and the turn stays in the session.
    """

    session_id: str
    answer: str
    status: TurnStatus
    completed: bool
    provider: str | None
    sources: list[DocumentSource]
    tool_calls: list[ToolCallSummary]


class HealthResponse(BaseModel):
    """The server is up and the agent was built with these providers, in order."""

    status: Literal["ok"]
    providers: list[str]


router = APIRouter()


def get_agent(request: Request) -> CopilotAgent:
    """The agent built at startup (see ``create_app``)."""
    return request.app.state.agent


Agent = Annotated[CopilotAgent, Depends(get_agent)]


@router.post("/chat")
def chat(request: ChatRequest, agent: Agent) -> ChatResponse:
    """Answer ``question`` as the next turn of ``session_id`` (a new one if missing).

    A plain ``def``: the agent blocks on the LLM, so FastAPI runs it in its thread pool.
    """
    session_id = request.session_id or uuid.uuid4().hex
    return to_chat_response(agent.ask(request.question, session_id), session_id)


@router.get("/health")
def health(agent: Agent) -> HealthResponse:
    """Cheap liveness check for Docker: never calls the LLM."""
    return HealthResponse(status="ok", providers=agent.providers)


def to_chat_response(answer: AgentAnswer, session_id: str) -> ChatResponse:
    """The public view of an ``AgentAnswer``: no attempts, raw outputs or parse errors."""
    return ChatResponse(
        session_id=session_id,
        answer=answer.answer,
        status=answer.status,
        completed=answer.completed,
        provider=answer.provider,
        sources=answer.sources,
        tool_calls=[
            ToolCallSummary(name=call.name, arguments=call.arguments) for call in answer.tool_calls
        ],
    )


def create_app(agent_factory: AgentFactory) -> FastAPI:
    """The app, with the agent built once by ``agent_factory`` when the server starts.

    A factory error (a missing key, dataset, model or index) stops the startup: the server
    never accepts requests half-built.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.agent = agent_factory()
        logger.info("Agent ready with providers %s", app.state.agent.providers)
        yield

    app = FastAPI(
        title="AutoPrice Copilot",
        summary="Used-car assistant: fair price, similar listings and buying questions.",
        lifespan=lifespan,
    )
    app.include_router(router)
    return app
