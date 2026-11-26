"""Retries with exponential waits, then the next provider: one LLM call that survives a
rate limit or a provider outage.

Every attempt is recorded (provider, outcome, latency, wait), because the evaluation must
report rate-limit errors even when a retry succeeded. ``sleep`` is injected so tests check
the waits without waiting.
"""

import logging
import time
from collections.abc import Callable, Sequence
from typing import Literal

from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, ConfigDict, Field

from autoprice_copilot.providers.errors import ProviderErrorKind, classify_provider_error

logger = logging.getLogger(__name__)

ToolCallingModel = Runnable[LanguageModelInput, AIMessage]
# (provider name, chat model already bound to the tools), in the order they are tried.
NamedModel = tuple[str, ToolCallingModel]
Sleep = Callable[[float], None]
WAIT_GROWTH_FACTOR = 2


class RetryPolicy(BaseModel):
    """Attempts per provider (the first one included) and the waits between them."""

    model_config = ConfigDict(frozen=True)

    max_attempts: int = Field(ge=1)
    initial_wait_seconds: float = Field(ge=0.0)
    max_wait_seconds: float = Field(ge=0.0)

    def wait_before_retry(self, failed_attempts: int) -> float:
        """``initial × 2^(n-1)`` after ``n`` failed attempts, never above the cap."""
        wait = self.initial_wait_seconds * WAIT_GROWTH_FACTOR ** (failed_attempts - 1)
        return min(wait, self.max_wait_seconds)


class ProviderAttempt(BaseModel):
    """One call to one provider. ``waited_seconds`` is the pause before this attempt."""

    model_config = ConfigDict(frozen=True)

    provider: str
    outcome: Literal["ok", "error"]
    error_kind: ProviderErrorKind | None = None
    error_message: str | None = None
    latency_seconds: float = Field(ge=0.0)
    waited_seconds: float = Field(default=0.0, ge=0.0)


class AllProvidersFailedError(RuntimeError):
    """No provider answered. ``attempts`` holds every try, for the log and the metrics."""

    def __init__(self, attempts: list[ProviderAttempt]) -> None:
        providers = ", ".join(dict.fromkeys(attempt.provider for attempt in attempts))
        super().__init__(f"No LLM provider answered after {len(attempts)} attempts ({providers})")
        self.attempts = attempts


def invoke_with_fallback(
    models: Sequence[NamedModel],
    messages: LanguageModelInput,
    policy: RetryPolicy,
    sleep: Sleep = time.sleep,
) -> tuple[AIMessage, list[ProviderAttempt]]:
    """Ask each provider in order until one answers; return the answer and every attempt.

    Raises ``AllProvidersFailedError`` when every provider failed or ran out of attempts.
    """
    attempts: list[ProviderAttempt] = []
    for provider, model in models:
        response = _invoke_with_retries(provider, model, messages, policy, sleep, attempts)
        if response is not None:
            return response, attempts
        logger.warning("Provider %s did not answer; trying the next one, if any", provider)
    raise AllProvidersFailedError(attempts)


def _invoke_with_retries(
    provider: str,
    model: ToolCallingModel,
    messages: LanguageModelInput,
    policy: RetryPolicy,
    sleep: Sleep,
    attempts: list[ProviderAttempt],
) -> AIMessage | None:
    """The answer of ``provider``, or ``None`` once it failed for good. Appends to ``attempts``."""
    wait = 0.0
    for attempt_number in range(1, policy.max_attempts + 1):
        if wait:
            sleep(wait)
        started = time.perf_counter()
        try:
            response = model.invoke(messages)
        # The one broad catch in the project: ChatNVIDIA raises a bare Exception for HTTP
        # errors. Nothing is swallowed: the error is classified, logged and recorded.
        except Exception as error:
            kind = classify_provider_error(error)
            attempts.append(_failed(provider, kind, error, started, wait))
            if kind == "fatal":
                # exc_info keeps the traceback: a "fatal" error may be a bug of ours.
                logger.warning("Provider %s failed (%s)", provider, error, exc_info=True)
                return None
            logger.warning("Provider %s: %s on attempt %d", provider, kind, attempt_number)
            wait = policy.wait_before_retry(attempt_number)
            continue
        attempts.append(
            ProviderAttempt(
                provider=provider,
                outcome="ok",
                latency_seconds=time.perf_counter() - started,
                waited_seconds=wait,
            )
        )
        return response
    return None


def _failed(
    provider: str, kind: ProviderErrorKind, error: Exception, started: float, waited: float
) -> ProviderAttempt:
    return ProviderAttempt(
        provider=provider,
        outcome="error",
        error_kind=kind,
        error_message=f"{type(error).__name__}: {error}",
        latency_seconds=time.perf_counter() - started,
        waited_seconds=waited,
    )
