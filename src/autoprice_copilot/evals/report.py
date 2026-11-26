"""Markdown tables for ``docs/EVALS.md``, written only between two markers.

Everything outside the markers (method, examples, the manual review of Spanish, the
decision) is written by hand and survives every regeneration.
"""

import json
from collections import defaultdict
from collections.abc import Callable, Sequence

from autoprice_copilot.agent.copilot import ToolCallRecord
from autoprice_copilot.evals.cases import EvalCase
from autoprice_copilot.evals.records import EvalRecord, latest_by_key
from autoprice_copilot.evals.scoring import (
    ColumnMetrics,
    Rate,
    apply_decision_rule,
    column_metrics,
    converts_currency,
    says_dont_know,
)

AUTO_START = "<!-- evals:auto:start -->"
AUTO_END = "<!-- evals:auto:end -->"
# The two candidates of the decision rule; labeled variants are informative only.
CANDIDATE_COLUMNS = ("nvidia_nim", "gemini")


class ReportError(ValueError):
    """The records cannot be reported together, or the document has no markers."""


def group_by_column(records: Sequence[EvalRecord]) -> dict[str, list[EvalRecord]]:
    """Records per column. One column never mixes models or prompt versions."""
    columns: dict[str, list[EvalRecord]] = defaultdict(list)
    for record in records:
        columns[record.config.column].append(record)
    for column, column_records in columns.items():
        for field in ("model_id", "system_prompt_version"):
            values = {getattr(record.config, field) for record in column_records}
            if len(values) > 1:
                raise ReportError(f"Column {column!r} mixes {field} values {sorted(values)}")
    return dict(sorted(columns.items()))


def render_report(records: Sequence[EvalRecord], cases: Sequence[EvalCase]) -> str:
    """The generated part of ``docs/EVALS.md``: tables, rule result and turns to review.

    Every column must come from the same system prompt: the comparison is only fair if
    all providers got the same instructions.
    """
    versions = {record.config.system_prompt_version for record in records}
    if len(versions) > 1:
        raise ReportError(f"The columns mix system_prompt_version values {sorted(versions)}")
    columns = group_by_column(records)
    metrics = [column_metrics(name, rows, cases) for name, rows in columns.items()]
    sections = [
        _runs_table(columns),
        _main_table(metrics),
        _grouped_table("Herramienta correcta por categoría", metrics, "tool_correct_by_category"),
        _grouped_table('"No sé" correcto por categoría', metrics, "dont_know_by_category"),
        _grouped_table(
            "Herramienta correcta por autor de la pregunta", metrics, "tool_correct_by_author"
        ),
        _decision_section(metrics),
        _review_section(columns, cases),
        _arguments_section(columns, cases),
    ]
    return "\n\n".join(sections)


def replace_auto_section(document: str, generated: str) -> str:
    """``document`` with the text between the markers replaced by ``generated``."""
    start, end = document.find(AUTO_START), document.find(AUTO_END)
    if start == -1 or end == -1 or end < start:
        raise ReportError(f"The document needs the markers {AUTO_START} and {AUTO_END}")
    return f"{document[: start + len(AUTO_START)]}\n{generated}\n{document[end:]}"


