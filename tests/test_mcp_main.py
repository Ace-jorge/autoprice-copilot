"""Tests for the MCP entry point: settings -> toolbox -> server over stdio."""

from typing import Any

import pytest
from fakes import SETTINGS_ENV_VARS, FakePriceModel, FakeRetriever
from mcp.server.mcpserver import MCPServer

from autoprice_copilot.config import Settings
from autoprice_copilot.mcp_server import __main__ as entry_point
from autoprice_copilot.tools.toolbox import Toolbox


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings in these tests come only from the arguments, never from the shell."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_main_builds_toolbox_from_settings_and_runs_stdio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SIMILAR_LISTINGS_LIMIT", "7")
    received: list[Settings] = []
    transports: list[str] = []

    def fake_build_toolbox(settings: Settings) -> Toolbox:
        received.append(settings)
        return Toolbox(
            price_model=FakePriceModel(),
            listings=[],
            similar_listings_limit=settings.similar_listings_limit,
            similar_listings_year_window=settings.similar_listings_year_window,
            retriever=FakeRetriever([]),
            docs_min_score=settings.rag_min_score,
        )

    def fake_run(self: MCPServer, transport: str = "stdio", **kwargs: Any) -> None:
        transports.append(transport)

    monkeypatch.setattr(entry_point, "build_toolbox", fake_build_toolbox)
    monkeypatch.setattr(MCPServer, "run", fake_run)

    entry_point.main()

    assert [settings.similar_listings_limit for settings in received] == [7]
    assert transports == ["stdio"]
