"""Tests for the composition root: concrete implementations picked from settings."""

import json
from pathlib import Path
from typing import Any

import pytest
from fakes import SETTINGS_ENV_VARS, FakeSentenceTransformer, FakeToolCallingModel

from autoprice_copilot import wiring
from autoprice_copilot.config import Settings
from autoprice_copilot.data.storage import ListingsNotAvailableError, save_listings, split_path
from autoprice_copilot.pricing.base import PriceModelNotAvailableError
from autoprice_copilot.pricing.baseline import BaselinePriceModel
from autoprice_copilot.pricing.radar import AutoPriceRadarModel
from autoprice_copilot.providers import gemini, nvidia_nim
from autoprice_copilot.providers.factory import ProviderNotConfiguredError
from autoprice_copilot.rag import embeddings
from autoprice_copilot.rag.base import Retriever, RetrieverNotAvailableError
from autoprice_copilot.rag.chroma_store import build_index
from autoprice_copilot.rag.documents import split_document
from autoprice_copilot.schema import CarListing
from autoprice_copilot.wiring import (
    build_agent,
    build_chat_model,
    build_embedder,
    build_price_model,
    build_retriever,
    build_toolbox,
    build_tools,
)

DOCUMENT = "# Consulta en el REPUVE\n\n## Qué revisar\n\nQue el auto no tenga reporte de robo.\n"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings in these tests come only from the arguments, never from the shell."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def fake_sentence_transformer(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test in this module may download the real embedding model."""
    monkeypatch.setattr(embeddings, "SentenceTransformer", FakeSentenceTransformer)


def _index_settings(tmp_path: Path, **overrides: Any) -> Settings:
    settings = Settings(chroma_dir=tmp_path / "chroma", **overrides)
    chunks = split_document("repuve-consulta.md", DOCUMENT, settings.rag_chunk_max_chars)
    build_index(
        chunks,
        build_embedder(settings),
        settings.chroma_dir,
        settings.embedding_model_id,
        settings.embedding_model_revision,
    )
    return settings


def test_radar_setting_builds_the_radar_stub() -> None:
    model = build_price_model(Settings(price_model="radar"))

    assert isinstance(model, AutoPriceRadarModel)


def test_baseline_setting_loads_the_trained_model(
    tmp_path: Path, trained_baseline: BaselinePriceModel, sample_listings: list[CarListing]
) -> None:
    path = tmp_path / "baseline.joblib"
    trained_baseline.save(path)

    model = build_price_model(Settings(price_model="baseline", price_model_path=path))

    assert isinstance(model, BaselinePriceModel)
    assert model.estimate(sample_listings[0]).estimated_price > 0


def test_baseline_setting_without_trained_model_fails_with_instructions(tmp_path: Path) -> None:
    settings = Settings(price_model="baseline", price_model_path=tmp_path / "missing.joblib")

    with pytest.raises(PriceModelNotAvailableError, match="train_price_model.py"):
        build_price_model(settings)


class RecordingChatModel:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


def test_build_tools_wires_the_price_model_and_the_listings(
    tmp_path: Path, trained_baseline: BaselinePriceModel, sample_listings: list[CarListing]
) -> None:
    model_path = tmp_path / "baseline.joblib"
    trained_baseline.save(model_path)
    save_listings(sample_listings, split_path(tmp_path / "listings", "train"))
    settings = _index_settings(
        tmp_path, price_model_path=model_path, listings_dir=tmp_path / "listings", rag_min_score=0
    )
    first = sample_listings[0]

    tools = {tool.name: tool for tool in build_tools(settings)}
    estimate = json.loads(
        tools["estimate_price"].invoke(
            first.model_dump(include={"make", "model", "year", "mileage_km", "transmission"})
        )
    )
    similar = json.loads(
        tools["search_similar_listings"].invoke(
            {"make": first.make, "model": first.model, "year": first.year}
        )
    )

    docs = json.loads(tools["search_docs"].invoke({"query": "reporte de robo"}))

    assert set(tools) == {"estimate_price", "search_similar_listings", "search_docs"}
    assert estimate["currency"] == "USD"
    assert similar["total_matches"] >= 1
    assert docs["found"] is True
    assert docs["sources"][0]["document_id"] == "repuve-consulta"


def test_build_toolbox_passes_the_configured_limits_and_threshold(
    tmp_path: Path, trained_baseline: BaselinePriceModel, sample_listings: list[CarListing]
) -> None:
    model_path = tmp_path / "baseline.joblib"
    trained_baseline.save(model_path)
    save_listings(sample_listings, split_path(tmp_path / "listings", "train"))
    settings = _index_settings(
        tmp_path,
        price_model_path=model_path,
        listings_dir=tmp_path / "listings",
        similar_listings_limit=7,
        similar_listings_year_window=1,
        rag_min_score=0.3,
    )

    toolbox = build_toolbox(settings)

    assert isinstance(toolbox.price_model, BaselinePriceModel)
    assert len(toolbox.listings) == len(sample_listings)
    assert isinstance(toolbox.retriever, Retriever)
    assert (toolbox.similar_listings_limit, toolbox.similar_listings_year_window) == (7, 1)
    assert toolbox.docs_min_score == 0.3


