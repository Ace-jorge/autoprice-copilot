"""Tests for the generated part of docs/EVALS.md."""

import pytest
from evals_builders import case, record, run_config

from autoprice_copilot.evals.report import (
    AUTO_END,
    AUTO_START,
    ReportError,
    group_by_column,
    render_report,
    replace_auto_section,
)

DOCUMENT = f"# Evals\n\nTexto escrito a mano.\n\n{AUTO_START}\nviejo\n{AUTO_END}\n\n## Decisión\n"


def test_only_the_text_between_markers_is_replaced() -> None:
    updated = replace_auto_section(DOCUMENT, "nuevo")

    assert "viejo" not in updated
    assert f"{AUTO_START}\nnuevo\n{AUTO_END}" in updated
    assert updated.startswith("# Evals\n\nTexto escrito a mano.")
    assert updated.endswith("## Decisión\n")


def test_missing_markers_fail() -> None:
    with pytest.raises(ReportError, match="markers"):
        replace_auto_section("# Evals sin marcadores\n", "nuevo")


def test_a_column_never_mixes_prompt_versions() -> None:
    rows = [record("a"), record("b", config=run_config(system_prompt_version="prompt-v2"))]

    with pytest.raises(ReportError, match="system_prompt_version"):
        group_by_column(rows)


def test_a_column_never_mixes_model_ids() -> None:
    rows = [record("a"), record("b", config=run_config(model_id="another-model"))]

    with pytest.raises(ReportError, match="model_id"):
        group_by_column(rows)


def test_variants_get_their_own_column() -> None:
    rows = [record("a"), record("a", config=run_config("nvidia_nim", label="thinking"))]

    assert list(group_by_column(rows)) == ["gemini", "nvidia_nim-thinking"]


def test_report_has_every_section_and_flags_turns_for_review() -> None:
    cases = [case("a"), case("b", must_say_dont_know=True)]
    rows = [
        record("a"),
        record("b", answer="Llega a 325 km/h."),
        record("a", config=run_config("nvidia_nim")),
        record("b", config=run_config("nvidia_nim"), status="no_docs", answer="No encontré nada."),
    ]

    report = render_report(rows, cases)

    for title in (
        "### Corridas",
        "### Métricas por proveedor",
        "### Herramienta correcta por categoría",
        "### Regla de decisión",
        "### Turnos para revisión manual",
        "### Argumentos usados por caso",
    ):
        assert title in report
    assert "gemini · b · rep 1" in report and "Llega a 325 km/h." in report
    assert "nvidia_nim · b" not in report  # the code's "no sé" is correct: not flagged
    assert "Ganador según la regla: **nvidia_nim**" in report


def test_report_without_both_candidates_says_so() -> None:
    report = render_report([record("a")], [case("a")])

    assert "Faltan corridas" in report


def test_columns_never_compare_different_prompt_versions() -> None:
    rows = [
        record("a"),
        record("a", config=run_config("nvidia_nim", system_prompt_version="prompt-v2")),
    ]

    with pytest.raises(ReportError, match="system_prompt_version"):
        render_report(rows, [case("a")])
