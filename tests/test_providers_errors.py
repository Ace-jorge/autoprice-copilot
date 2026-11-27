"""Tests for the classification of provider errors.

Most exceptions are built by hand. The OpenAI and Anthropic ones come from the real SDK
classes answering a fake HTTP transport, so the test sees exactly what the agent would see.
"""

from collections.abc import Callable
from typing import Any

import httpx
import httpx2
import pytest
from botocore.exceptions import (
    ClientError,
    EndpointConnectionError,
    NoCredentialsError,
    ReadTimeoutError,
)
from fakes import isolate_provider_sdks
from google.auth.exceptions import DefaultCredentialsError
from langchain_anthropic import ChatAnthropic
from langchain_core.exceptions import (
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelRateLimitError,
    ModelTimeoutError,
)
from langchain_openai import ChatOpenAI

from autoprice_copilot.providers.errors import classify_provider_error

# Error bodies as documented: https://platform.openai.com/docs/guides/error-codes and
# https://docs.anthropic.com/en/api/errors
OPENAI_ERROR_BODY = {"error": {"message": "fake", "type": "fake_error", "code": None}}
ANTHROPIC_ERROR_BODY = {"type": "error", "error": {"type": "fake_error", "message": "fake"}}


def openai_error(handler: Callable[[httpx.Request], httpx.Response]) -> Exception:
    """The exception ``ChatOpenAI`` raises when its HTTP transport answers with ``handler``."""
    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = ChatOpenAI(model="gpt-fake", api_key="fake-key", max_retries=0, http_client=client)
    return _raised_by(lambda: model.invoke("hola"))


def anthropic_error(handler: Callable[[httpx2.Request], httpx2.Response]) -> Exception:
    """The exception ``ChatAnthropic`` raises (the anthropic SDK 2.x uses ``httpx2``)."""
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    model = ChatAnthropic(
        model="claude-fake", api_key="fake-key", max_retries=0, http_client=client
    )
    return _raised_by(lambda: model.invoke("hola"))


def _raised_by(call: Callable[[], Any]) -> Exception:
    try:
        call()
    except Exception as error:
        return error
    raise AssertionError("the SDK call did not fail")


def botocore_error(code: str, status: Any) -> ClientError:
    """A Bedrock error as botocore raises it: the HTTP status sits in the response dict."""
    response: Any = {"Error": {"Code": code, "Message": "fake"}}
    response["ResponseMetadata"] = {"HTTPStatusCode": status}
    return ClientError(response, "Converse")


class ErrorWithResponse(Exception):
    """An error whose ``response`` attribute has some shape other than botocore's."""

    def __init__(self, response: Any) -> None:
        super().__init__("fake")
        self.response = response


@pytest.fixture(autouse=True)
def isolated_sdks(monkeypatch: pytest.MonkeyPatch) -> None:
    isolate_provider_sdks(monkeypatch)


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


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        pytest.param(400, "fatal", id="400-bad-request"),
        pytest.param(401, "fatal", id="401-bad-key"),
        pytest.param(404, "fatal", id="404-unknown-model"),
        pytest.param(429, "rate_limit", id="429-rate-limit"),
        pytest.param(500, "transient", id="500-server-error"),
        pytest.param(529, "transient", id="529-overloaded"),
    ],
)
def test_openai_and_anthropic_http_errors_are_classified_by_status(
    status: int, expected: str
) -> None:
    openai = openai_error(lambda request: httpx.Response(status, json=OPENAI_ERROR_BODY))
    claude = anthropic_error(lambda request: httpx2.Response(status, json=ANTHROPIC_ERROR_BODY))

    assert classify_provider_error(openai) == expected
    assert classify_provider_error(claude) == expected


@pytest.mark.parametrize("failure", ["ConnectError", "ReadTimeout"])
def test_openai_and_anthropic_connection_and_timeout_errors_are_transient(failure: str) -> None:
    def openai_fails(request: httpx.Request) -> httpx.Response:
        raise getattr(httpx, failure)("fake network failure", request=request)

    def anthropic_fails(request: httpx2.Request) -> httpx2.Response:
        raise getattr(httpx2, failure)("fake network failure", request=request)

    assert classify_provider_error(openai_error(openai_fails)) == "transient"
    assert classify_provider_error(anthropic_error(anthropic_fails)) == "transient"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        pytest.param(botocore_error("ThrottlingException", 429), "rate_limit", id="throttling"),
        pytest.param(botocore_error("ModelNotReadyException", 429), "rate_limit", id="not-ready"),
        pytest.param(
            botocore_error("ServiceUnavailableException", 503), "transient", id="unavailable"
        ),
        pytest.param(botocore_error("InternalServerException", 500), "transient", id="internal"),
        pytest.param(botocore_error("AccessDeniedException", 403), "fatal", id="access-denied"),
        pytest.param(botocore_error("ValidationException", 400), "fatal", id="validation"),
        pytest.param(ReadTimeoutError(endpoint_url="https://fake"), "transient", id="timeout"),
        pytest.param(NoCredentialsError(), "fatal", id="no-aws-credentials"),
        # Not an OSError: the agent goes to the fallback without retrying (accepted).
        pytest.param(
            EndpointConnectionError(endpoint_url="https://fake"), "fatal", id="no-endpoint"
        ),
    ],
)
def test_bedrock_errors_are_classified_by_their_http_status(
    error: BaseException, expected: str
) -> None:
    assert classify_provider_error(error) == expected


def test_missing_google_cloud_credentials_are_fatal() -> None:
    assert classify_provider_error(DefaultCredentialsError("no ADC")) == "fatal"


@pytest.mark.parametrize(
    "response",
    [
        pytest.param({"Error": {"Code": "Throttling"}}, id="no-response-metadata"),
        pytest.param({"ResponseMetadata": "not a dict"}, id="metadata-not-a-dict"),
        pytest.param({"ResponseMetadata": {"HTTPStatusCode": "429"}}, id="status-as-text"),
        pytest.param({"ResponseMetadata": {}}, id="no-status"),
        pytest.param(httpx.Response(429), id="httpx-response-object"),
        pytest.param(None, id="none"),
    ],
)
def test_unexpected_response_shapes_never_break_the_classifier(response: Any) -> None:
    assert classify_provider_error(ErrorWithResponse(response)) == "fatal"