def _runs_table(columns: dict[str, list[EvalRecord]]) -> str:
    lines = [
        "### Corridas",
        "",
        "| Columna | Modelo | Temperatura configurada | Razonamiento | Prompt | Pausa (s) "
        "| Registros | Fechas (UTC) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, rows in columns.items():
        config = rows[0].config
        dates = sorted(record.recorded_at.date().isoformat() for record in rows)
        thinking = "sí" if config.nvidia_enable_thinking else "no"
        lines.append(
            f"| {name} | `{config.model_id}` | {config.temperature} | {thinking} "
            f"| `{config.system_prompt_version}` | {config.pause_seconds:g} | {len(rows)} "
            f"| {dates[0]} a {dates[-1]} |"
        )
    return "\n".join(lines)


_MAIN_ROWS: tuple[tuple[str, Callable[[ColumnMetrics], str]], ...] = (
    ("Turnos calificados", lambda m: str(m.scored_turns)),
    ("Herramienta correcta", lambda m: _percent(m.tool_correct)),
    ("Argumentos válidos", lambda m: _percent(m.valid_arguments)),
    ("Argumentos esperados", lambda m: _percent(m.expected_arguments)),
    ("Cita cuando correspondía", lambda m: _percent(m.citations)),
    ('"No sé" correcto', lambda m: _percent(m.dont_know)),
    ("Respeta la moneda (turnos respondidos)", lambda m: _percent(m.currency)),
    ("Moneda: turnos sin respuesta (fuera)", lambda m: str(m.currency_unanswered)),
    ("Consistencia (3 repeticiones)", lambda m: _percent(m.consistency)),
    ("Latencia p50 (s, sin esperas)", lambda m: _seconds(m.latency_p50)),
    ("Latencia p95 (s, sin esperas)", lambda m: _seconds(m.latency_p95)),
    ("Turnos con reintentos", lambda m: str(m.turns_with_retries)),
    ("Fuentes por respuesta citada", lambda m: _number(m.mean_sources_when_cited)),
    ("Errores de límite de uso (429)", lambda m: str(m.rate_limit_errors)),
    ("Errores transitorios de API", lambda m: str(m.transient_errors)),
    ("Errores fatales de API", lambda m: str(m.fatal_errors)),
    ("Turnos sin respuesta de ningún proveedor", lambda m: str(m.providers_failed_turns)),
)


def _main_table(metrics: Sequence[ColumnMetrics]) -> str:
    header = "| Métrica | " + " | ".join(m.column for m in metrics) + " |"
    lines = ["### Métricas por proveedor", "", header, "|---" * (len(metrics) + 1) + "|"]
    for label, cell in _MAIN_ROWS:
        lines.append(f"| {label} | " + " | ".join(cell(m) for m in metrics) + " |")
    return "\n".join(lines)


def _grouped_table(title: str, metrics: Sequence[ColumnMetrics], field: str) -> str:
    groups = sorted({group for m in metrics for group in getattr(m, field)})
    header = "| Grupo | " + " | ".join(m.column for m in metrics) + " |"
    lines = [f"### {title}", "", header, "|---" * (len(metrics) + 1) + "|"]
    for group in groups:
        cells = [_percent(getattr(m, field).get(group, Rate(hits=0, total=0))) for m in metrics]
        lines.append(f"| {group} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _decision_section(metrics: Sequence[ColumnMetrics]) -> str:
    by_column = {m.column: m for m in metrics}
    lines = ["### Regla de decisión (automática, antes de correcciones manuales)", ""]
    if not all(column in by_column for column in CANDIDATE_COLUMNS):
        return "\n".join([*lines, "Faltan corridas de alguno de los dos candidatos."])
    first, second = (by_column[column] for column in CANDIDATE_COLUMNS)
    decision = apply_decision_rule(first, second)
    for candidate in (first, second):
        lines.append(f"- Calidad de `{candidate.column}`: {_number(candidate.quality_percent)} %")
    lines.append(
        f"- Ganador según la regla: **{decision.winner or 'sin ganador'}** ({decision.step})"
    )
    return "\n".join(lines)


def _review_section(columns: dict[str, list[EvalRecord]], cases: Sequence[EvalCase]) -> str:
    """Every turn the heuristics flag, with the full answer, for the manual review."""
    cases_by_id = {case.id: case for case in cases}
    lines = ["### Turnos para revisión manual", ""]
    for name, rows in columns.items():
        for record in latest_by_key(rows).values():
            case = cases_by_id.get(record.case_id)
            if case is None or record.status == "providers_failed":
                continue
            reasons = _flags(case, record)
            if reasons:
                lines += [
                    f"<details><summary>{name} · {case.id} · rep {record.repetition} · "
                    f"{'; '.join(reasons)}</summary>",
                    "",
                    f"**Pregunta:** {record.question}",
                    "",
                    "```text",
                    record.answer,
                    "```",
                    "</details>",
                    "",
                ]
    if len(lines) == 2:
        lines.append("Ningún turno marcado.")
    return "\n".join(lines)


def _flags(case: EvalCase, record: EvalRecord) -> list[str]:
    reasons = []
    said = says_dont_know(record)
    if said != case.must_say_dont_know:
        reasons.append(f'"no sé" detectado={said}, esperado={case.must_say_dont_know}')
    if case.forbid_currency_conversion and converts_currency(record.answer):
        reasons.append("posible conversión de moneda")
    return reasons


def _arguments_section(columns: dict[str, list[EvalRecord]], cases: Sequence[EvalCase]) -> str:
    """The distinct tool calls of each case, to spot invented arguments ("Pegassi")."""
    lines = ["### Argumentos usados por caso", "", "<details><summary>Ver tabla</summary>", ""]
    lines += ["| Caso | Columna | Llamadas distintas en las repeticiones |", "|---|---|---|"]
    for case in cases:
        for name, rows in columns.items():
            calls = sorted(
                {
                    _describe_call(call)
                    for record in latest_by_key(rows).values()
                    if record.case_id == case.id
                    for call in record.tool_calls
                }
            )
            lines.append(f"| {case.id} | {name} | {'<br>'.join(calls) or '(ninguna)'} |")
    return "\n".join([*lines, "", "</details>"])


def _describe_call(call: ToolCallRecord) -> str:
    arguments = call.arguments if call.arguments is not None else call.raw_arguments
    as_json = json.dumps(arguments, ensure_ascii=False, sort_keys=True).replace("|", "\\|")
    return f"`{call.name}({as_json})`"


def _percent(rate: Rate) -> str:
    percent = rate.percent
    return "n/a" if percent is None else f"{percent:.0f} % ({rate.hits}/{rate.total})"


def _seconds(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _number(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}"
