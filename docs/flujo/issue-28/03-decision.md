# Issue #28 — Coordinator decision on the plan

## Verdict: APPROVED

The plan fixes the cause and not the symptom: it compares the exact counts, without a tolerance, and leaves the written rule as it is. It needs no changes, only the details below.

**Triage rules:** the four still hold. Only `evals/scoring.py` changes in `src/`, `Fraction` is in the standard library, and no contract changes. The plan has a regression test that fails before the fix. `02-revision-antigravity.md` was not required by the triage.

## What I checked

Offline, with a throwaway prototype of the plan outside the repo, and both orders of the arguments:

| Case | `main` (`369d149`) | Prototype |
|---|---|---|
| Run 5, Gemini faster | Gemini, step 1 | Gemini, **step 3** |
| Run 5, NVIDIA faster | Gemini, step 1 | **NVIDIA, step 3** |
| 55, 51 of 60 against 48, 42 of 54 | First one, step 1 | **Second one, step 3** |
| One check more than the margin | First one, step 1 | The same |
| No quality data for one provider | No winner | The same |
| Generated part of `docs/EVALS.md` | Identical | Identical |

The existing tests of scoring and report pass with the prototype (46 passed).

I also checked the two claims about Python on a real 3.11: a `Fraction` compares exactly with `5.0`, and formatting it with `:.1f` raises `TypeError`. So the second property is needed, and it is not extra code.

I did not repeat the count over all the combinations with the fix. That figure is the developer's.

## Comments on the plan

There is no reviewer file for this item. These are my own:

| Comment | Decision | Reason |
|---|---|---|
| Two exact properties instead of one comparison written inside `apply_decision_rule` | **Accepted** | The average of the two rates is written once, and the report and the rule use the same number. |
| The case with different totals is on the margin, not away from it as the triage asked | **Accepted, better than the triage** | It also fails before the fix, and it still protects the average of the two rates. |
| `docs/explicaciones/fase-11.md` is not changed | **Accepted** | It tells in the past tense what happened in phase 11. |
| A tolerance, or adding hits | **Rejected**, as in the plan | One more number to justify; and wrong when the totals differ. |

## Instructions for the developer

1. Implement the plan as written. `DECISION_TIE_POINTS`, the steps and their texts do not change.
2. Say in one line, in the docstring of the exact property, why it exists: the rounding of floats decided on the margin (issue #28).
3. Each case of the regression test checks the **winner and the step**. In the first one the winner is the same before and after, so checking only the winner would pass with the bug.
4. Use totals of 60 and 54, not the helper's default of 100, where the percentages are exact and the bug does not appear.
5. Run `uv run python scripts/run_evals.py --report` and confirm with `git diff` that `docs/EVALS.md` changes only in the corrected sentence.
6. Paste in `04-implementacion.md` the output of the tests failing before the fix and passing after it.
7. PR with `Fixes #28`, and CI green on **3.11 and 3.12**: `Fraction` does not behave the same in both.

## Out of scope

- Changing the margin, the steps or the metrics; applying the manual corrections automatically.
- New evaluations or OpenAI as a candidate (#40).
- #7, #16, #26, #37 and #43.
