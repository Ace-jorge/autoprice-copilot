"""Tests for the Streamlit demo with ``AppTest`` (no browser, no server, no real agent)."""

import json
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import streamlit as st
from fakes import (
    SETTINGS_ENV_VARS,
    FakePriceModel,
    FakeRetriever,
    FakeToolCallingModel,
    build_test_agent,
    tool_call_message,
)
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool
from streamlit.testing.v1 import AppTest

from autoprice_copilot import wiring
from autoprice_copilot.agent.copilot import CopilotAgent
from autoprice_copilot.agent.prompts import PROVIDERS_FAILED_ANSWER
from autoprice_copilot.config import Settings
from autoprice_copilot.schema import CarListing
from autoprice_copilot.tools.langchain_tools import build_langchain_tools
from autoprice_copilot.tools.models import ESTIMATE_PRICE_TOOL_NAME as ESTIMATE
from autoprice_copilot.tools.toolbox import Toolbox

APP_PATH = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
# The first script run imports Streamlit, pandas and altair: slow on a cold CI runner.
TIMEOUT_SECONDS = 120
CAMRY: dict[str, Any] = {
    "make": "Toyota",
    "model": "Camry",
    "year": 2018,
    "mileage_km": 80_000,
    "transmission": "automatic",
}


@pytest.fixture
def tools(sample_listings: list[CarListing]) -> list[BaseTool]:
    return build_langchain_tools(
        Toolbox(
            price_model=FakePriceModel(),
            listings=sample_listings,
            similar_listings_limit=3,
            similar_listings_year_window=2,
            retriever=FakeRetriever([]),
            docs_min_score=0.8,
        )
    )


@pytest.fixture(autouse=True)
def isolated_app(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The shell cannot change ``Settings()``, and no agent survives from another test.

    The app copies secrets into ``os.environ`` itself, outside ``monkeypatch``; test secrets
    use only names in ``SETTINGS_ENV_VARS``, so removing those afterwards undoes them all.
    ``AppTest`` puts the real ``st.secrets`` back after each run.
    """
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    st.cache_resource.clear()
    yield
    for name in SETTINGS_ENV_VARS:
        os.environ.pop(name, None)


def serve(monkeypatch: pytest.MonkeyPatch, agent: CopilotAgent) -> list[Settings]:
    """Make the app's ``wiring.build_agent`` return ``agent``; returns the settings it got."""
    received: list[Settings] = []

    def fake_build_agent(settings: Settings) -> CopilotAgent:
        received.append(settings)
        return agent

    monkeypatch.setattr(wiring, "build_agent", fake_build_agent)
    return received


def start_app(secrets: dict[str, Any] | None = None) -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=TIMEOUT_SECONDS)
    for name, value in (secrets or {}).items():
        assert name in SETTINGS_ENV_VARS, f"{name} would leak into other tests"
        app.secrets[name] = value
    app.run()
    assert not app.exception, app.exception
    return app


def ask(app: AppTest, question: str) -> AppTest:
    app.chat_input[0].set_value(question).run()
    assert not app.exception, app.exception
    return app


def chat_texts(app: AppTest) -> list[str]:
    return [message.markdown[0].value for message in app.chat_message]


