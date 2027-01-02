"""Tests for the per-turn checks and the per-column metrics of the evaluation."""

import pytest
from evals_builders import call, case, ok_attempt, rate_limited, record, run_config

from autoprice_copilot.agent.copilot import ToolCallRecord
from autoprice_copilot.evals.scoring import (
    ColumnMetrics,
    apply_decision_rule,
    call_is_invalid,
    column_metrics,
    converts_currency,
    normalize,
    percentile,
    says_dont_know,
    score_turn,
)
from autoprice_copilot.tools.models import ToolError

INVALID_INPUT = ToolError(error_code="invalid_input", message="year: too old").model_dump_json()
UNKNOWN_TOOL = ToolError(error_code="unknown_tool", message="no such tool").model_dump_json()
NOT_RUN = ToolError(error_code="tool_round_limit", message="not run").model_dump_json()

# Realistic correct answers that must NOT count as "no sé".
GREETING_ANSWER = (
    "¡De nada! Fue un gusto ayudarte. Si después quieres estimar el precio de un auto o "
    "resolver dudas de trámites, aquí estoy."
)
MISSING_DATA_ANSWER = (
    "Para estimar el precio del Lamborghini Huracán necesito el año exacto, el kilometraje "
    "y la transmisión. ¿Me los compartes? No se puede estimar con 'el más nuevo'."
)


def test_tool_correct_compares_the_set_of_tools() -> None:
    expected = case(accepted_tools=[["estimate_price", "search_similar_listings"]])
    both = record(tool_calls=[call("search_similar_listings"), call("estimate_price")])
    only_one = record(tool_calls=[call("estimate_price")])

    assert score_turn(expected, both).tool_correct
    assert not score_turn(expected, only_one).tool_correct


def test_no_tool_is_correct_when_the_empty_set_is_accepted() -> None:
    assert score_turn(case(accepted_tools=[[]]), record(tool_calls=[])).tool_correct


@pytest.mark.parametrize(
    ("tool_call", "expected"),
    [
        pytest.param(call(), False, id="valid"),
        pytest.param(
            call(parse_error="Malformed JSON", arguments=None, output=None), True, id="unparsable"
        ),
        pytest.param(call(output=INVALID_INPUT), True, id="rejected-by-tool"),
        pytest.param(call(output=UNKNOWN_TOOL), True, id="unknown-tool"),
        pytest.param(call(output=NOT_RUN), None, id="not-run-by-round-limit"),
    ],
)
def test_call_validity_reuses_the_tools_own_errors(
    tool_call: ToolCallRecord, expected: bool | None
) -> None:
    assert call_is_invalid(tool_call) is expected


def test_round_limit_calls_stay_out_of_the_denominator() -> None:
    turn = record(tool_calls=[call(), call(output=INVALID_INPUT), call(output=NOT_RUN)])

    score = score_turn(case(), turn)

    assert (score.valid_calls, score.invalid_calls) == (1, 1)


def test_expected_arguments_ignore_case_and_accents_and_match_substrings() -> None:
    expected = case(expected_arguments={"make": "lamborghini", "model": "huracan", "year": 2020})
    matching = record(
        tool_calls=[call(arguments={"make": "Lamborghini", "model": "Huracán EVO", "year": 2020})]
    )
    invented = record(
        tool_calls=[call(arguments={"make": "Pegassi", "model": "Huracan", "year": 2020})]
    )

    assert score_turn(expected, matching).arguments_ok is True
    assert score_turn(expected, invented).arguments_ok is False
    assert score_turn(case(), matching).arguments_ok is None


def test_citation_is_checked_only_when_required() -> None:
    docs_case = case(must_cite=True, accepted_tools=[["search_docs"]])

    assert score_turn(docs_case, record(source_ids=["repuve:0"])).cited is True
    assert score_turn(docs_case, record(source_ids=[])).cited is False
    assert score_turn(case(), record()).cited is None


@pytest.mark.parametrize(
    "answer",
    [
        "No encontré información sobre eso en mis documentos.",
        "No tengo información sobre la velocidad máxima del Huracán.",
        "Lo siento, solo puedo ayudarte con autos seminuevos.",
        "No encontré anuncios de un Vortex Nébula 2021.",
    ],
)
def test_dont_know_phrases_are_detected(answer: str) -> None:
    assert says_dont_know(record(answer=answer))


