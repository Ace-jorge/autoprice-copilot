"""Tests for the classification of provider errors. Exceptions are built by hand, no SDK call."""

import pytest
from langchain_core.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelRateLimitError,
    ModelTimeoutError,
)

from autoprice_copilot.providers.errors import classify_provider_error


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        pytest.param(ModelRateLimitError("quota"), "rate_limit", id="gemini-rate-limit"),
        pytest.param(Exception("[429] Too Many Requests"), "rate_limit", id="nvidia-429"),
        pytest.param(ModelAPIError("503 high demand"), "transient", id="gemini-5xx"),
        pytest.param(ModelConnectionError("reset"), "transient", id="connection"),
        pytest.param(ModelTimeoutError("slow"), "transient", id="timeout"),
        pytest.param(Exception("[503] Service Unavailable"), "transient", id="nvidia-503"),
        pytest.param(Exception("[500] Internal Server Error"), "transient", id="nvidia-500"),
        pytest.param(OSError("connection aborted"), "transient", id="requests-oserror"),
        pytest.param(TimeoutError("read timed out"), "transient", id="builtin-timeout"),
        pytest.param(Exception("[401] Unauthorized"), "fatal", id="nvidia-401"),
        pytest.param(Exception("[404] Not Found"), "fatal", id="nvidia-404"),
        pytest.param(ModelAuthenticationError("bad key"), "fatal", id="gemini-auth"),
        pytest.param(ValueError("Received ill-formed response"), "fatal", id="bug-or-bad-reply"),
        pytest.param(TypeError("unexpected argument"), "fatal", id="our-own-bug"),
    ],
)
def test_errors_are_classified_by_what_retrying_can_fix(
    error: BaseException, expected: str
) -> None:
    assert classify_provider_error(error) == expected


def test_status_must_start_the_message_to_count() -> None:
    error = Exception("The model mentioned [429] in its text")

    assert classify_provider_error(error) == "fatal"
