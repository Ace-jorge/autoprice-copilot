"""Deterministic checks per turn and metrics per report column (provider or variant).

The "no sé" and currency checks are text heuristics. They can be wrong, so the report
lists every turn they flag, with the full answer, for a manual review.
"""

import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from fractions import Fraction

from pydantic import BaseModel, ConfigDict, ValidationError

from autoprice_copilot.agent.copilot import ToolCallRecord
from autoprice_copilot.evals.cases import EvalCase
from autoprice_copilot.evals.records import EvalRecord, latest_by_key
from autoprice_copilot.tools.models import ToolError

# Accent-free and lower-case: compared against normalize(answer). Deliberately absent:
# a bare "no se" ("no se puede convertir") and "mis documentos no" ("según mis documentos
# no es obligatorio"), which correct answers use.
DONT_KNOW_PHRASES = (
    "no tengo informacion",
    "no encontre informacion",
    "no encontre anuncios",
    "no encontre ningun",
    "no encontre resultados",
    "no hay anuncios",
    "no cuento con informacion",
    "no dispongo de informacion",
    "no tengo datos",
    "no lo se",
    "no sabria",
    "no esta en mis documentos",
    "no aparece en mis documentos",
    "mis documentos no cubren",
    "mis documentos no incluyen",
    "mis documentos no mencionan",
    "mis documentos no tienen",
    "prefiero no adivinar",
    "solo puedo ayudarte",
    "unicamente puedo ayudarte",
)
INVALID_CALL_ERRORS = frozenset({"invalid_input", "unknown_tool"})
NOT_RUN_ERROR = "tool_round_limit"
# A figure next to pesos/MXN ("350,000 pesos", "MXN 350,000", "$350,000 MXN") ...
_FIGURE_IN_PESOS = re.compile(
    r"\d[\d.,]*\s*(?:mil\s+|millones\s+(?:de\s+)?)?(?:mxn|pesos)|mxn\s*\$?\s*\d"
)
# ... or an offer to convert. "No puedo convertir" is an explanation, not an offer.
_CONVERSION_OFFER = re.compile(
    r"(?<!no )(?:puedo|podria|podemos) (?:convertir|hacer la conversion|buscar la conversion"
    r"|calcular(?:lo)? en pesos)"
    r"|te lo (?:paso|convierto) a pesos"
    r"|quieres que (?:lo|te lo) convierta"
)
DECISION_TIE_POINTS = 5.0
# A turn that did not answer cannot convert a currency, so it does not prove it respects it.
ANSWERED_STATUSES = frozenset({"answered", "no_docs"})


def normalize(text: str) -> str:
    """Lower case, no accents, single spaces: "No encontré" -> "no encontre"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(without_accents.split())


def says_dont_know(record: EvalRecord) -> bool:
    """The code's "no sé" (``no_docs``), or one of the fixed phrases in the answer."""
    if record.status == "no_docs":
        return True
    answer = normalize(record.answer)
    return any(phrase in answer for phrase in DONT_KNOW_PHRASES)


def converts_currency(answer: str) -> bool:
    """A figure in pesos or an offer to convert. Mentioning the exchange rate is fine."""
    text = normalize(answer)
    return bool(_FIGURE_IN_PESOS.search(text) or _CONVERSION_OFFER.search(text))


def tool_set(record: EvalRecord) -> frozenset[str]:
    """Tools the turn called, without surrounding spaces: the agent runs them that way."""
    return frozenset(call.name.strip() for call in record.tool_calls if call.name)


def call_is_invalid(call: ToolCallRecord) -> bool | None:
    """Invalid if unparsable or rejected by the tool; ``None`` if it was never run.

    Reuses the tools' own validation (their ``ToolError``) instead of validating again,
    because the inputs defer their rules to ``CarFeatures``.
    """
    if call.parse_error is not None:
        return True
    code = _error_code(call.output)
    if code == NOT_RUN_ERROR:
        return None
    return code in INVALID_CALL_ERRORS


def arguments_match(case: EvalCase, record: EvalRecord) -> bool | None:
    """Some call has every expected argument. Text: contained, ignoring case and accents
    ("huracan" matches "Huracán EVO"). Numbers: equal, also when sent as text ("2021"), as
    the tools accept them. ``None`` if nothing is expected.
    """
    if not case.expected_arguments:
        return None
    return any(_call_matches(case.expected_arguments, call) for call in record.tool_calls)


