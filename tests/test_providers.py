"""Tests for the chat model factory and its seven adapters. No test reaches a provider.

Two kinds of tests: the SDK class replaced by ``RecordingChatModel`` (the exact arguments
each adapter passes), and the real SDK class built with fake values and the network
blocked (what those arguments become inside the SDK).
"""

import os
import socket
import subprocess
import sys
from typing import Any, get_args

import pytest
from fakes import (
    SDK_ENV_VARS,
    SETTINGS_ENV_VARS,
    FakeToolCallingModel,
    NetworkBlockedError,
    RecordingSleep,
    isolate_provider_sdks,
)
from langchain_core.messages import AIMessage

from autoprice_copilot.agent.resilience import RetryPolicy, invoke_with_fallback
from autoprice_copilot.config import ProviderName, Settings
from autoprice_copilot.providers import (
    anthropic,
    azure_foundry,
    bedrock,
    factory,
    gemini,
    nvidia_nim,
    openai,
    vertex,
)
from autoprice_copilot.providers.factory import ProviderNotConfiguredError, get_chat_model


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings in these tests come only from the arguments, never from the shell."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def isolated_sdks(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """For tests that build real SDK classes: no shell variables, no metadata, no network."""
    isolate_provider_sdks(monkeypatch)
    return monkeypatch


CONFIGURED: dict[str, Any] = {
    "nvidia_api_key": "fake-nvidia-key",
    "nvidia_model_id": "nvidia/fake-nemotron",
    "google_api_key": "fake-google-key",
    "gemini_model_id": "gemini-fake-flash",
    "openai_api_key": "fake-openai-key",
    "openai_model_id": "gpt-fake",
    "anthropic_api_key": "fake-anthropic-key",
    "anthropic_model_id": "claude-fake",
    "bedrock_model_id": "anthropic.claude-fake-v1:0",
    "aws_region": "us-east-1",
    "vertex_model_id": "gemini-fake-vertex",
    "google_cloud_project": "fake-project",
    "google_cloud_location": "us-central1",
    "azure_foundry_endpoint": "https://fake-resource.services.ai.azure.com/openai/v1",
    "azure_foundry_api_key": "fake-azure-key",
    "azure_foundry_model_id": "fake-deployment",
    "llm_temperature": 0.3,
}
NEW_SDK_MODULES = (
    "langchain_nvidia_ai_endpoints",
    "langchain_openai",
    "openai",
    "langchain_anthropic",
    "anthropic",
    "langchain_aws",
    "boto3",
    "botocore",
    "langchain_azure_ai",
    "azure",
)


class RecordingChatModel:
    """Stands in for an SDK chat class: it only records the arguments it was built with."""

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


@pytest.fixture
def fake_sdks(monkeypatch: pytest.MonkeyPatch) -> None:
    # Settings reads the environment: a NVIDIA_BASE_URL in the shell must not change results.
    monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)
    monkeypatch.setattr(nvidia_nim, "StandardToolCallsChatNVIDIA", RecordingChatModel)
    monkeypatch.setattr(gemini, "ChatGoogleGenerativeAI", RecordingChatModel)
    monkeypatch.setattr(openai, "ChatOpenAI", RecordingChatModel)
    monkeypatch.setattr(anthropic, "ChatAnthropic", RecordingChatModel)
    monkeypatch.setattr(bedrock, "ChatBedrockConverse", RecordingChatModel)
    monkeypatch.setattr(vertex, "ChatGoogleGenerativeAI", RecordingChatModel)
    monkeypatch.setattr(azure_foundry, "AzureAIOpenAIApiChatModel", RecordingChatModel)


def secret(value: Any) -> str:
    """The plain text of a key the adapter passed, whether as text or as ``SecretStr``."""
    return value if isinstance(value, str) else value.get_secret_value()


@pytest.mark.usefixtures("fake_sdks")
def test_nvidia_nim_builds_chatnvidia_from_settings() -> None:
    model = get_chat_model("nvidia_nim", Settings(**CONFIGURED))

    assert isinstance(model, RecordingChatModel)
    assert model.kwargs == {
        "model": "nvidia/fake-nemotron",
        "api_key": "fake-nvidia-key",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "temperature": 0.3,
        "model_kwargs": {"chat_template_kwargs": {"enable_thinking": False}},
        "usage_telemetry_enabled": False,
    }


@pytest.mark.usefixtures("fake_sdks")
def test_gemini_builds_chat_google_generative_ai_from_settings() -> None:
    model = get_chat_model("gemini", Settings(**CONFIGURED))

    assert isinstance(model, RecordingChatModel)
    assert model.kwargs == {
        "model": "gemini-fake-flash",
        "google_api_key": "fake-google-key",
        "temperature": 0.3,
        "timeout": 60.0,
        "max_retries": 1,
    }


@pytest.mark.usefixtures("fake_sdks")
def test_openai_builds_chat_openai_from_settings() -> None:
    model = get_chat_model("openai", Settings(**CONFIGURED))

    assert isinstance(model, RecordingChatModel)
    assert secret(model.kwargs.pop("api_key")) == "fake-openai-key"
    assert model.kwargs == {
        "model": "gpt-fake",
        "reasoning_effort": None,
        "temperature": 0.3,
        "timeout": 60.0,
        "max_retries": 0,
    }


@pytest.mark.usefixtures("fake_sdks")
@pytest.mark.parametrize(
    ("model_id", "effort", "temperature"),
    [
        pytest.param("gpt-fake", None, 0.3, id="unset-other-model"),
        pytest.param("gpt-6-luna", None, None, id="unset-gpt-6"),
        # The SDK also ignores the case of the name when it picks the Responses API.
        pytest.param("GPT-6-luna", None, None, id="unset-gpt-6-upper-case"),
        pytest.param("gpt-6-luna", "none", 0.3, id="none"),
        pytest.param("gpt-6-luna", "low", None, id="low-gpt-6"),
        pytest.param("gpt-fake", "low", None, id="low-other-model"),
    ],
)
def test_openai_temperature_is_passed_only_if_the_model_does_not_reason(
    model_id: str, effort: str | None, temperature: float | None
) -> None:
    configured = {**CONFIGURED, "openai_model_id": model_id, "openai_reasoning_effort": effort}

    model = get_chat_model("openai", Settings(**configured))

    assert isinstance(model, RecordingChatModel)
    # ``None`` means "not sent": the wire tests check that the key is absent from the request.
    assert model.kwargs["temperature"] == temperature
    assert model.kwargs["reasoning_effort"] == effort


@pytest.mark.usefixtures("fake_sdks")
def test_anthropic_builds_chat_anthropic_from_settings() -> None:
    model = get_chat_model("anthropic", Settings(**CONFIGURED))

    assert isinstance(model, RecordingChatModel)
    assert secret(model.kwargs.pop("api_key")) == "fake-anthropic-key"
    assert model.kwargs == {
        "model": "claude-fake",
        "temperature": 0.3,
        "timeout": 60.0,
        "max_retries": 0,
    }


@pytest.mark.usefixtures("fake_sdks")
def test_bedrock_builds_chat_bedrock_converse_from_settings() -> None:
    model = get_chat_model("bedrock", Settings(**CONFIGURED))

    assert isinstance(model, RecordingChatModel)
    assert model.kwargs == {
        "model": "anthropic.claude-fake-v1:0",
        "region_name": "us-east-1",
        "temperature": 0.3,
        "timeout": 60.0,
        "max_retries": 0,
    }


@pytest.mark.usefixtures("fake_sdks")
def test_vertex_builds_chat_google_generative_ai_on_vertex_from_settings() -> None:
    model = get_chat_model("vertex", Settings(**CONFIGURED))

    assert isinstance(model, RecordingChatModel)
    assert model.kwargs == {
        "model": "gemini-fake-vertex",
        "vertexai": True,
        "project": "fake-project",
        "location": "us-central1",
        "google_api_key": None,
        "temperature": 0.3,
        "timeout": 60.0,
        "max_retries": 1,
    }


@pytest.mark.usefixtures("fake_sdks")
def test_azure_foundry_builds_azure_ai_openai_api_chat_model_from_settings() -> None:
    model = get_chat_model("azure_foundry", Settings(**CONFIGURED))

    assert isinstance(model, RecordingChatModel)
    assert model.kwargs == {
        "endpoint": "https://fake-resource.services.ai.azure.com/openai/v1",
        "credential": "fake-azure-key",
        "model": "fake-deployment",
        "temperature": 0.3,
        "timeout": 60.0,
        "max_retries": 0,
    }


@pytest.mark.usefixtures("fake_sdks")
def test_nemotron_reasoning_is_turned_on_by_setting() -> None:
    model = get_chat_model("nvidia_nim", Settings(**CONFIGURED, nvidia_enable_thinking=True))

    assert model.kwargs["model_kwargs"] == {"chat_template_kwargs": {"enable_thinking": True}}


@pytest.mark.usefixtures("fake_sdks")
def test_gemini_timeout_comes_from_settings() -> None:
    model = get_chat_model("gemini", Settings(**CONFIGURED, llm_timeout_seconds=15))

    assert model.kwargs["timeout"] == 15.0


@pytest.mark.usefixtures("isolated_sdks")
def test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry() -> None:
    model = get_chat_model("gemini", Settings(**CONFIGURED))

    assert model.max_retries == 1
    assert model.timeout == 60.0


@pytest.mark.usefixtures("isolated_sdks")
def test_network_guard_refuses_connections_and_dns_lookups() -> None:
    # The guard every real-SDK test relies on: if an SDK tried to reach the network (for
    # example, a cloud metadata service looking for credentials), the test would fail.
    with pytest.raises(NetworkBlockedError):
        socket.create_connection(("127.0.0.1", 9), timeout=1)
    with pytest.raises(NetworkBlockedError):
        socket.getaddrinfo("bedrock-runtime.us-east-1.amazonaws.com", 443)


@pytest.mark.usefixtures("isolated_sdks")
def test_openai_and_azure_sdks_make_a_single_attempt_with_the_timeout() -> None:
    settings = Settings(**CONFIGURED, llm_timeout_seconds=15)

    for provider in ("openai", "azure_foundry"):
        model = get_chat_model(provider, settings)

        assert model.max_retries == 0, provider
        assert model.request_timeout == 15.0, provider


@pytest.mark.usefixtures("isolated_sdks")
def test_anthropic_sdk_makes_a_single_attempt_with_the_timeout() -> None:
    model = get_chat_model("anthropic", Settings(**CONFIGURED, llm_timeout_seconds=15))

    assert model.max_retries == 0
    assert model.default_request_timeout == 15.0


@pytest.mark.usefixtures("isolated_sdks")
def test_bedrock_client_makes_a_single_attempt_with_the_timeout_in_the_region() -> None:
    model = get_chat_model("bedrock", Settings(**CONFIGURED, llm_timeout_seconds=15))

    client_config = model.client.meta.config
    assert client_config.retries["total_max_attempts"] == 1
    assert client_config.connect_timeout == 15.0
    assert client_config.read_timeout == 15.0
    assert model.client.meta.region_name == "us-east-1"


def test_vertex_uses_the_vertex_backend_and_ignores_the_gemini_key(
    isolated_sdks: pytest.MonkeyPatch,
) -> None:
    isolated_sdks.setenv("GOOGLE_API_KEY", "gemini-key-that-must-not-reach-vertex")

    model = get_chat_model("vertex", Settings(**CONFIGURED))

    assert model.vertexai is True
    assert model.client.vertexai is True
    assert model.project == "fake-project"
    assert model.location == "us-central1"
    assert model.google_api_key is None
    assert model.max_retries == 1
    assert model.timeout == 60.0


def test_bedrock_and_vertex_build_without_cloud_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    isolate_provider_sdks(monkeypatch, aws_credentials=False)
    settings = Settings(**CONFIGURED)

    assert get_chat_model("bedrock", settings).client is not None
    assert get_chat_model("vertex", settings).client is not None


@pytest.mark.usefixtures("isolated_sdks")
def test_anthropic_temperature_restriction_fails_at_call_time_and_falls_back() -> None:
    # langchain-anthropic rejects temperature != 1 for some recent Claude models, but only
    # when the request is built: the agent sees a fatal error and uses the next provider.
    settings = Settings(**CONFIGURED | {"anthropic_model_id": "claude-sonnet-5-5"})
    claude = get_chat_model("anthropic", settings)
    fallback = FakeToolCallingModel(responses=[AIMessage("Respuesta del respaldo.")])
    policy = RetryPolicy(max_attempts=3, initial_wait_seconds=2.0, max_wait_seconds=30.0)

    answer, attempts = invoke_with_fallback(
        [("anthropic", claude), ("gemini", fallback)], "hola", policy, RecordingSleep()
    )

    assert answer.content == "Respuesta del respaldo."
    assert [(a.provider, a.outcome, a.error_kind) for a in attempts] == [
        ("anthropic", "error", "fatal"),
        ("gemini", "ok", None),
    ]
    assert "temperature" in (attempts[0].error_message or "")


@pytest.mark.usefixtures("fake_sdks")
@pytest.mark.parametrize(
    ("provider", "missing_field", "variable"),
    [
        pytest.param("nvidia_nim", "nvidia_api_key", "NVIDIA_API_KEY", id="nvidia-key"),
        pytest.param("nvidia_nim", "nvidia_model_id", "NVIDIA_MODEL_ID", id="nvidia-model"),
        pytest.param("gemini", "google_api_key", "GOOGLE_API_KEY", id="gemini-key"),
        pytest.param("gemini", "gemini_model_id", "GEMINI_MODEL_ID", id="gemini-model"),
        pytest.param("openai", "openai_api_key", "OPENAI_API_KEY", id="openai-key"),
        pytest.param("openai", "openai_model_id", "OPENAI_MODEL_ID", id="openai-model"),
        pytest.param("anthropic", "anthropic_api_key", "ANTHROPIC_API_KEY", id="anthropic-key"),
        pytest.param("anthropic", "anthropic_model_id", "ANTHROPIC_MODEL_ID", id="anthropic-model"),
        pytest.param("bedrock", "bedrock_model_id", "BEDROCK_MODEL_ID", id="bedrock-model"),
        pytest.param("bedrock", "aws_region", "AWS_REGION", id="bedrock-region"),
        pytest.param("vertex", "vertex_model_id", "VERTEX_MODEL_ID", id="vertex-model"),
        pytest.param("vertex", "google_cloud_project", "GOOGLE_CLOUD_PROJECT", id="vertex-project"),
        pytest.param(
            "vertex", "google_cloud_location", "GOOGLE_CLOUD_LOCATION", id="vertex-location"
        ),
        pytest.param(
            "azure_foundry", "azure_foundry_endpoint", "AZURE_FOUNDRY_ENDPOINT", id="azure-url"
        ),
        pytest.param(
            "azure_foundry", "azure_foundry_api_key", "AZURE_FOUNDRY_API_KEY", id="azure-key"
        ),
        pytest.param(
            "azure_foundry", "azure_foundry_model_id", "AZURE_FOUNDRY_MODEL_ID", id="azure-model"
        ),
    ],
)
def test_missing_setting_names_the_variable_to_set(
    provider: str, missing_field: str, variable: str
) -> None:
    settings = Settings(**(CONFIGURED | {missing_field: None}))

    with pytest.raises(ProviderNotConfiguredError, match=variable):
        get_chat_model(provider, settings)  # type: ignore[arg-type]


@pytest.mark.usefixtures("fake_sdks")
def test_empty_environment_variables_count_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setenv("NVIDIA_MODEL_ID", "")

    with pytest.raises(ProviderNotConfiguredError, match="NVIDIA_API_KEY"):
        get_chat_model("nvidia_nim", Settings())


def test_every_provider_name_has_an_adapter_module() -> None:
    assert set(factory._ADAPTER_MODULES) == set(get_args(ProviderName))


def test_unknown_provider_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unsupported provider"):
        get_chat_model("mistral", Settings(**CONFIGURED))  # type: ignore[arg-type]


def test_requesting_gemini_loads_no_other_provider_sdk() -> None:
    script = (
        "import sys\n"
        "from autoprice_copilot.config import Settings\n"
        "from autoprice_copilot.providers.factory import get_chat_model\n"
        "get_chat_model('gemini', Settings(google_api_key='k', gemini_model_id='m'))\n"
        f"print(sorted(m for m in {NEW_SDK_MODULES!r} if m in sys.modules))\n"
    )

    cleared = {*SETTINGS_ENV_VARS, *SDK_ENV_VARS}
    env = {name: value for name, value in os.environ.items() if name not in cleared}

    output = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True, env=env
    ).stdout

    assert output.strip() == "[]"
