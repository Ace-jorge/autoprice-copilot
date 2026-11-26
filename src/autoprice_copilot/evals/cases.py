"""The evaluation cases in ``evals/preguntas.yaml``: what to ask and what is expected.

Cases are validated strictly (unknown fields, unknown tools and duplicate ids fail), so
a typo in the YAML fails in the tests, not halfway through a live run.
"""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_TOOL_NAME,
    SEARCH_DOCS_TOOL_NAME,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
)

Category = Literal[
    "precio",
    "comparacion",
    "mixta",
    "documentos",
    "cerca_umbral",
    "no_se",
    "faltan_datos",
    "fuera_de_dominio",
    "moneda",
    "memoria",
    "saludo",
]
Author = Literal["developer", "user"]
KNOWN_TOOLS = frozenset(
    {ESTIMATE_PRICE_TOOL_NAME, SEARCH_SIMILAR_LISTINGS_TOOL_NAME, SEARCH_DOCS_TOOL_NAME}
)


class EvalCasesError(ValueError):
    """The cases file is missing, malformed or has an invalid case."""


class EvalCase(BaseModel):
    """One question and what a correct answer looks like.

    ``accepted_tools``: any of these tool sets is correct (``[]`` = no tool).
    ``expected_arguments``: a subset the tool calls must match (see ``scoring``).
    ``must_say_dont_know`` has no default on purpose: every case must decide it.
    ``setup_turns`` are asked first in the same session and are not scored.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    category: Category
    author: Author
    setup_turns: list[str] = Field(default_factory=list)
    question: str = Field(min_length=1)
    accepted_tools: list[frozenset[str]] = Field(min_length=1)
    expected_arguments: dict[str, str | int] = Field(default_factory=dict)
    must_cite: bool = False
    must_say_dont_know: bool
    forbid_currency_conversion: bool = False
    notes: str = ""

    @field_validator("accepted_tools")
    @classmethod
    def _tools_exist(cls, tool_sets: list[frozenset[str]]) -> list[frozenset[str]]:
        unknown = set().union(*tool_sets) - KNOWN_TOOLS
        if unknown:
            raise ValueError(f"unknown tools {sorted(unknown)}; known: {sorted(KNOWN_TOOLS)}")
        return tool_sets


def load_cases(path: Path) -> list[EvalCase]:
    """Read and validate every case; fail naming the case that is wrong."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise EvalCasesError(f"Cannot read {path}: {error}") from error
    if not isinstance(raw, list):
        raise EvalCasesError(f"{path} must contain a list of cases")
    cases = [_parse_case(item, index) for index, item in enumerate(raw)]
    seen: set[str] = set()
    for case in cases:
        if case.id in seen:
            raise EvalCasesError(f"Duplicate case id {case.id!r} in {path}")
        seen.add(case.id)
    return cases


def _parse_case(item: object, index: int) -> EvalCase:
    case_id = item.get("id") if isinstance(item, dict) else None
    try:
        return EvalCase.model_validate(item)
    except ValidationError as error:
        raise EvalCasesError(f"Invalid case {case_id or f'#{index}'}: {error}") from error
