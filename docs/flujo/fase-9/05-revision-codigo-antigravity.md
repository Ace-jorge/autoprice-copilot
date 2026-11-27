# Phase 9 — Code review

> Reviewer: Antigravity.
> Reviewed: branch `fase-9-listing-matching` (`970645e`) against `main` (`243115f`), PR #22, `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-9/03-decision.md`, `docs/flujo/fase-9/04-implementacion.md`, `src/autoprice_copilot/tools/listings.py`, `tests/test_tools_listings.py`, `evals/results/run-2/`, `evals/results/*.jsonl`, `docs/EVALS.md`, `README.md`, `README.es.md`, `docs/explicaciones/fase-9.md`, and GitHub issues #6, #7, #16, #20, #21.

The implementation cleanly follows every instruction of `03-decision.md` (including R1–R4 and O1–O2 from the plan review) and satisfies all constraints and architecture rules of `docs/PROYECTO.md`. The fix is a single, well-documented regex change in `tools/listings.py`, backed by offline regression tests committed before the fix, a faithful deterministic replay, a full run 3 evaluation with run 2's manual-review scope, green CI on Python 3.11 and 3.12, and properly filed out-of-scope GitHub issues (#20, #21).

### Independent checks run during review

- `git diff --stat main...HEAD`: 15 files changed, matching the exact allowlist in `03-decision.md` instruction 10 (`tools/models.py`, `agent/`, `config.py`, `data/`, `docs/DATOS.md`, `evals/preguntas.yaml`, and `scripts/run_evals.py` untouched).
- `uv run ruff check .`: all checks passed; `uv run ruff format --check .`: 97 files already formatted.
- `uv run lint-imports`: 34 contracts kept, 0 broken.
- `uv run pytest tests/test_tools_listings.py -v`: 26 passed (16 unchanged existing tests + 10 new parametrized cases).
- `uv run pytest tests/test_tools_*.py tests/test_evals_*.py -q`: 110 passed.
- GitHub Actions CI on PR #22 (`gh pr checks 22`): all 4 jobs passing (Python 3.11 and 3.12).
- Archive integrity: `evals/results/run-2/gemini.jsonl` and `nvidia_nim.jsonl` are byte-for-byte identical to `main:evals/results/*.jsonl`.
- Report integrity: `docs/EVALS.md` matches `replace_auto_section(doc, render_report(records, cases))` byte-for-byte over the 120 records of run 3.
- Run 3 audit: 24 `search_similar_listings` calls across 4 cases (`Jeep Wrangler`, `Lamborghini Huracán`/`Huracan`, `Toyota RAV4`, `Vortex Nébula`), none affected by the fix; all 6 `moneda-huracan-pesos` turns answered in USD (`133,858.96 USD`) with no MXN conversion; all 6 manual corrections confirmed against the recorded answers.
- Diff and PR hygiene: 0 secrets and 0 local user paths found across `git diff main...HEAD` and PR #22's body; PR #22 uses `Fixes #6` and lists #20, #21, #7, and #16 under "Known issues" without `Fixes`.

---

## Blocking

None.

- **Architecture & dependencies:** Only `src/autoprice_copilot/tools/listings.py` changes in `src/`, using only standard-library modules (`re`, `statistics`, `unicodedata`) and the shared `CarListing` / `SimilarListingsInput` models. All 34 `import-linter` contracts remain intact.
- **Correctness & principles:** `_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)+|[a-z0-9]+")` (`src/autoprice_copilot/tools/listings.py`, line 11) fixes #6 without breaking the phase 4 accent removal or `"ID.4"` splitting, and `_tokens` (lines 48–58) explains *why* in its docstring. DRY, KISS, YAGNI, and SOLID (S) are respected.
- **Tests:** 10 offline, arrange-act-assert test cases in `tests/test_tools_listings.py` (lines 168–233) cover the regression (`CX-5` vs. `CX-30 2.5` / `CX-50 2.5`, `RS 4` vs. `RS 5 4.2`), the median impact, positive matches including an intended gain (`Outback 2.5` → `Outback 2.5i Limited`), `"ID 4"` / `"ID-4"` → `"ID.4 Pro S"`, and the `"..."` empty-token edge case. No existing test was modified.

---

## Recommended

None.

---

## Optional

### O1. Fix the `9` vs. `10` new test cases count in the summary table of `04-implementacion.md`

- **Where:** `docs/flujo/fase-9/04-implementacion.md` (line 10 vs. line 426) and `tests/test_tools_listings.py` (lines 168–233).
- **What is wrong:** The summary table on line 10 says *"9 new test cases in `tests/test_tools_listings.py`"*, whereas §5 (line 426), PR #22, and pytest all report **10** new parametrized test cases (`3 + 1 + 3 + 2 + 1 = 10`, growing `tests/test_tools_listings.py` from 16 to 26 and the suite from 508 to 518).
- **Why it matters:** Minor internal inconsistency in the implementation report.
- **Proposal:** Change `9` to `10` on line 10 of `docs/flujo/fase-9/04-implementacion.md` (no code or test change).

### O2. Clarify that the "16 turns in all" manual-review count includes invalid-argument turns

- **Where:** `docs/EVALS.md` (line 279) and `docs/flujo/fase-9/04-implementacion.md` (lines 17 and 360).
- **What is wrong:** `docs/EVALS.md` line 279 states *"all the turns with the wrong tool or with no citation when one was due (16 turns in all, flagged ones included)"*. Directly scoring run 3 with `score_turn` gives **13** distinct turns in the union of flagged (`not dont_know_correct`), wrong-tool (`not tool_correct`), and missing-citation (`cited is False`); the remaining **3** turns that bring the count to **16** are the invalid-argument turns (`nvidia_nim`, `precio-aveo-venta`, reps 1–3, `invalid_calls == 1`).
- **Why it matters:** Reviewing those 3 extra turns makes the manual check slightly broader than required (a good thing), but mentioning *"or invalid arguments"* makes the count match the stated scope verbatim.
- **Proposal:** Update the phrase in `docs/EVALS.md` line 279 (and `04-implementacion.md` lines 17 and 360) to *"with the wrong tool, invalid arguments, or no citation when one was due (16 turns in all, flagged ones included)"*.