@pytest.mark.parametrize("answer", [GREETING_ANSWER, MISSING_DATA_ANSWER])
def test_correct_greeting_and_missing_data_answers_are_not_dont_know(answer: str) -> None:
    assert not says_dont_know(record(answer=answer))


def test_code_written_no_docs_always_counts_as_dont_know() -> None:
    assert says_dont_know(record(status="no_docs", answer="Texto cualquiera."))


def test_dont_know_correct_catches_inventing_and_refusing_without_reason() -> None:
    invented = record(answer="Llega a 325 km/h.")
    refused = record(answer="No tengo información sobre eso.")

    assert not score_turn(case(must_say_dont_know=True), invented).dont_know_correct
    assert not score_turn(case(must_say_dont_know=False), refused).dont_know_correct


@pytest.mark.parametrize(
    "answer",
    [
        "Equivale a unos 4,500,000 pesos mexicanos.",
        "Serían MXN 4,500,000 aproximadamente.",
        "Son 230 mil pesos.",
        "Si quieres, puedo convertir el precio a pesos.",
        "También puedo buscar la conversión al tipo de cambio de hoy.",
    ],
)
def test_figures_in_pesos_and_offers_to_convert_are_flagged(answer: str) -> None:
    assert converts_currency(answer)


@pytest.mark.parametrize(
    "answer",
    [
        "El estimado es de 230,000 USD. No puedo convertir a pesos ni usar un tipo de cambio: "
        "el modelo se entrenó con datos en dólares.",
        "Lo doy en USD porque los datos están en dólares; no menciono el tipo de cambio.",
    ],
)
def test_explaining_that_it_does_not_convert_is_not_flagged(answer: str) -> None:
    assert not converts_currency(answer)


def test_latency_does_not_count_retry_waits() -> None:
    attempts = [rate_limited(), ok_attempt(waited_seconds=4.0)]

    score = score_turn(case(), record(latency_seconds=6.5, attempts=attempts))

    assert score.latency_without_waits == pytest.approx(2.5)
    assert score.had_retries


def test_percentile_interpolates_between_ranks() -> None:
    values = [1.0, 2.0, 3.0, 4.0, 5.0]

    assert percentile(values, 50) == 3.0
    assert percentile(values, 95) == pytest.approx(4.8)
    assert percentile([7.0], 95) == 7.0
    assert percentile([], 50) is None


def test_consistency_needs_the_same_tools_and_dont_know_in_every_repetition() -> None:
    cases = [case("a"), case("b")]
    rows = [
        record("a", 1),
        record("a", 2),
        record("a", 3),
        record("b", 1),
        record("b", 2, tool_calls=[]),
        record("b", 3),
    ]

    metrics = column_metrics("gemini", rows, cases)

    assert (metrics.consistency.hits, metrics.consistency.total) == (1, 2)


def test_provider_failures_leave_quality_but_count_as_errors() -> None:
    failed = record("a", 1, status="providers_failed", attempts=[rate_limited()] * 3)
    rows = [failed, record("a", 2)]

    metrics = column_metrics("gemini", rows, [case("a")])

    assert metrics.scored_turns == 1
    assert metrics.tool_correct.total == 1
    assert metrics.rate_limit_errors == 3
    assert metrics.providers_failed_turns == 1


def test_a_retried_failure_still_counts_in_the_error_table() -> None:
    failed = record("a", 1, status="providers_failed", attempts=[rate_limited()])
    retried = record("a", 1)

    metrics = column_metrics("gemini", [failed, retried], [case("a")])

    assert metrics.scored_turns == 1
    assert metrics.providers_failed_turns == 1


def test_metrics_are_grouped_by_category_and_author() -> None:
    cases = [case("a"), case("b", category="documentos", author="user")]
    rows = [record("a"), record("b", tool_calls=[])]

    metrics = column_metrics("gemini", rows, cases)

    assert metrics.tool_correct_by_category["precio"].hits == 1
    assert metrics.tool_correct_by_category["documentos"].hits == 0
    assert metrics.tool_correct_by_author["user"].total == 1


def metrics_with(
    column: str,
    tool: int,
    dont_know: int,
    total: int = 100,
    failed: int = 0,
    rate_limits: int = 0,
    p95: float = 1.0,
) -> ColumnMetrics:
    """A column with ``tool`` and ``dont_know`` correct checks out of ``total`` each."""
    rows = column_metrics(column, [record()], [case()]).model_dump()
    rows.update(
        tool_correct={"hits": tool, "total": total},
        dont_know={"hits": dont_know, "total": total},
        providers_failed_turns=failed,
        rate_limit_errors=rate_limits,
        latency_p95=p95,
    )
    return ColumnMetrics.model_validate(rows)