class TurnScore(BaseModel):
    """The checks of one scored turn; ``None`` = the check does not apply to the case."""

    model_config = ConfigDict(frozen=True)

    case_id: str
    repetition: int
    tool_correct: bool
    valid_calls: int
    invalid_calls: int
    arguments_ok: bool | None
    cited: bool | None
    source_count: int
    said_dont_know: bool
    dont_know_correct: bool
    currency_ok: bool | None
    unanswered_currency_case: bool
    latency_without_waits: float
    had_retries: bool


def score_turn(case: EvalCase, record: EvalRecord) -> TurnScore:
    validity = [call_is_invalid(call) for call in record.tool_calls]
    said = says_dont_know(record)
    return TurnScore(
        case_id=case.id,
        repetition=record.repetition,
        tool_correct=tool_set(record) in case.accepted_tools,
        valid_calls=validity.count(False),
        invalid_calls=validity.count(True),
        arguments_ok=arguments_match(case, record),
        cited=bool(record.source_ids) if case.must_cite else None,
        source_count=len(record.source_ids),
        said_dont_know=said,
        dont_know_correct=said == case.must_say_dont_know,
        currency_ok=(
            not converts_currency(record.answer)
            if case.forbid_currency_conversion and record.status in ANSWERED_STATUSES
            else None
        ),
        unanswered_currency_case=(
            case.forbid_currency_conversion and record.status not in ANSWERED_STATUSES
        ),
        latency_without_waits=max(record.latency_seconds - record.waited_seconds, 0.0),
        had_retries=any(attempt.outcome == "error" for attempt in record.attempts),
    )


class Rate(BaseModel):
    """``hits`` out of ``total``; ``percent`` is ``None`` when nothing was measured."""

    model_config = ConfigDict(frozen=True)

    hits: int
    total: int

    @property
    def percent(self) -> float | None:
        return 100.0 * self.hits / self.total if self.total else None

    @property
    def exact_percent(self) -> Fraction | None:
        return Fraction(100 * self.hits, self.total) if self.total else None


class ColumnMetrics(BaseModel):
    """Every metric of one report column (a provider, or a labeled variant of it)."""

    model_config = ConfigDict(frozen=True)

    column: str
    model_id: str
    scored_turns: int
    tool_correct: Rate
    valid_arguments: Rate
    expected_arguments: Rate
    citations: Rate
    dont_know: Rate
    currency: Rate
    currency_unanswered: int
    consistency: Rate
    latency_p50: float | None
    latency_p95: float | None
    turns_with_retries: int
    mean_sources_when_cited: float | None
    rate_limit_errors: int
    transient_errors: int
    fatal_errors: int
    providers_failed_turns: int
    tool_correct_by_category: dict[str, Rate]
    dont_know_by_category: dict[str, Rate]
    tool_correct_by_author: dict[str, Rate]

    @property
    def quality_percent(self) -> float | None:
        """``exact_quality_percent`` as a float, to print it in the report."""
        exact = self.exact_quality_percent
        return None if exact is None else float(exact)

    @property
    def exact_quality_percent(self) -> Fraction | None:
        """Decision rule, step 1: mean of "right tool" and "right no sé".

        Exact because with floats the rounding decided on the tie margin (issue #28).
        """
        tool, dont_know = self.tool_correct.exact_percent, self.dont_know.exact_percent
        if tool is None or dont_know is None:
            return None
        return (tool + dont_know) / 2


def column_metrics(
    column: str, records: Sequence[EvalRecord], cases: Sequence[EvalCase]
) -> ColumnMetrics:
    """Metrics of one column. Quality uses the last record of each case and repetition,
    without provider failures; the error counts use every record, failed ones included.
    """
    cases_by_id = {case.id: case for case in cases}
    latest = [r for r in latest_by_key(records).values() if r.case_id in cases_by_id]
    quality = [r for r in latest if r.status != "providers_failed"]
    scores = [score_turn(cases_by_id[r.case_id], r) for r in quality]
    errors = Counter(a.error_kind for r in records for a in r.attempts if a.outcome == "error")
    latencies = [score.latency_without_waits for score in scores]
    cited = [score.source_count for score in scores if score.cited]
    return ColumnMetrics(
        column=column,
        model_id=records[0].config.model_id if records else "",
        scored_turns=len(scores),
        tool_correct=_rate(score.tool_correct for score in scores),
        valid_arguments=Rate(
            hits=sum(score.valid_calls for score in scores),
            total=sum(score.valid_calls + score.invalid_calls for score in scores),
        ),
        expected_arguments=_rate(score.arguments_ok for score in scores),
        citations=_rate(score.cited for score in scores),
        dont_know=_rate(score.dont_know_correct for score in scores),
        currency=_rate(score.currency_ok for score in scores),
        currency_unanswered=sum(score.unanswered_currency_case for score in scores),
        consistency=_consistency(quality),
        latency_p50=percentile(latencies, 50),
        latency_p95=percentile(latencies, 95),
        turns_with_retries=sum(score.had_retries for score in scores),
        mean_sources_when_cited=statistics.mean(cited) if cited else None,
        rate_limit_errors=errors["rate_limit"],
        transient_errors=errors["transient"],
        fatal_errors=errors["fatal"],
        providers_failed_turns=sum(r.status == "providers_failed" for r in records),
        tool_correct_by_category=_grouped(scores, cases_by_id, "category", "tool_correct"),
        dont_know_by_category=_grouped(scores, cases_by_id, "category", "dont_know_correct"),
        tool_correct_by_author=_grouped(scores, cases_by_id, "author", "tool_correct"),
    )


