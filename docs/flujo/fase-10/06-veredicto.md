# Phase 10 — Coordinator verdict on the code

> Coordinator: Claude Code (`--agent coordinador`). Date: 2026-11-27.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-10/01-plan.md`, `02-revision-antigravity.md`, `03-decision.md`, `04-implementacion.md` and `05-revision-codigo-antigravity.md`; `git diff main...fase-10-data-quality` (`src/`, `scripts/`, `tests/`, the new fixture, `docs/DATOS.md`, the READMEs); the "Run 4" section and "Known limitations" of `docs/EVALS.md`; `docs/explicaciones/fase-10.md` (sections 6 and the interview questions); the PR #25 body; `gh pr checks 25`; `gh issue list --state open`.

## Round 1

### 1. Verdict

**APPROVED WITH CHANGES.**

The two changes below are wording fixes in `docs/DATOS.md`. They do not need another review round. The developer applies them on the branch, waits for green CI and merges, following `/fase-corrige`.

The implementation is what `03-decision.md` authorized:

- **Code.** Only `data/kagglex_cohort4.py` changes in `src/`, plus one log field in `scripts/download_data.py`. The raw columns stay in `data/`. `CarFeatures`, `CarListing`, `PriceModel`, `tools/`, `agent/`, `config.py` and `wiring.py` are untouched.
- **The decision's instructions.** `rejoin_two_word_make` has the type guard and the whole-word comparison, and the empty remainder is left to the schema (R1). The rule never reads the price. It is split into helpers of fewer than 30 lines, the home make is deterministic, and `download_listings` has `max_skipped_fraction` (B1).
- **Tests.** 26 offline cases, committed first. 20 of them failed on the old code, and the 6 that passed are guards for behavior that already worked (§3.2 of the report). No existing test changed, and the old 30-row fixture is proven to have no quality problems.
- **Evidence.** The O1 control is on the same 10,252 cars, and the replay is faithful (63 of 63 calls reproduced). The (a′) control used three seeds, and the extra check on the Lamborghini row is reported as a finding, not explained away. Run 4 was made on the free tiers only (zero cost), and the decision rule did not flip.
- **Hygiene.** #20 and #21 were reopened before the code, as decided. The PR uses `Fixes #21` and lists #7, #16 and #20 under "Known issues" without `Fixes`. There are no secrets and no local paths in the diff or the PR body.

### 2. PR, CI and checks

| Item | Result |
|---|---|
| PR | **#25** `Phase 10: kagglex data quality (fix #21)`, `fase-10-data-quality` → `main`, OPEN, MERGEABLE, head `ef5236d` |
| CI (`gh pr checks 25`) | **Green.** 4 of 4 jobs pass (Lint and tests, Python 3.11 and 3.12, push and pull_request runs) |
| `uv run pytest` (run by me, on `ef5236d`) | **544 passed** (518 on `main` + 26 new) |
| `uv run ruff check .` / `ruff format --check .` | All checks passed / 97 files already formatted |
| `uv run lint-imports` | **34 contracts kept, 0 broken** |

### What I verified myself

