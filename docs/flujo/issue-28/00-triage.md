# Issue #28 — Triage

**Issue:** [#28](https://github.com/Ace-jorge/autoprice-copilot/issues/28) "apply_decision_rule compares float percentages at the tie margin, so exactly 5.0 points counts as a step-1 win" (label `bug`).

## Track

**maintenance.** The four rules hold:

| Rule | Holds? | Evidence |
|---|---|---|
| 1. No product feature | Yes | It corrects a comparison in the evaluation tool. The user of the app sees no change. |
| 2. No new technology or dependency | Yes | Exact arithmetic is in Python's standard library. |
| 3. No architecture or dependency-rule change | Yes | One function of `evals/scoring.py`. |
| 4. No contract change in `docs/PROYECTO.md` | Yes | The written rule ("5 percentage points or less" is a tie, `docs/EVALS.md`) does not change. The code starts to follow it. |

## Summary and evidence

**Cause.** `apply_decision_rule` compares `abs(quality_first - quality_second) > 5.0` with percentages in floating point. A gap of exactly 5 points can be computed as `5.000000000000014`.

**Reproduced offline** on `main` (`369d149`), with the corrected counts of run 5 (Gemini 58/60 and 58/60, NVIDIA NIM 53/60 and 57/60): the code answers `1. calidad`, and the written rule says tie.

Three findings beyond the issue:

1. **It can change the winner, not only the step.** With those same counts and Gemini slower than NVIDIA, the rule gives the win to NVIDIA (tie in quality and reliability, then latency). The code still gives it to Gemini at step 1. In the real run 5 Gemini was also faster, so the winner was the same.
2. **The result depends on how the same hits are split.** 116 against 110 correct checks of 120 is always 5 points. With Gemini at 58 + 58 it computes `5.000000000000014`; with 59 + 57 it computes `5.0`. Of all the possible pairs with a gap of exactly 5 points and 60 turns per provider, 17 % are judged wrong.
3. **Only the exact margin fails.** I found no wrong decision with any other gap, among the splits I tried for every pair of totals.

**The published decisions do not change.** I applied the rule with exact counts to the automatic results of the five runs, with today's cases and checks: the gaps go from 5.8 to 11.7 points, step 1 in all of them, with the same winner.

**Why the tests missed it.** They use gaps of 10 and 2 points. None is on the margin. Also, their helper `metrics_with` fixes the totals at 100, where every percentage is exact: even a test on the margin would pass with the bug.

## Priority

**Medium.** It is the tool that chooses the default provider and it can choose the wrong one, but only with a gap of exactly 5 points, and it has not affected any decision. **It should be fixed before #40**, which will compare the providers again.

## Plan review by Antigravity

**Not required.** One function of one module, outside the agent, the prompt, data mapping and security. Antigravity still reviews the code.

## Constraints

1. **Compare exact values, built from the counts** (`hits` and `total`), not from rounded percentages. I prefer this to a tolerance: a tolerance is one more number to justify. If the plan chooses it, it must explain why it is simpler.
2. **Keep the average of the two rates.** The totals of two providers can differ, because failed turns are left out. Adding the hits of both checks is not enough in that case.
3. **The written rule does not change:** the margin is still 5 points, a gap of exactly 5 is a tie, and the order of the steps is the same.
4. **The generated part of `docs/EVALS.md` stays identical.** Today `--report` regenerates it without differences; it must still do so after the fix.
5. **Regression tests that fail before the fix:**
   - The counts of run 5: a tie in quality, decided by latency.
   - The same counts with Gemini slower: NVIDIA wins (finding 1).
   - Both orders of the arguments.
   They need totals of 60, like the real runs. With the helper's 100 they would not fail before the fix.
   And tests that pass before and after: one check more than the margin is still a step-1 win, and a case with different totals.
6. **Correct the sentence in `docs/EVALS.md`** (section of run 5) that says what `apply_decision_rule` "would" answer: after the fix it is no longer true. Only that sentence. The decision of run 5 and its numbers are history and stay.

## Out of scope

- Changing the margin, the steps or the metrics of the rule.
- Applying the manual corrections automatically.
- Adding OpenAI as a candidate, or running new evaluations (#40).
- #7, #16, #26, #37 and #43.

## Next step

`/fase-plan issue-28` with the developer, then `/coord-plan issue-28`.
