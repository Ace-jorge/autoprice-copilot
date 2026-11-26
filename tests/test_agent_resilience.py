"""Tests for retries with exponential waits and the fallback between providers."""

import pytest
from fakes import FakeToolCallingModel, RecordingSleep
from langchain_core.exceptions import ModelRateLimitError
from langchain_core.messages import AIMessage, HumanMessage

from autoprice_copilot.agent.resilience import (
    AllProvidersFailedError,
    RetryPolicy,
    invoke_with_fallback,
)

POLICY = RetryPolicy(max_attempts=3, initial_wait_seconds=2.0, max_wait_seconds=30.0)
MESSAGES = [HumanMessage("Hola")]


def rate_limit() -> ModelRateLimitError:
    return ModelRateLimitError("429 quota exceeded")


def test_rate_limit_is_retried_with_exponential_waits() -> None:
    model = FakeToolCallingModel(responses=[rate_limit(), rate_limit(), AIMessage("Hola.")])
    sleep = RecordingSleep()

    response, attempts = invoke_with_fallback([("nvidia_nim", model)], MESSAGES, POLICY, sleep)

    assert response.text == "Hola."
    assert sleep.waits == [2.0, 4.0]
    assert [attempt.outcome for attempt in attempts] == ["error", "error", "ok"]
    assert [attempt.waited_seconds for attempt in attempts] == [0.0, 2.0, 4.0]


def test_wait_never_exceeds_max_seconds() -> None:
    policy = RetryPolicy(max_attempts=5, initial_wait_seconds=10.0, max_wait_seconds=15.0)

    assert [policy.wait_before_retry(n) for n in (1, 2, 3, 4)] == [10.0, 15.0, 15.0, 15.0]


def test_fallback_provider_answers_after_primary_exhausts_attempts() -> None:
    primary = FakeToolCallingModel(responses=[rate_limit()] * 3)
    fallback = FakeToolCallingModel(responses=[AIMessage("Respuesta de respaldo.")])
    sleep = RecordingSleep()

    response, attempts = invoke_with_fallback(
        [("nvidia_nim", primary), ("gemini", fallback)], MESSAGES, POLICY, sleep
    )

    assert response.text == "Respuesta de respaldo."
    assert [(a.provider, a.outcome) for a in attempts] == [
        ("nvidia_nim", "error"),
        ("nvidia_nim", "error"),
        ("nvidia_nim", "error"),
        ("gemini", "ok"),
    ]
    assert sleep.waits == [2.0, 4.0]  # no wait after the last attempt nor before the fallback


def test_fatal_error_skips_retries_and_goes_to_fallback() -> None:
    primary = FakeToolCallingModel(responses=[Exception("[401] Unauthorized")])
    fallback = FakeToolCallingModel(responses=[AIMessage("Listo.")])
    sleep = RecordingSleep()

    _, attempts = invoke_with_fallback(
        [("nvidia_nim", primary), ("gemini", fallback)], MESSAGES, POLICY, sleep
    )

    assert len(primary.calls) == 1
    assert sleep.waits == []
    assert attempts[0].error_kind == "fatal"


def test_all_providers_failing_raises_with_every_attempt() -> None:
    primary = FakeToolCallingModel(responses=[Exception("[401] Unauthorized")])
    fallback = FakeToolCallingModel(responses=[rate_limit()] * 3)

    with pytest.raises(AllProvidersFailedError) as raised:
        invoke_with_fallback(
            [("nvidia_nim", primary), ("gemini", fallback)], MESSAGES, POLICY, RecordingSleep()
        )

    assert [a.provider for a in raised.value.attempts] == ["nvidia_nim"] + ["gemini"] * 3
    assert "nvidia_nim, gemini" in str(raised.value)


def test_attempts_record_provider_outcome_and_latency() -> None:
    model = FakeToolCallingModel(responses=[rate_limit(), AIMessage("Hola.")])

    _, attempts = invoke_with_fallback([("gemini", model)], MESSAGES, POLICY, RecordingSleep())

    failed, succeeded = attempts
    assert failed.provider == succeeded.provider == "gemini"
    assert failed.error_kind == "rate_limit"
    assert failed.error_message == "ModelRateLimitError: 429 quota exceeded"
    assert succeeded.error_kind is None
    assert failed.latency_seconds >= 0 and succeeded.latency_seconds >= 0


def test_our_own_bug_is_a_fatal_attempt_with_traceback_in_the_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    model = FakeToolCallingModel(responses=[TypeError("unexpected keyword 'tool'")])

    with pytest.raises(AllProvidersFailedError) as raised:
        invoke_with_fallback([("gemini", model)], MESSAGES, POLICY, RecordingSleep())

    [attempt] = raised.value.attempts
    assert attempt.error_kind == "fatal"
    assert attempt.error_message is not None and attempt.error_message.startswith("TypeError")
    assert any(record.exc_info for record in caplog.records)
