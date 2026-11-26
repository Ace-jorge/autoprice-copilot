"""Run the evaluation cases against live LLM providers, or rebuild the report tables.

Each provider runs alone, without fallback, so its metrics never include the other's
answers. Results are appended to evals/results/<column>.jsonl as soon as each turn ends,
and a new run skips what is already done, so a run cut halfway (or spread over several
days) loses nothing. It needs the providers' keys, so run it with the local .env file:

    uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --pause 10
    uv run python scripts/run_evals.py --report

Not run in CI: the logic it uses (src/autoprice_copilot/evals/) is tested offline.
"""

import argparse
import logging
import sys
import time
import uuid
from pathlib import Path
from typing import get_args

from autoprice_copilot.agent.copilot import AgentAnswer, CopilotAgent
from autoprice_copilot.config import ProviderName, Settings
from autoprice_copilot.evals.cases import EvalCase, load_cases
from autoprice_copilot.evals.records import (
    EvalRecord,
    RunConfig,
    append_record,
    finished_keys,
    read_records,
    record_from_answer,
    run_config,
)
from autoprice_copilot.evals.report import render_report, replace_auto_section
from autoprice_copilot.wiring import build_agent

CASES_PATH = Path("evals/preguntas.yaml")
RESULTS_DIR = Path("evals/results")
EVALS_DOC = Path("docs/EVALS.md")
DEFAULT_REPETITIONS = 3
DEFAULT_PAUSE_SECONDS = 10.0
# A provider's run stops after this many scored turns in a row without any answer.
MAX_CONSECUTIVE_FAILURES = 3


def main() -> None:
    """Run the requested providers, or regenerate the tables of docs/EVALS.md."""
    arguments = _parse_arguments()
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    cases = load_cases(CASES_PATH)
    if arguments.report:
        _write_report(cases)
        return
    settings = Settings()
    for provider in arguments.providers:
        config = run_config(settings, provider, arguments.label, arguments.pause)
        _run_provider(build_agent(settings, providers=[provider]), cases, config, arguments)


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--providers", type=_providers, default=[], help="comma-separated, e.g. nvidia_nim,gemini"
    )
    parser.add_argument("--repetitions", type=int, default=DEFAULT_REPETITIONS)
    parser.add_argument(
        "--pause",
        type=float,
        default=DEFAULT_PAUSE_SECONDS,
        help="seconds before every turn (free-tier rate limits); not counted in latency",
    )
    parser.add_argument("--label", default="", help="variant name, e.g. thinking")
    parser.add_argument("--report", action="store_true", help="only rebuild docs/EVALS.md tables")
    arguments = parser.parse_args()
    if not arguments.report and not arguments.providers:
        parser.error("give --providers or --report")
    return arguments


def _providers(text: str) -> list[ProviderName]:
    names = [name.strip() for name in text.split(",") if name.strip()]
    unknown = [name for name in names if name not in get_args(ProviderName)]
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown providers: {', '.join(unknown)}")
    return names  # type: ignore[return-value]


def _run_provider(
    agent: CopilotAgent, cases: list[EvalCase], config: RunConfig, arguments: argparse.Namespace
) -> None:
    path = RESULTS_DIR / f"{config.column}.jsonl"
    done = finished_keys(read_records([path]))
    print(f"== {config.column} ({config.model_id}), prompt {config.system_prompt_version}")
    failures_in_a_row = 0
    for repetition in range(1, arguments.repetitions + 1):
        for case in cases:
            key = (*_key_prefix(config), case.id, repetition)
            if key in done:
                continue
            record = _run_case(agent, case, repetition, config)
            append_record(path, record)
            print(f"{case.id} rep {repetition}: {record.status} in {record.latency_seconds:.1f}s")
            failures_in_a_row = failures_in_a_row + 1 if record.status == "providers_failed" else 0
            if _has_fatal_error(record) or failures_in_a_row >= MAX_CONSECUTIVE_FAILURES:
                print(f"Stopping {config.column}: {record.attempts[-1].error_message}")
                return


def _key_prefix(config: RunConfig) -> tuple[str, str, str, str]:
    return (config.provider, config.label, config.model_id, config.system_prompt_version)


def _run_case(
    agent: CopilotAgent, case: EvalCase, repetition: int, config: RunConfig
) -> EvalRecord:
    """Setup turns first in a fresh session, then the scored question."""
    session_id = uuid.uuid4().hex
    for setup_question in case.setup_turns:
        setup = _ask(agent, setup_question, session_id, config.pause_seconds)[0]
        if setup.status == "providers_failed":
            return record_from_answer(
                config, case.id, repetition, case.question, setup, 0.0, setup_failed=True
            )
    answer, latency = _ask(agent, case.question, session_id, config.pause_seconds)
    return record_from_answer(config, case.id, repetition, case.question, answer, latency)


def _ask(
    agent: CopilotAgent, question: str, session_id: str, pause: float
) -> tuple[AgentAnswer, float]:
    """The pause comes before the turn and is not part of the measured latency."""
    time.sleep(pause)
    started = time.perf_counter()
    answer = agent.ask(question, session_id)
    return answer, time.perf_counter() - started


def _has_fatal_error(record: EvalRecord) -> bool:
    return any(attempt.error_kind == "fatal" for attempt in record.attempts)


def _write_report(cases: list[EvalCase]) -> None:
    records = read_records(sorted(RESULTS_DIR.glob("*.jsonl")))
    document = EVALS_DOC.read_text(encoding="utf-8")
    EVALS_DOC.write_text(
        replace_auto_section(document, render_report(records, cases)), encoding="utf-8"
    )
    print(f"Updated {EVALS_DOC} with {len(records)} records")


if __name__ == "__main__":
    main()
