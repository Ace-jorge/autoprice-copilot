# Issue #28 — Plan

**Issue:** [#28](https://github.com/Ace-jorge/autoprice-copilot/issues/28) "apply_decision_rule compares float percentages at the tie margin, so exactly 5.0 points counts as a step-1 win". Track: maintenance (`00-triage.md`). Branch: `fix/issue-28-exact-tie-margin`.

## Cause

`ColumnMetrics.quality_percent` averages two percentages that are already rounded to a float, and `apply_decision_rule` subtracts two of those averages and asks if the result is `> 5.0`. On the exact margin, the rounding of the previous steps decides.

I reproduced it offline on `main` (`369d149`), with totals of 60 per check:

| Counts (tool, "I don't know") | p95 | Written rule | `main` |
|---|---|---|---|
| Gemini 58, 58 · NVIDIA 53, 57 (run 5, corrected) | Gemini faster | Gemini, step 3 | Gemini, **step 1** |
| The same | NVIDIA faster | NVIDIA, step 3 | **Gemini, step 1** |

The order of the arguments does not change the results. Of the 298,500 combinations of counts with a gap of exactly 5 points and totals of 60, `main` gets 50,890 wrong (17 %, as in the triage). It also happens with different totals: 60 against 57 (15 %) and 60 against 54 (16 %).

## Fix

**`src/autoprice_copilot/evals/scoring.py`**, the only file that changes in `src/`:

1. `Rate.exact_percent`, new: `Fraction(100 * hits, total)`, or `None` without a total. `Fraction` is in the standard library.
2. `ColumnMetrics.exact_quality_percent`, new: the average of the two exact percentages. This is now the only place with the formula.
3. `ColumnMetrics.quality_percent` stays a `float` for the report, and is `float(exact_quality_percent)`.
4. `apply_decision_rule` compares `exact_quality_percent`. The comparison, the margin, the steps and their texts stay as they are. `DECISION_TIE_POINTS = 5.0` does not need to change: Python compares a `Fraction` with a `float` exactly, and 5.0 is exact.

**`docs/EVALS.md`**, run 5, section (d): only the sentence that says what `apply_decision_rule` "would" answer. Proposed text:

> The tie was applied by hand to the exact counts; at that time `apply_decision_rule` would have called it a step-1 win, because the floating-point difference of the two percentages is 5.000000000000014, not 5.0. Since [#28](https://github.com/Ace-jorge/autoprice-copilot/issues/28) was fixed, it compares the exact counts and also gives a tie.

### Discarded alternatives

- **A tolerance** (`> 5.0 + 1e-9`): one line less, but one more number to justify, and the triage prefers exact values.
- **`quality_percent` as a `Fraction`, without a second property:** it is shorter, but the report formats it with `:.1f`, and `Fraction` supports that only since Python 3.12. On 3.11, which the project supports, it raises `TypeError` (checked).
- **Comparing added hits:** wrong when the totals differ (constraint 2).

## Regression test

In `tests/test_evals_scoring.py`. The helper `metrics_with` gets a `total: int = 100` parameter, so the existing tests do not change. One parametrized test, run with both orders of the arguments:

| Case | Expected | On `main` |
|---|---|---|
| Run 5: 58, 58 against 53, 57 of 60; Gemini faster | Gemini, step 3 | Fails |
| The same, NVIDIA faster | NVIDIA, step 3 | Fails (wrong winner) |
| Different totals, exactly 5 points: 55, 51 of 60 against 48, 42 of 54; the second one faster | The second one, step 3 | Fails |
| One check more than the margin: 58, 58 against 52, 57 of 60; the second one faster | The first one, step 1 | Passes |

The triage asked for a case with different totals that passes before and after. I propose one on the exact margin instead, because it also fails before the fix. It protects constraint 2 as well: the added hits differ by 16, which would not be a tie.

**Already tried with a prototype outside the repo:** the first three cases fail on `main` and pass with the fix, in both orders; the fourth passes on both. The existing tests of scoring and report pass. None of the 298,500 combinations is wrong any more, nor any of the combinations with totals of 60 against 40, 50, 54, 57, 58 and 59.

**Checks for constraint 4:** the generated part of `docs/EVALS.md` is identical with the prototype, and the five runs keep their winner and step (gaps from 5.8 to 11.7 points). In the implementation I will run `uv run python scripts/run_evals.py --report` and confirm that `git diff` shows only the corrected sentence.

## Risks

- **The displayed quality could change in its last decimal**, because it is now rounded once and not three times. It does not in any of the 77,530 combinations with equal totals from 1 to 60. With different totals inside one provider I did not check, but it cannot happen today: both checks apply to every scored turn.
- **Python 3.11 and 3.12 differ with `Fraction`.** The local environment is 3.12; the CI runs both.

## Out of scope

- Changing the margin, the steps or the metrics of the rule; applying the manual corrections automatically.
- `docs/explicaciones/fase-11.md`, which tells the same story in the past tense ("lo habría contado"): it is still true as history.
- New evaluations or OpenAI as a candidate (#40), and #7, #16, #26, #37 and #43.
