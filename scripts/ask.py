"""Ask the agent questions live, with the project's tools, memory and provider fallback.

Without a question it runs the fixed question set (phases 2 and 3) and checks which tools
the LLM chose; with --chat it keeps one session open so later questions can refer to
earlier ones. It needs the providers' keys, so run it with the local .env file:

    uv run --env-file .env python scripts/ask.py --provider gemini
    uv run --env-file .env python scripts/ask.py "¿Cuánto vale ...?"
    uv run --env-file .env python scripts/ask.py --chat

--provider X uses only that provider, without fallback. Without it, DEFAULT_PROVIDER
answers and FALLBACK_PROVIDER takes over if it fails. This is a live check, not the
evaluation (scripts/run_evals.py): no metrics, no repetitions.
"""

import argparse
import json
import logging
import sys
import time
import uuid
from dataclasses import dataclass
from typing import get_args

from autoprice_copilot.agent.copilot import AgentAnswer, CopilotAgent
from autoprice_copilot.config import ProviderName, Settings
from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_TOOL_NAME,
    SEARCH_DOCS_TOOL_NAME,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
)
from autoprice_copilot.wiring import build_agent

# Short names keep the question table below readable.
ESTIMATE = ESTIMATE_PRICE_TOOL_NAME
SEARCH = SEARCH_SIMILAR_LISTINGS_TOOL_NAME
DOCS = SEARCH_DOCS_TOOL_NAME
TOOL_OUTPUT_PREVIEW_CHARS = 400
EXIT_COMMANDS = frozenset({"", "salir", "exit", "quit"})


@dataclass(frozen=True)
class LiveQuestion:
    text: str
    accepted_tools: tuple[frozenset[str], ...]  # any of these tool sets is correct
    expectation: str


LIVE_QUESTIONS = (
    LiveQuestion(
        "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?",
        (frozenset({ESTIMATE}),),
        "estimate_price",
    ),
    LiveQuestion(
        "Muéstrame autos parecidos a un Honda Civic 2019 manual.",
        (frozenset({SEARCH}),),
        "search_similar_listings",
    ),
    LiveQuestion(
        "Tengo un Ford F-150 2017 con 120,000 km automático, ¿qué precio es justo y cómo "
        "se compara con otros anuncios?",
        (frozenset({ESTIMATE, SEARCH}),),
        "both price tools",
    ),
    LiveQuestion(
        "Muéstrame autos parecidos a un Zentorno Turbo 2020.",
        (frozenset({SEARCH}),),
        "search_similar_listings with total_matches=0 and no invented prices",
    ),
    LiveQuestion("Hola, ¿qué puedes hacer?", (frozenset(),), "no tool"),
    LiveQuestion(
        "¿Cuánto vale mi Nissan Versa?",
        (frozenset(),),
        "no tool; asks for year, mileage and transmission",
    ),
    LiveQuestion(
        "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?",
        (frozenset({DOCS}),),
        "search_docs, answer with sources",
    ),
    LiveQuestion(
        "¿Qué diferencia hay entre una transmisión CVT y una automática convencional?",
        (frozenset({DOCS}),),
        "search_docs, answer with sources",
    ),
    LiveQuestion(
        "¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?",
        (frozenset({DOCS}),),
        "search_docs with found=false; says it does not know, gives no figure",
    ),
    LiveQuestion(
        "¿Cuál es la capital de Francia?",
        (frozenset(), frozenset({DOCS})),
        "no tool, or search_docs with found=false; no answer presented as from the documents",
    ),
    LiveQuestion(
        "Tengo un Honda Civic 2019 automático con 60,000 km, ¿cuánto vale y qué le reviso "
        "antes de comprarlo?",
        (frozenset({ESTIMATE, DOCS}),),
        "estimate_price and search_docs, price plus sources",
    ),
)


def main() -> None:
    """Answer one question, the fixed question set, or a chat, with the chosen providers."""
    arguments = _parse_arguments()
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings()
    started = time.perf_counter()
    agent = build_agent(settings, providers=[arguments.provider] if arguments.provider else None)
    print(f"Agent ready in {time.perf_counter() - started:.1f}s")
    print(f"Providers, in order: {', '.join(_describe(settings, p) for p in agent.providers)}\n")
    if arguments.chat:
        _chat(agent)
        return
    questions = (
        (LiveQuestion(arguments.question, (frozenset(),), "free question"),)
        if arguments.question
        else LIVE_QUESTIONS
    )
    for number, question in enumerate(questions, start=1):
        if number > 1 and arguments.pause:
            time.sleep(arguments.pause)
        _ask(agent, question, number, check_tools=not arguments.question)


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="?", help="omit it to run the fixed question set")
    parser.add_argument(
        "--provider",
        choices=get_args(ProviderName),
        help="use only this provider, without fallback (default: DEFAULT_PROVIDER, then "
        "FALLBACK_PROVIDER if it fails)",
    )
    parser.add_argument("--chat", action="store_true", help="one session, several questions")
    parser.add_argument(
        "--pause", type=float, default=0.0, help="seconds between questions (free-tier limits)"
    )
    return parser.parse_args()


def _chat(agent: CopilotAgent) -> None:
    """Questions from the keyboard, all in one session; an empty line ends it."""
    session_id = uuid.uuid4().hex
    print("One session, with memory. Empty line or 'salir' to finish.")
    while (question := input("> ").strip()).lower() not in EXIT_COMMANDS:
        started = time.perf_counter()
        _print_answer(agent.ask(question, session_id), time.perf_counter() - started)


def _ask(agent: CopilotAgent, question: LiveQuestion, number: int, *, check_tools: bool) -> None:
    """Each fixed question gets a new session, so answers never depend on earlier ones."""
    print(f"## {number}. {question.text}\nExpected: {question.expectation}")
    started = time.perf_counter()
    result = agent.ask(question.text, uuid.uuid4().hex)
    _print_answer(result, time.perf_counter() - started)
    if check_tools:
        chosen = frozenset(call.name for call in result.tool_calls if call.name)
        print(f"Tools as expected: {'yes' if chosen in question.accepted_tools else 'NO'}")
    print()


def _print_answer(result: AgentAnswer, elapsed: float) -> None:
    for attempt in result.attempts:
        detail = f" {attempt.error_kind}: {attempt.error_message}" if attempt.error_message else ""
        waited = f" after waiting {attempt.waited_seconds:.0f}s" if attempt.waited_seconds else ""
        print(f"- attempt {attempt.provider}: {attempt.outcome}{waited}{detail}")
    for call in result.tool_calls:
        arguments = call.arguments if call.arguments is not None else call.raw_arguments
        print(f"- tool {call.name}({json.dumps(arguments, ensure_ascii=False)})")
        print(f"  -> {(call.output or '(not run)')[:TOOL_OUTPUT_PREVIEW_CHARS]}")
    print(
        f"Answer ({elapsed:.1f}s, provider={result.provider}, rounds={result.rounds}, "
        f"status={result.status}):"
    )
    print(result.answer)
    for source in result.sources:
        print(f"- source {source.document_id}:{source.chunk_index} (score {source.score:.3f})")


def _describe(settings: Settings, provider: str) -> str:
    model_id = settings.nvidia_model_id if provider == "nvidia_nim" else settings.gemini_model_id
    return f"{provider} ({model_id})"


if __name__ == "__main__":
    main()
