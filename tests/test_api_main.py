"""Tests for the API composition: settings -> agent -> app, without real models or data."""

import pytest
from fakes import SETTINGS_ENV_VARS, FakeToolCallingModel, build_test_agent
from fastapi.testclient import TestClient

from autoprice_copilot.agent.copilot import CopilotAgent
from autoprice_copilot.api import main as entry_point
from autoprice_copilot.config import Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings in these tests come only from what the test sets, never from the shell."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_build_app_builds_the_agent_from_settings_at_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FALLBACK_PROVIDER", "none")
    received: list[Settings] = []

    def fake_build_agent(settings: Settings) -> CopilotAgent:
        received.append(settings)
        return build_test_agent([], ("gemini", FakeToolCallingModel(responses=[])))

    monkeypatch.setattr(entry_point, "build_agent", fake_build_agent)

    app = entry_point.build_app()
    assert received == []  # nothing is built on import or on build_app()
    with TestClient(app) as client:
        health = client.get("/health").json()

    assert [settings.fallback_provider for settings in received] == ["none"]
    assert health["providers"] == ["gemini"]