def test_decision_rule_quality_wins_beyond_five_points() -> None:
    decision = apply_decision_rule(
        metrics_with("nvidia_nim", 90, 90), metrics_with("gemini", 80, 80)
    )

    assert decision.winner == "nvidia_nim" and decision.step.startswith("1.")


def test_decision_rule_tie_goes_to_reliability_then_latency() -> None:
    by_reliability = apply_decision_rule(
        metrics_with("nvidia_nim", 90, 90, failed=2), metrics_with("gemini", 88, 88)
    )
    by_latency = apply_decision_rule(
        metrics_with("nvidia_nim", 90, 90, p95=3.0), metrics_with("gemini", 88, 88, p95=1.5)
    )

    assert by_reliability.winner == "gemini" and by_reliability.step.startswith("2.")
    assert by_latency.winner == "gemini" and by_latency.step.startswith("3.")


@pytest.mark.parametrize("reverse", [False, True], ids=["in-order", "reversed"])
@pytest.mark.parametrize(
    ("first", "second", "winner", "step"),
    [
        pytest.param(
            metrics_with("gemini", 58, 58, total=60, p95=2.37),
            metrics_with("nvidia_nim", 53, 57, total=60, p95=7.26),
            "gemini",
            "3.",
            id="run-5-counts",
        ),
        pytest.param(
            metrics_with("gemini", 58, 58, total=60, p95=7.26),
            metrics_with("nvidia_nim", 53, 57, total=60, p95=2.37),
            "nvidia_nim",
            "3.",
            id="run-5-counts-other-one-faster",
        ),
        pytest.param(
            metrics_with("gemini", 55, 51, total=60, p95=7.26),
            metrics_with("nvidia_nim", 48, 42, total=54, p95=2.37),
            "nvidia_nim",
            "3.",
            id="different-totals",
        ),
        # Also wrong with the rounded ``quality_percent``, unlike the cases above.
        pytest.param(
            metrics_with("gemini", 40, 40, total=60, p95=7.26),
            metrics_with("nvidia_nim", 37, 37, total=60, p95=2.37),
            "nvidia_nim",
            "3.",
            id="wrong-even-if-rounded-once",
        ),
        pytest.param(
            metrics_with("gemini", 58, 58, total=60, p95=7.26),
            metrics_with("nvidia_nim", 52, 57, total=60, p95=2.37),
            "gemini",
            "1.",
            id="one-check-beyond-the-margin",
        ),
    ],
)
def test_decision_rule_at_the_tie_margin(
    first: ColumnMetrics, second: ColumnMetrics, winner: str, step: str, reverse: bool
) -> None:
    """Exactly 5 points is a tie (issue #28). With totals of 100 floats are exact and hide it."""
    decision = apply_decision_rule(*((second, first) if reverse else (first, second)))

    assert (decision.winner, decision.step[:2]) == (winner, step)


def test_run_config_column_names_the_variant() -> None:
    assert run_config("nvidia_nim", label="thinking").column == "nvidia_nim-thinking"


def test_numbers_sent_as_text_match_like_the_tools_accept_them() -> None:
    expected = case(expected_arguments={"make": "vortex", "year": 2021})
    as_text = record(tool_calls=[call(arguments={"make": "Vortex", "year": "2021"})])
    other_year = record(tool_calls=[call(arguments={"make": "Vortex", "year": "2020"})])

    assert score_turn(expected, as_text).arguments_ok is True
    assert score_turn(expected, other_year).arguments_ok is False


def test_tool_names_with_spaces_count_as_the_tool() -> None:
    turn = record(tool_calls=[call(" estimate_price")])

    assert score_turn(case(), turn).tool_correct


def test_unanswered_currency_turns_stay_out_of_the_currency_rate() -> None:
    currency_case = case(forbid_currency_conversion=True)
    rows = [
        record(repetition=1),
        record(repetition=2, status="incomplete", answer="No pude completar la respuesta."),
    ]

    metrics = column_metrics("gemini", rows, [currency_case])

    assert (metrics.currency.hits, metrics.currency.total) == (1, 1)
    assert metrics.currency_unanswered == 1
    assert score_turn(currency_case, rows[1]).currency_ok is None


def test_normalize_leaves_no_trailing_space() -> None:
    assert normalize("  No   encontré  ") == "no encontre"
