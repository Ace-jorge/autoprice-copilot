"""Ask a live LLM provider questions that it answers with the project's tools.

Without a question it runs the fixed question set (phases 2 and 3) and checks which tools
the LLM chose. It needs the provider's key, so run it with the local .env file:

    uv run --env-file .env python scripts/ask.py --provider gemini
    uv run --env-file .env python scripts/ask.py --provider nvidia_nim "¿Cuánto vale ...?"

This is a live check, not the phase 4 evaluation: no metrics, no repetitions.
"""

import argparse
import json
import logging
import sys
import time
from dataclasses import dataclass
from typing import get_args

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from autoprice_copilot.agent.tool_calling import answer_with_tools
from autoprice_copilot.config import ProviderName, Settings
from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_TOOL_NAME,
    SEARCH_DOCS_TOOL_NAME,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
)
from autoprice_copilot.wiring import build_chat_model, build_tools

# Short names keep the question table below readable.
ESTIMATE = ESTIMATE_PRICE_TOOL_NAME
SEARCH = SEARCH_SIMILAR_LISTINGS_TOOL_NAME
DOCS = SEARCH_DOCS_TOOL_NAME
TOOL_OUTPUT_PREVIEW_CHARS = 400
RATE_LIMIT_MARKERS = ("429", "rate limit", "resource_exhausted", "quota")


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
    """Answer one question, or the fixed question set, with the chosen provider."""
    arguments = _parse_arguments()
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings()
    provider: ProviderName = arguments.provider or settings.default_provider
    started = time.perf_counter()
    tools = build_tools(settings)
    print(f"Tools ready in {time.perf_counter() - started:.1f}s")
    chat_model = build_chat_model(settings, provider)
    print(f"Provider: {provider} | model: {_model_id(settings, provider)}\n")
    questions = (
        (LiveQuestion(arguments.question, (frozenset(),), "free question"),)
        if arguments.question
        else LIVE_QUESTIONS
    )
    for number, question in enumerate(questions, start=1):
        if number > 1 and arguments.pause:
            time.sleep(arguments.pause)
        _ask(chat_model, tools, question, number, check_tools=not arguments.question)


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="?", help="omit it to run the fixed question set")
    parser.add_argument("--provider", choices=get_args(ProviderName), help="default: settings")
    parser.add_argument(
        "--pause", type=float, default=0.0, help="seconds between questions (free-tier limits)"
    )
    return parser.parse_args()


def _ask(
    chat_model: BaseChatModel,
    tools: list[BaseTool],
    question: LiveQuestion,
    number: int,
    *,
    check_tools: bool,
) -> None:
    print(f"## {number}. {question.text}\nExpected: {question.expectation}")
    started = time.perf_counter()
    try:
        result = answer_with_tools(chat_model, tools, question.text)
    except Exception as error:  # A live check reports API failures and keeps going.
        kind = "rate limit" if _is_rate_limit(error) else "API error"
        print(f"ERROR ({kind}) after {time.perf_counter() - started:.1f}s: {error}\n")
        return
    elapsed = time.perf_counter() - started
    for call in result.tool_calls:
        print(f"- tool {call.name}({json.dumps(call.arguments, ensure_ascii=False)})")
        print(f"  -> {call.output[:TOOL_OUTPUT_PREVIEW_CHARS]}")
    print(f"Answer ({elapsed:.1f}s, rounds={result.rounds}, completed={result.completed}):")
    print(result.answer)
    for source in result.sources:
        print(f"- source {source.document_id}:{source.chunk_index} (score {source.score:.3f})")
    if check_tools:
        chosen = frozenset(call.name for call in result.tool_calls)
        print(f"Tools as expected: {'yes' if chosen in question.accepted_tools else 'NO'}")
    print()


def _is_rate_limit(error: Exception) -> bool:
    text = str(error).lower()
    return any(marker in text for marker in RATE_LIMIT_MARKERS)


def _model_id(settings: Settings, provider: ProviderName) -> str | None:
    return settings.nvidia_model_id if provider == "nvidia_nim" else settings.gemini_model_id


if __name__ == "__main__":
    main()
