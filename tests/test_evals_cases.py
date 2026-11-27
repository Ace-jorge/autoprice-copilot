"""Tests for loading the evaluation cases, including the real evals/preguntas.yaml."""

from pathlib import Path

import pytest

from autoprice_copilot.evals.cases import KNOWN_TOOLS, EvalCasesError, load_cases

REAL_CASES = Path(__file__).parent.parent / "evals" / "preguntas.yaml"
VALID_CASE = """\
- id: precio-uno
  category: precio
  author: developer
  question: "¿Cuánto vale?"
  accepted_tools: [[estimate_price]]
  must_say_dont_know: false
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "cases.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_real_cases_file_is_valid_and_within_the_spec_range() -> None:
    cases = load_cases(REAL_CASES)

    assert 15 <= len(cases) <= 20
    assert sum(case.author == "user" for case in cases) >= 5
    assert set().union(*(tool_set for case in cases for tool_set in case.accepted_tools)) <= (
        KNOWN_TOOLS
    )


def test_real_cases_mark_dont_know_where_the_decision_requires_it() -> None:
    cases = load_cases(REAL_CASES)

    for case in cases:
        if case.category in {"cerca_umbral", "no_se", "fuera_de_dominio"}:
            assert case.must_say_dont_know, case.id
    assert any(case.forbid_currency_conversion for case in cases)
    assert any(case.setup_turns for case in cases)


def test_valid_case_loads_with_defaults(tmp_path: Path) -> None:
    [case] = load_cases(write(tmp_path, VALID_CASE))

    assert case.accepted_tools == [frozenset({"estimate_price"})]
    assert case.setup_turns == [] and case.expected_arguments == {}
    assert case.must_cite is False and case.forbid_currency_conversion is False


def test_no_tool_is_written_as_an_empty_list(tmp_path: Path) -> None:
    text = VALID_CASE.replace("[[estimate_price]]", "[[], [search_docs]]")

    [case] = load_cases(write(tmp_path, text))

    assert case.accepted_tools == [frozenset(), frozenset({"search_docs"})]


def test_unknown_field_fails_naming_the_case(tmp_path: Path) -> None:
    with pytest.raises(EvalCasesError, match="precio-uno"):
        load_cases(write(tmp_path, VALID_CASE + "  must_sight: true\n"))


def test_must_say_dont_know_is_required(tmp_path: Path) -> None:
    text = VALID_CASE.replace("  must_say_dont_know: false\n", "")

    with pytest.raises(EvalCasesError, match="must_say_dont_know"):
        load_cases(write(tmp_path, text))


def test_unknown_tool_fails(tmp_path: Path) -> None:
    with pytest.raises(EvalCasesError, match="get_weather"):
        load_cases(write(tmp_path, VALID_CASE.replace("estimate_price", "get_weather")))


def test_duplicate_ids_fail(tmp_path: Path) -> None:
    with pytest.raises(EvalCasesError, match="Duplicate"):
        load_cases(write(tmp_path, VALID_CASE + VALID_CASE))


def test_file_that_is_not_a_list_fails(tmp_path: Path) -> None:
    with pytest.raises(EvalCasesError, match="list of cases"):
        load_cases(write(tmp_path, "id: suelto\n"))
