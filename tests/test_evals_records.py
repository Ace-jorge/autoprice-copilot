"""Tests for evaluation records: what is stored, resuming, and no secrets in git."""

from pathlib import Path

import pytest
from evals_builders import record, run_config
from fakes import SETTINGS_ENV_VARS, retrieved_chunk

from autoprice_copilot.agent.copilot import AgentAnswer
from autoprice_copilot.agent.prompts import SYSTEM_PROMPT_VERSION
from autoprice_copilot.config import Settings
from autoprice_copilot.evals import records
from autoprice_copilot.evals.records import (
    append_record,
    finished_keys,
    latest_by_key,
    read_records,
    record_from_answer,
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings in these tests come only from the arguments, never from the shell."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


NVIDIA_SECRET = "nvapi-test-secret-value"
GOOGLE_SECRET = "AIza-test-secret-value"


def secret_settings() -> Settings:
    return Settings(
        nvidia_api_key=NVIDIA_SECRET,
        nvidia_model_id="nvidia/fake-nemotron",
        google_api_key=GOOGLE_SECRET,
        gemini_model_id="gemini-fake",
        fallback_provider="none",
    )


def test_run_config_records_only_listed_fields() -> None:
    config = records.run_config(secret_settings(), "nvidia_nim", "", 10.0)

    assert config.model_id == "nvidia/fake-nemotron"
    assert config.system_prompt_version == SYSTEM_PROMPT_VERSION
    assert config.column == "nvidia_nim"


def test_run_config_records_the_model_id_of_any_provider() -> None:
    settings = Settings(openai_api_key="sk-test-secret", openai_model_id="gpt-fake")

    config = records.run_config(settings, "openai", "", 10.0)

    assert config.model_id == "gpt-fake"
    assert "sk-test-secret" not in config.model_dump_json()


def test_serialized_record_never_contains_api_keys() -> None:
    config = records.run_config(secret_settings(), "gemini", "", 10.0)
    answer = AgentAnswer(answer="Hola.", status="answered", tool_calls=[], rounds=0)

    line = record_from_answer(config, "saludo", 1, "Hola", answer, 1.0).model_dump_json()

    assert NVIDIA_SECRET not in line and GOOGLE_SECRET not in line
    assert "api_key" not in line


def test_thinking_is_only_recorded_for_nvidia() -> None:
    settings = secret_settings().model_copy(update={"nvidia_enable_thinking": True})

    assert records.run_config(settings, "nvidia_nim", "thinking", 10.0).nvidia_enable_thinking
    assert not records.run_config(settings, "gemini", "", 10.0).nvidia_enable_thinking
    assert records.run_config(settings, "nvidia_nim", "thinking", 10.0).column == (
        "nvidia_nim-thinking"
    )


def test_record_keeps_source_ids_and_status() -> None:
    answer = AgentAnswer(
        answer="Revisa el REPUVE.",
        status="answered",
        tool_calls=[],
        sources=[retrieved_chunk(0.9)],
        rounds=1,
    )

    result = record_from_answer(run_config(), "docs", 2, "¿REPUVE?", answer, 3.0)

    assert result.source_ids == [f"repuve-consulta:{retrieved_chunk(0.9).chunk_index}"]
    assert result.repetition == 2 and result.latency_seconds == 3.0


def test_records_round_trip_through_jsonl(tmp_path: Path) -> None:
    path = tmp_path / "results" / "gemini.jsonl"
    first, second = record("a"), record("b")

    append_record(path, first)
    append_record(path, second)

    assert read_records([path, tmp_path / "missing.jsonl"]) == [first, second]


def test_resume_skips_finished_but_retries_provider_failures() -> None:
    failed = record("a", status="providers_failed")
    done = record("b")

    assert finished_keys([failed, done]) == {done.key}


def test_a_later_success_replaces_the_failed_record() -> None:
    failed = record("a", status="providers_failed")
    retried = record("a", answer="Ya funcionó.")

    assert finished_keys([failed, retried]) == {retried.key}
    assert latest_by_key([failed, retried])[retried.key].answer == "Ya funcionó."


def test_model_id_is_part_of_the_key() -> None:
    old = record("a", config=run_config(model_id="model-a"))
    new = record("a", config=run_config(model_id="model-b"))

    assert old.key != new.key
    assert len(finished_keys([old, new])) == 2
