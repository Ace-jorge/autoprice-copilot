"""Builders of evaluation cases and records for the evals tests (``from evals_builders import``)."""

from datetime import UTC, datetime
from typing import Any

from autoprice_copilot.agent.copilot import ToolCallRecord
from autoprice_copilot.agent.resilience import ProviderAttempt
from autoprice_copilot.evals.cases import EvalCase
from autoprice_copilot.evals.records import EvalRecord, RunConfig

ESTIMATE_OUTPUT = '{"estimated_price": 20000.0, "currency": "USD"}'


def run_config(provider: str = "gemini", **overrides: Any) -> RunConfig:
    values: dict[str, Any] = {
        "provider": provider,
        "model_id": f"{provider}-model",
        "temperature": 0.0,
        "nvidia_enable_thinking": False,
        "system_prompt_version": "prompt-v1",
        "rag_min_score": 0.85,
        "rag_top_k": 4,
        "pause_seconds": 10.0,
    }
    return RunConfig(**(values | overrides))


def case(case_id: str = "precio-uno", **overrides: Any) -> EvalCase:
    values: dict[str, Any] = {
        "id": case_id,
        "category": "precio",
        "author": "developer",
        "question": "¿Cuánto vale?",
        "accepted_tools": [["estimate_price"]],
        "must_say_dont_know": False,
    }
    return EvalCase.model_validate(values | overrides)


def call(
    name: str = "estimate_price", output: str = ESTIMATE_OUTPUT, **overrides: Any
) -> ToolCallRecord:
    values: dict[str, Any] = {"name": name, "arguments": {"make": "Toyota"}, "output": output}
    return ToolCallRecord(**(values | overrides))


def ok_attempt(provider: str = "gemini", **overrides: Any) -> ProviderAttempt:
    values: dict[str, Any] = {"provider": provider, "outcome": "ok", "latency_seconds": 1.0}
    return ProviderAttempt(**(values | overrides))


def rate_limited(provider: str = "gemini") -> ProviderAttempt:
    return ProviderAttempt(
        provider=provider,
        outcome="error",
        error_kind="rate_limit",
        error_message="ModelRateLimitError: 429",
        latency_seconds=0.1,
    )


def record(case_id: str = "precio-uno", repetition: int = 1, **overrides: Any) -> EvalRecord:
    values: dict[str, Any] = {
        "config": run_config(),
        "case_id": case_id,
        "repetition": repetition,
        "recorded_at": datetime(2026, 11, 25, 12, 0, tzinfo=UTC),
        "question": "¿Cuánto vale?",
        "answer": "Vale 20,000 USD.",
        "status": "answered",
        "tool_calls": [call()],
        "source_ids": [],
        "attempts": [ok_attempt()],
        "latency_seconds": 2.0,
    }
    return EvalRecord(**(values | overrides))