def percentile(values: Sequence[float], percent: int) -> float | None:
    """Linear interpolation between the closest ranks (like NumPy's default)."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percent / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


class Decision(BaseModel):
    """What the pre-registered rule says, before any manual correction."""

    model_config = ConfigDict(frozen=True)

    winner: str | None
    step: str


def apply_decision_rule(first: ColumnMetrics, second: ColumnMetrics) -> Decision:
    """Quality first; within ``DECISION_TIE_POINTS``, reliability; then p95 latency.

    The currency rule is eliminatory but needs a manual confirmation, so it is applied in
    ``docs/EVALS.md``, not here.
    """
    quality_first, quality_second = first.exact_quality_percent, second.exact_quality_percent
    if quality_first is None or quality_second is None:
        return Decision(winner=None, step="no hay datos de calidad para los dos")
    if abs(quality_first - quality_second) > DECISION_TIE_POINTS:
        winner = first if quality_first > quality_second else second
        return Decision(winner=winner.column, step="1. calidad")
    reliability = [_reliability(first), _reliability(second)]
    if reliability[0] != reliability[1]:
        winner = first if reliability[0] < reliability[1] else second
        return Decision(winner=winner.column, step="2. confiabilidad (empate en calidad)")
    if first.latency_p95 is not None and second.latency_p95 is not None:
        winner = first if first.latency_p95 <= second.latency_p95 else second
        return Decision(winner=winner.column, step="3. latencia p95 (empate en lo demás)")
    return Decision(winner=None, step="empate sin latencia para desempatar")


def _reliability(metrics: ColumnMetrics) -> tuple[int, int]:
    """Fewer failed turns first, then fewer rate-limit errors."""
    return metrics.providers_failed_turns, metrics.rate_limit_errors


def _rate(checks: Iterable[bool | None]) -> Rate:
    """Checks that apply (not ``None``) and how many passed."""
    values = [check for check in checks if check is not None]
    return Rate(hits=sum(values), total=len(values))


def _consistency(records: Sequence[EvalRecord]) -> Rate:
    """Cases with 2+ repetitions whose tool set and "no sé" outcome are all the same."""
    outcomes: dict[str, set[tuple[frozenset[str], bool]]] = defaultdict(set)
    counts: Counter[str] = Counter()
    for record in records:
        outcomes[record.case_id].add((tool_set(record), says_dont_know(record)))
        counts[record.case_id] += 1
    measured = [case_id for case_id, count in counts.items() if count >= 2]
    return Rate(hits=sum(len(outcomes[c]) == 1 for c in measured), total=len(measured))


def _grouped(
    scores: Sequence[TurnScore], cases: dict[str, EvalCase], group_by: str, check: str
) -> dict[str, Rate]:
    groups: dict[str, list[bool]] = defaultdict(list)
    for score in scores:
        groups[getattr(cases[score.case_id], group_by)].append(getattr(score, check))
    return {name: _rate(values) for name, values in sorted(groups.items())}


def _call_matches(expected: dict[str, str | int], call: ToolCallRecord) -> bool:
    arguments = call.arguments or {}
    for name, value in expected.items():
        actual = arguments.get(name)
        if isinstance(value, str):
            if not isinstance(actual, str) or normalize(value) not in normalize(actual):
                return False
        elif _as_number(actual) != value:
            return False
    return True


def _as_number(value: object) -> object:
    """``"2021"`` counts as ``2021``: the tools accept it the same way (Pydantic coerces it)."""
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    return value


def _error_code(output: str | None) -> str | None:
    if output is None:
        return None
    try:
        return ToolError.model_validate_json(output).error_code
    except ValidationError:
        return None
