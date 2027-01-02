# Issue #28 — Implementation

**Branch:** `fix/issue-28-exact-tie-margin`. **Decision applied:** `03-decision.md` (APPROVED), its seven instructions.

## What I did

- **`src/autoprice_copilot/evals/scoring.py`**, the only file that changes in `src/`:
  - `Rate.exact_percent` and `ColumnMetrics.exact_quality_percent`, new, with `Fraction`. The docstring of the second one says why it exists.
  - `quality_percent` is now that exact value as a `float`, and only the report uses it.
  - `apply_decision_rule` compares the exact values. `DECISION_TIE_POINTS`, the steps and their texts do not change.
- **`tests/test_evals_scoring.py`**: `test_decision_rule_at_the_tie_margin`, five cases in both orders of the arguments. Each one checks the winner and the step. The helper `metrics_with` has a new `total` parameter, 100 by default, so the existing tests do not change.
- **`docs/EVALS.md`**, run 5 (d): only the sentence about `apply_decision_rule`.

## What changed compared to the plan

**One more test case:** 40, 40 against 37, 37 of 60. With the three margin cases of the plan, I changed the rule by hand to compare `quality_percent` again, and **all the tests passed**. That value is now rounded only once, and in those cases the subtraction gives exactly 5.0. But it is still wrong in others: 80 against 74 of 120 gives 5.000000000000007. The new case fails on `main` and also with that mistake.

It also shows that the exact value is needed in the comparison: rounding fewer times is not enough.

## How to run it

```powershell
cd <path-to-repo>
uv sync
uv run pytest tests/test_evals_scoring.py -k tie_margin -v
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports

# Rebuilds the generated tables from the saved results, without calling any LLM
uv run python scripts/run_evals.py --report
git diff docs/EVALS.md
```

## Test results

### Regression test before the fix (`scoring.py` of `main`)

```text
E   AssertionError: assert ('gemini', '1.') == ('gemini', '3.')
E   AssertionError: assert ('gemini', '1.') == ('gemini', '3.')
E   AssertionError: assert ('gemini', '1.') == ('nvidia_nim', '3.')   (six times)
FAILED ...::test_decision_rule_at_the_tie_margin[run-5-counts-in-order]
FAILED ...::test_decision_rule_at_the_tie_margin[run-5-counts-reversed]
FAILED ...::test_decision_rule_at_the_tie_margin[run-5-counts-other-one-faster-in-order]
FAILED ...::test_decision_rule_at_the_tie_margin[run-5-counts-other-one-faster-reversed]
FAILED ...::test_decision_rule_at_the_tie_margin[different-totals-in-order]
FAILED ...::test_decision_rule_at_the_tie_margin[different-totals-reversed]
FAILED ...::test_decision_rule_at_the_tie_margin[wrong-even-if-rounded-once-in-order]
FAILED ...::test_decision_rule_at_the_tie_margin[wrong-even-if-rounded-once-reversed]
8 failed, 2 passed, 38 deselected
```

The two that pass are `one-check-beyond-the-margin`, as planned: that is a step-1 win before and after.

### After the fix

```text
...::test_decision_rule_at_the_tie_margin[run-5-counts-in-order] PASSED
...::test_decision_rule_at_the_tie_margin[run-5-counts-reversed] PASSED
...::test_decision_rule_at_the_tie_margin[run-5-counts-other-one-faster-in-order] PASSED
...::test_decision_rule_at_the_tie_margin[run-5-counts-other-one-faster-reversed] PASSED
...::test_decision_rule_at_the_tie_margin[different-totals-in-order] PASSED
...::test_decision_rule_at_the_tie_margin[different-totals-reversed] PASSED
...::test_decision_rule_at_the_tie_margin[wrong-even-if-rounded-once-in-order] PASSED
...::test_decision_rule_at_the_tie_margin[wrong-even-if-rounded-once-reversed] PASSED
...::test_decision_rule_at_the_tie_margin[one-check-beyond-the-margin-in-order] PASSED
...::test_decision_rule_at_the_tie_margin[one-check-beyond-the-margin-reversed] PASSED
10 passed, 38 deselected
```

### Everything else

| Check | Result |
|---|---|
| `uv run pytest` | 627 passed (617 on `main`) |
| `uv run ruff check .` and `ruff format --check .` | Clean |
| `uv run lint-imports` | 34 kept, 0 broken |
| `run_evals.py --report`, then `git diff` | `docs/EVALS.md` changes only in the corrected sentence |
| The five saved runs, with today's cases | Same winner (Gemini) and step (1) as on `main`, gaps from 5.8 to 11.7 points |
| The 298,500 combinations with a gap of exactly 5 points and totals of 60 | 0 wrong (50,890 on `main`) |

**Deliberate mistakes, each caught by the tests:** `>=` instead of `>` (8 fail), comparing `quality_percent` (2 fail), `exact_percent` with floats (8 fail) and comparing added hits (2 fail).

The local environment is Python 3.12. The CI of the PR runs the tests on 3.11 and 3.12.

## Known issues

None new.
