"""Tests for the chat model factory and its adapters. The SDK classes are replaced."""

import subprocess
import sys
from typing import Any

import pytest
from fakes import SETTINGS_ENV_VARS

from autoprice_copilot.config import Settings
from autoprice_copilot.providers import gemini, nvidia_nim
from autoprice_copilot.providers.factory import ProviderNotConfiguredError, get_chat_model


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings in these tests come only from the arguments, never from the shell."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


CONFIGURED = {
    "nvidia_api_key": "fake-nvidia-key",
    "nvidia_model_id": "nvidia/fake-nemotron",
    "google_api_key": "fake-google-key",
    "gemini_model_id": "gemini-fake-flash",
    "llm_temperature": 0.3,
}


class RecordingChatModel:
    """Stands in for an SDK chat class: it only records the arguments it was built with."""

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


@pytest.fixture
def fake_sdks(monkeypatch: pytest.MonkeyPatch) -> None:
    # Settings reads the environment: a NVIDIA_BASE_URL in the shell must not change results.
    monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)
    monkeypatch.setattr(nvidia_nim, "ChatNVIDIA", RecordingChatModel)
    monkeypatch.setattr(gemini, "ChatGoogleGenerativeAI", RecordingChatModel)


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
def test_nemotron_reasoning_is_turned_on_by_setting() -> None:
    model = get_chat_model("nvidia_nim", Settings(**CONFIGURED, nvidia_enable_thinking=True))

    assert model.kwargs["model_kwargs"] == {"chat_template_kwargs": {"enable_thinking": True}}


@pytest.mark.usefixtures("fake_sdks")
def test_gemini_timeout_comes_from_settings() -> None:
    model = get_chat_model("gemini", Settings(**CONFIGURED, llm_timeout_seconds=15))

    assert model.kwargs["timeout"] == 15.0


def test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry() -> None:
    model = get_chat_model("gemini", Settings(**CONFIGURED))

    assert model.max_retries == 1
    assert model.timeout == 60.0


@pytest.mark.usefixtures("fake_sdks")
@pytest.mark.parametrize(
    ("provider", "missing_field", "variable"),
    [
        pytest.param("nvidia_nim", "nvidia_api_key", "NVIDIA_API_KEY", id="nvidia-key"),
        pytest.param("nvidia_nim", "nvidia_model_id", "NVIDIA_MODEL_ID", id="nvidia-model"),
        pytest.param("gemini", "google_api_key", "GOOGLE_API_KEY", id="gemini-key"),
        pytest.param("gemini", "gemini_model_id", "GEMINI_MODEL_ID", id="gemini-model"),
    ],
)
def test_missing_key_or_model_id_names_the_variable_to_set(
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


def test_unknown_provider_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unsupported provider"):
        get_chat_model("openai", Settings(**CONFIGURED))  # type: ignore[arg-type]


def test_requesting_gemini_does_not_load_the_nvidia_sdk() -> None:
    script = (
        "import sys\n"
        "from autoprice_copilot.config import Settings\n"
        "from autoprice_copilot.providers.factory import get_chat_model\n"
        "get_chat_model('gemini', Settings(google_api_key='k', gemini_model_id='m'))\n"
        "print('langchain_nvidia_ai_endpoints' in sys.modules)\n"
    )

    output = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    ).stdout

    assert output.strip() == "False"