def test_question_shows_the_answer_and_its_details(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    model = FakeToolCallingModel(
        responses=[tool_call_message((ESTIMATE, CAMRY)), AIMessage("Vale unos $20,000 USD.")]
    )
    received = serve(monkeypatch, build_test_agent(tools, ("gemini", model)))

    app = ask(start_app(), "¿Cuánto vale un Camry 2018?")

    assert len(received) == 1
    assert chat_texts(app) == ["¿Cuánto vale un Camry 2018?", r"Vale unos \$20,000 USD."]
    [details] = app.expander
    assert details.label == "Detalles"
    shown = " ".join(item.value for item in details.markdown)
    assert "gemini" in shown and "answered" in shown and ESTIMATE in shown
    assert [item.value for item in details.json] == [json.dumps(CAMRY)]


def test_follow_up_question_uses_the_same_session(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Hola."), AIMessage("Sigo aquí.")])
    serve(monkeypatch, build_test_agent(tools, ("gemini", model)))
    app = start_app()

    ask(ask(app, "Hola"), "¿Sigues ahí?")

    humans = [m.text for m in model.calls[1] if isinstance(m, HumanMessage)]
    assert humans == ["Hola", "¿Sigues ahí?"]
    assert chat_texts(app) == ["Hola", "Hola.", "¿Sigues ahí?", "Sigo aquí."]


def test_new_conversation_button_starts_a_new_session(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    model = FakeToolCallingModel(responses=[AIMessage("Hola."), AIMessage("Hola de nuevo.")])
    serve(monkeypatch, build_test_agent(tools, ("gemini", model)))
    app = ask(start_app(), "Hola")
    first_session = app.session_state.session_id

    app.sidebar.button[0].click().run()
    ask(app, "Otra vez")

    assert app.session_state.session_id != first_session
    humans = [m.text for m in model.calls[1] if isinstance(m, HumanMessage)]
    assert humans == ["Otra vez"]
    assert chat_texts(app) == ["Otra vez", "Hola de nuevo."]


def test_failed_providers_turn_renders_without_a_provider(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    model = FakeToolCallingModel(responses=[TypeError("secret internal detail")])
    serve(monkeypatch, build_test_agent(tools, ("gemini", model)))

    app = ask(start_app(), "Hola")

    assert chat_texts(app)[-1] == PROVIDERS_FAILED_ANSWER
    shown = " ".join(item.value for item in app.expander[0].markdown)
    assert "ninguno" in shown and "providers_failed" in shown
    assert "secret internal detail" not in shown


def test_invalid_tool_call_renders_without_name_or_arguments(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    broken = AIMessage(
        content="",
        invalid_tool_calls=[
            {
                "type": "invalid_tool_call",
                "name": None,
                "args": "{",
                "id": "bad-1",
                "error": "Malformed JSON",
            }
        ],
    )
    model = FakeToolCallingModel(responses=[broken, AIMessage("Dime el año del auto.")])
    serve(monkeypatch, build_test_agent(tools, ("gemini", model)))

    app = ask(start_app(), "¿Cuánto vale mi auto?")

    shown = " ".join(item.value for item in app.expander[0].markdown)
    assert "sin nombre" in shown and "Argumentos no válidos" in shown
    assert "Malformed JSON" not in shown


def test_startup_error_is_shown_with_its_message(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_build_agent(settings: Settings) -> CopilotAgent:
        raise RuntimeError("There is no document index. Run scripts/build_index.py.")

    monkeypatch.setattr(wiring, "build_agent", failing_build_agent)

    app = AppTest.from_file(str(APP_PATH), default_timeout=TIMEOUT_SECONDS)
    app.run()

    [error] = app.exception
    assert "scripts/build_index.py" in error.message


def quiet_agent(tools: list[BaseTool]) -> CopilotAgent:
    return build_test_agent(tools, ("gemini", FakeToolCallingModel(responses=[])))


def test_root_level_secrets_reach_the_settings_and_overwrite_the_environment(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    received = serve(monkeypatch, quiet_agent(tools))
    monkeypatch.setenv("RAG_TOP_K", "2")

    start_app(secrets={"FALLBACK_PROVIDER": "none", "DEMO_QUESTION_LIMIT": 3, "RAG_TOP_K": "9"})

    [settings] = received
    assert settings.fallback_provider == "none"
    assert settings.demo_question_limit == 3
    assert settings.rag_top_k == 9  # Streamlit's rule: a secret overwrites the variable


def test_without_secrets_the_settings_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    received = serve(monkeypatch, quiet_agent(tools))
    monkeypatch.setenv("RAG_TOP_K", "2")

    start_app()

    [settings] = received
    assert settings.rag_top_k == 2
    assert settings.demo_question_limit is None
    assert settings.demo_build_missing_data is False


def test_question_limit_disables_the_input_even_in_a_new_conversation(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    monkeypatch.setenv("DEMO_QUESTION_LIMIT", "2")
    model = FakeToolCallingModel(responses=[AIMessage("Uno."), AIMessage("Dos.")])
    serve(monkeypatch, build_test_agent(tools, ("gemini", model)))
    app = start_app()
    assert not app.chat_input[0].disabled
    assert not app.info

    ask(ask(app, "Primera"), "Segunda")

    assert app.chat_input[0].disabled
    assert "límite de 2 preguntas" in app.info[0].value
    app.sidebar.button[0].click().run()
    assert app.chat_input[0].disabled
    assert len(model.calls) == 2


def test_there_is_no_question_limit_by_default(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool]
) -> None:
    responses = [AIMessage(f"Respuesta {number}.") for number in range(12)]
    model = FakeToolCallingModel(responses=responses)
    serve(monkeypatch, build_test_agent(tools, ("gemini", model)))
    app = start_app()

    for number in range(12):
        ask(app, f"Pregunta {number}")

    assert not app.chat_input[0].disabled
    assert not app.info
    assert len(model.calls) == 12


@pytest.fixture
def script_runs(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Records the data scripts the app runs, instead of running them."""
    runs: list[str] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert kwargs == {"check": True, "cwd": APP_PATH.parents[1]}
        runs.append(command[-1])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    return runs


def point_data_to(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    monkeypatch.setenv("LISTINGS_DIR", str(root / "listings"))
    monkeypatch.setenv("PRICE_MODEL_PATH", str(root / "models" / "model.joblib"))
    monkeypatch.setenv("CHROMA_DIR", str(root / "chroma"))


def test_missing_data_is_built_with_the_scripts_in_order(
    monkeypatch: pytest.MonkeyPatch,
    tools: list[BaseTool],
    tmp_path: Path,
    script_runs: list[str],
) -> None:
    point_data_to(monkeypatch, tmp_path)
    received = serve(monkeypatch, quiet_agent(tools))

    start_app(secrets={"DEMO_BUILD_MISSING_DATA": True})  # a TOML boolean, not a string

    assert script_runs == [
        "scripts/download_data.py",
        "scripts/train_price_model.py",
        "scripts/build_index.py",
    ]
    [settings] = received
    assert settings.demo_build_missing_data is True


def test_data_already_on_disk_is_not_rebuilt(
    monkeypatch: pytest.MonkeyPatch,
    tools: list[BaseTool],
    tmp_path: Path,
    script_runs: list[str],
) -> None:
    point_data_to(monkeypatch, tmp_path)
    for path in ("listings/train.parquet", "models/model.joblib", "chroma/chroma.sqlite3"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).touch()
    monkeypatch.setenv("DEMO_BUILD_MISSING_DATA", "true")
    serve(monkeypatch, quiet_agent(tools))

    start_app()

    assert script_runs == []


def test_missing_data_is_not_built_unless_enabled(
    monkeypatch: pytest.MonkeyPatch,
    tools: list[BaseTool],
    tmp_path: Path,
    script_runs: list[str],
) -> None:
    point_data_to(monkeypatch, tmp_path)
    serve(monkeypatch, quiet_agent(tools))

    start_app()

    assert script_runs == []


def fail_once_at(monkeypatch: pytest.MonkeyPatch, failing_script: str) -> list[str]:
    """Like ``script_runs``, but ``failing_script`` fails the first time it runs."""
    runs: list[str] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        script = command[-1]
        runs.append(script)
        if script == failing_script and runs.count(script) == 1:
            raise subprocess.CalledProcessError(1, command, stderr="secret traceback")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    return runs


def test_failed_build_shows_a_spanish_error_and_does_not_build_the_agent(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool], tmp_path: Path
) -> None:
    point_data_to(monkeypatch, tmp_path)
    monkeypatch.setenv("DEMO_BUILD_MISSING_DATA", "true")
    runs = fail_once_at(monkeypatch, "scripts/train_price_model.py")
    received = serve(monkeypatch, quiet_agent(tools))

    app = start_app()

    assert runs == ["scripts/download_data.py", "scripts/train_price_model.py"]
    assert received == []
    [error] = app.error
    assert "scripts/train_price_model.py" in error.value
    assert "secret traceback" not in error.value
    assert not app.chat_input


def test_failed_build_is_tried_again_on_the_next_load(
    monkeypatch: pytest.MonkeyPatch, tools: list[BaseTool], tmp_path: Path
) -> None:
    point_data_to(monkeypatch, tmp_path)
    monkeypatch.setenv("DEMO_BUILD_MISSING_DATA", "true")
    runs = fail_once_at(monkeypatch, "scripts/download_data.py")
    received = serve(monkeypatch, quiet_agent(tools))
    app = start_app()
    assert app.error

    app.run()

    assert runs == [
        "scripts/download_data.py",
        "scripts/download_data.py",
        "scripts/train_price_model.py",
        "scripts/build_index.py",
    ]
    assert len(received) == 1
    assert not app.error