def test_build_retriever_searches_the_configured_index(tmp_path: Path) -> None:
    settings = _index_settings(tmp_path)

    retriever = build_retriever(settings)

    assert isinstance(retriever, Retriever)
    assert retriever.search("reporte de robo")[0].section == "Qué revisar"


def test_build_tools_without_document_index_fails_with_instructions(
    tmp_path: Path, trained_baseline: BaselinePriceModel, sample_listings: list[CarListing]
) -> None:
    model_path = tmp_path / "baseline.joblib"
    trained_baseline.save(model_path)
    save_listings(sample_listings, split_path(tmp_path / "listings", "train"))
    settings = Settings(
        price_model_path=model_path,
        listings_dir=tmp_path / "listings",
        chroma_dir=tmp_path / "missing-chroma",
    )

    with pytest.raises(RetrieverNotAvailableError, match="build_index.py"):
        build_tools(settings)


def test_build_tools_without_listings_fails_with_instructions(
    tmp_path: Path, trained_baseline: BaselinePriceModel
) -> None:
    model_path = tmp_path / "baseline.joblib"
    trained_baseline.save(model_path)
    settings = Settings(price_model_path=model_path, listings_dir=tmp_path / "missing")

    with pytest.raises(ListingsNotAvailableError, match="download_data.py"):
        build_tools(settings)


@pytest.mark.parametrize(
    ("default_provider", "requested", "expected_model"),
    [
        pytest.param("nvidia_nim", None, "nvidia/fake", id="default-nvidia"),
        pytest.param("gemini", None, "gemini-fake", id="default-gemini"),
        pytest.param("nvidia_nim", "gemini", "gemini-fake", id="explicit-overrides-default"),
    ],
)
def test_build_chat_model_uses_default_provider_unless_one_is_given(
    monkeypatch: pytest.MonkeyPatch,
    default_provider: str,
    requested: str | None,
    expected_model: str,
) -> None:
    monkeypatch.setattr(nvidia_nim, "ChatNVIDIA", RecordingChatModel)
    monkeypatch.setattr(gemini, "ChatGoogleGenerativeAI", RecordingChatModel)
    settings = Settings(
        default_provider=default_provider,
        fallback_provider="none",
        nvidia_api_key="k",
        nvidia_model_id="nvidia/fake",
        google_api_key="k",
        gemini_model_id="gemini-fake",
    )

    model = build_chat_model(settings, requested)  # type: ignore[arg-type]

    assert model.kwargs["model"] == expected_model


@pytest.fixture
def agent_parts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Fake chat models and no tools; returns the providers whose model was built."""
    built: list[str] = []

    def fake_chat_model(settings: Settings, provider: str | None = None) -> FakeToolCallingModel:
        built.append(provider or settings.default_provider)
        return FakeToolCallingModel(responses=[])

    monkeypatch.setattr(wiring, "build_chat_model", fake_chat_model)
    monkeypatch.setattr(wiring, "build_tools", lambda settings: [])
    return built


def test_build_agent_tries_default_then_fallback(agent_parts: list[str]) -> None:
    agent = build_agent(Settings(default_provider="nvidia_nim", fallback_provider="gemini"))

    assert agent.providers == ["nvidia_nim", "gemini"]
    assert agent_parts == ["nvidia_nim", "gemini"]


def test_build_agent_with_fallback_none_uses_only_the_default(agent_parts: list[str]) -> None:
    agent = build_agent(Settings(default_provider="gemini", fallback_provider="none"))

    assert agent.providers == ["gemini"]


def test_build_agent_with_explicit_providers_has_no_fallback(agent_parts: list[str]) -> None:
    agent = build_agent(Settings(), providers=["gemini"])

    assert agent.providers == ["gemini"]
    assert agent_parts == ["gemini"]


def test_fallback_without_key_fails_at_startup_saying_how_to_turn_it_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gemini, "ChatGoogleGenerativeAI", RecordingChatModel)
    monkeypatch.setattr(wiring, "build_tools", lambda settings: [])
    settings = Settings(google_api_key="k", gemini_model_id="gemini-fake")

    with pytest.raises(ProviderNotConfiguredError, match="FALLBACK_PROVIDER=none"):
        build_agent(settings)


def test_retry_policy_comes_from_settings() -> None:
    policy = wiring.build_retry_policy(
        Settings(llm_max_attempts=4, llm_retry_initial_seconds=1.0, llm_retry_max_seconds=8.0)
    )

    assert (policy.max_attempts, policy.initial_wait_seconds, policy.max_wait_seconds) == (
        4,
        1.0,
        8.0,
    )


def test_build_agent_with_an_empty_provider_list_fails(agent_parts: list[str]) -> None:
    with pytest.raises(ValueError, match="at least one provider"):
        build_agent(Settings(), providers=[])