| Claim | Check | Result |
|---|---|---|
| Only the mapping changes in `src/` | `git diff main...HEAD -- src scripts` | `kagglex_cohort4.py` (constants, `rejoin_two_word_make`, `discard_wrong_make_listings` and 4 helpers, `rows_discarded`, the `download_listings` parameter) and one log field: **confirmed** |
| "Another make dominates" is checked against the top make only | `_belongs_to_another_make` | It is equivalent to the plan's rule: if any make has ≥ 5 rows and ≥ 5× this make's rows, the top make does too. With a tie at the top, the result does not depend on which tied make is chosen. **Correct** |
| The cleaned data on disk | `load_listings` over `data/listings` (after the developer's download) | 42,920 / 10,708 listings and 53 makes. "Land", "Alfa" and "Aston" have 0 rows; Land Rover has 1,991, Alfa Romeo 142 and Aston Martin 50. No "Mazda + Santa Fe SE" row is left: **confirmed** |
| The rule is stable | `discard_wrong_make_listings` applied again to the cleaned data | **0 discarded** in both splits (idempotent) |
| The fixture is real data from the same licensed source | `tests/fixtures/kagglex_cohort4_quality_sample.csv` | 21 rows with the dataset's ids and columns, plus a `split` column. Nothing invented |
| The README numbers match run 4 | README table vs. criterion (b) of the report | Correct tool 58/60 → 97 % and 50/60 → 83 %; NVIDIA "I don't know" corrected 55/60 → 92 %; NVIDIA consistency 16/20 → 80 %: **confirmed** |
| Reviewer R1: "43 of 53" affected makes | Rows of the per-make table in `docs/DATOS.md` | 43 rows, but "Land"/"Land Rover" and "Alfa"/"Alfa Romeo" are the same makes: **41 of 53. R1 is correct** |
| The outlier estimates are reported everywhere | `docs/EVALS.md` "Run 4", `docs/explicaciones/fase-10.md` §6 and question 5, `docs/DATOS.md` "How to read them" | EVALS.md and the explanation name the Huracán (+23.0 % vs. ≤ 13.3 %) and the CX-5 (+9.5 % vs. ≤ 3.1 %). **`docs/DATOS.md` does not**: its bullet ends at "mostly normal retraining variance", although the fix's maximum (23 %) is above every control's maximum (20.1 %). See instruction 2 |

### 3. Reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| **R1.** "43 of 53" double-counts Land/Land Rover and Alfa/Alfa Romeo; write 41, or explain the 43 rows | **Accepted, with the rewording option** | Verified. Keeping the separate rows preserves the table's own convention ("rejoined" under the full make, "skipped" under the source's make), so only the sentence changes. `04-implementacion.md` is a historical report and is not edited; the corrected count goes in `06`, here |
| **O1.** A test for the alphabetical tie-break with a third, discarded make | **Rejected** | As shown above, the discard decision does not depend on which tied make is chosen, so the tie-break only decides a name in a `DEBUG` line. It is deterministic by construction (`min` with a `(count, name)` key), and the real data has 0 ties. A test that pins a log string for a case that does not happen adds maintenance for no behavior. KISS |

### 4. Instructions for the developer

1. `docs/DATOS.md`, "Rows per make": replace "Only the affected makes (43 of 53)." with "Only the affected makes: 41 of the 53 (43 rows, because Land / Land Rover and Alfa / Alfa Romeo appear under both names)." (R1).
2. `docs/DATOS.md`, the bullet "A retrained model gives different numbers for the same car": after "So this is mostly normal retraining variance", add one sentence, as in `docs/EVALS.md`. It must say that two requests move more than in any control, the Huracán 2022 (+23.0 % vs. at most +13.3 %) and the CX-5 2019 (+9.5 % vs. at most +3.1 %), and that the one discarded Lamborghini row explains about 5 points of the Huracán's change. The permanent data document must not be less honest than the evaluation report.
3. Commit (`docs(data): fix affected-make count and name the outlier estimates`), push to the same PR, wait for green CI, and merge with a merge commit and `--delete-branch`, following `/fase-corrige`. Then check that #21 is closed and that #20, #16 and #7 are still open.
4. Do not change code, tests, `docs/EVALS.md`, the READMEs or the explanation in this round.

### 5. Out of scope

- Any further change to the rules, the thresholds, the schema, `tools/`, `pricing/` or the agent.
- Searching for and fixing the 46 model texts that still appear under more than one make, or the wrong rows that the rule cannot catch (documented as a limitation).
- Investigating why the CX-5 estimate moves more than the controls (reported as a finding; it is a property of the baseline, not of the cleaning).
- The Nemotron made-up answer in `no-se-fin-vocho` (it belongs to the existing prompt recommendations in `docs/EVALS.md`; no new issue).
- Re-running the two sensitivity cells that came from the plan's script (same rule, and the report says where they come from).
- #20 (phase 11), #7 and #16.
