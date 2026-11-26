"""What is stored for every evaluated turn, one JSON object per line.

The configuration fields are listed one by one on purpose, never copied from a
``Settings`` dump: the results go to git, and ``Settings`` holds the API keys.
"""

from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from autoprice_copilot.agent.copilot import AgentAnswer, ToolCallRecord
from autoprice_copilot.agent.graph import TurnStatus
from autoprice_copilot.agent.prompts import SYSTEM_PROMPT_VERSION
from autoprice_copilot.agent.resilience import ProviderAttempt
from autoprice_copilot.config import ProviderName, Settings

# (provider, label, model_id, system_prompt_version, case_id, repetition)
RecordKey = tuple[str, str, str, str, str, int]


class RunConfig(BaseModel):
    """The settings that can change an answer, recorded with every result."""

    model_config = ConfigDict(frozen=True)

    provider: ProviderName
    label: str = ""
    model_id: str
    temperature: float
    nvidia_enable_thinking: bool
    system_prompt_version: str
    rag_min_score: float
    rag_top_k: int
    pause_seconds: float = Field(ge=0.0)

    @property
    def column(self) -> str:
        """The report column: the provider, plus the label of a variant run."""
        return f"{self.provider}-{self.label}" if self.label else self.provider


def run_config(
    settings: Settings, provider: ProviderName, label: str, pause_seconds: float
) -> RunConfig:
    """Pick the recorded fields from ``settings``; keys and paths are never copied."""
    model_id = settings.nvidia_model_id if provider == "nvidia_nim" else settings.gemini_model_id
    return RunConfig(
        provider=provider,
        label=label,
        model_id=model_id or "",
        temperature=settings.llm_temperature,
        nvidia_enable_thinking=settings.nvidia_enable_thinking and provider == "nvidia_nim",
        system_prompt_version=SYSTEM_PROMPT_VERSION,
        rag_min_score=settings.rag_min_score,
        rag_top_k=settings.rag_top_k,
        pause_seconds=pause_seconds,
    )


class EvalRecord(BaseModel):
    """One scored turn of one case, in one repetition, with one configuration.

    ``setup_failed`` means a setup turn already failed, so the scored question never ran;
    the record then has status ``providers_failed`` and the setup turn's attempts.
    ``latency_seconds`` is the wall time of the scored turn, retry waits included.
    """

    model_config = ConfigDict(frozen=True)

    config: RunConfig
    case_id: str
    repetition: int = Field(ge=1)
    recorded_at: datetime
    question: str
    answer: str
    status: TurnStatus
    tool_calls: list[ToolCallRecord]
    source_ids: list[str]
    attempts: list[ProviderAttempt]
    latency_seconds: float = Field(ge=0.0)
    setup_failed: bool = False

    @property
    def key(self) -> RecordKey:
        config = self.config
        return (
            config.provider,
            config.label,
            config.model_id,
            config.system_prompt_version,
            self.case_id,
            self.repetition,
        )

    @property
    def waited_seconds(self) -> float:
        return sum(attempt.waited_seconds for attempt in self.attempts)


def record_from_answer(
    config: RunConfig,
    case_id: str,
    repetition: int,
    question: str,
    answer: AgentAnswer,
    latency_seconds: float,
    *,
    setup_failed: bool = False,
) -> EvalRecord:
    """An ``EvalRecord`` for ``answer``; the time is UTC, so runs on several days sort well."""
    return EvalRecord(
        config=config,
        case_id=case_id,
        repetition=repetition,
        recorded_at=datetime.now(UTC),
        question=question,
        answer=answer.answer,
        status=answer.status,
        tool_calls=answer.tool_calls,
        source_ids=[f"{source.document_id}:{source.chunk_index}" for source in answer.sources],
        attempts=answer.attempts,
        latency_seconds=latency_seconds,
        setup_failed=setup_failed,
    )


def append_record(path: Path, record: EvalRecord) -> None:
    """Add ``record`` as one line, right away: a run cut halfway keeps what it did."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(record.model_dump_json() + "\n")


def read_records(paths: Iterable[Path]) -> list[EvalRecord]:
    """Every record of the given JSONL files that exist, in file order."""
    records: list[EvalRecord] = []
    for path in paths:
        if not path.exists():
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        records += [EvalRecord.model_validate_json(line) for line in lines if line.strip()]
    return records


def latest_by_key(records: Iterable[EvalRecord]) -> dict[RecordKey, EvalRecord]:
    """The last record of each key: a resumed run's retry replaces the failed attempt."""
    latest: dict[RecordKey, EvalRecord] = {}
    for record in records:
        latest[record.key] = record
    return latest


def finished_keys(records: Iterable[EvalRecord]) -> set[RecordKey]:
    """Keys a resumed run skips: those whose last record did not end in a provider failure."""
    return {
        key for key, record in latest_by_key(records).items() if record.status != "providers_failed"
    }
