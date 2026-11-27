# Phase 9 — Technical review of the plan

> Reviewer: Antigravity.
> Reviewed: `docs/flujo/fase-9/01-plan.md` against `docs/PROYECTO.md`, `CLAUDE.md`, `pyproject.toml`, `src/autoprice_copilot/tools/listings.py`, `src/autoprice_copilot/tools/models.py`, `src/autoprice_copilot/tools/toolbox.py`, `tests/test_tools_listings.py`, `scripts/run_evals.py`, `src/autoprice_copilot/evals/report.py`, `src/autoprice_copilot/evals/records.py`, `evals/preguntas.yaml`, `evals/results/run-1/README.md`, `evals/results/gemini.jsonl`, `evals/results/nvidia_nim.jsonl`, `docs/EVALS.md`, `README.md`, `README.es.md`, and `docs/flujo/fase-8/03-decision.md`.

Overall, the plan is focused, well-evidenced, and strictly scoped to Phase 9 (`docs/PROYECTO.md`, line 221). Choosing a targeted regex fix in `tools/listings.py` over heavier alternatives (contiguous runs, prefixes, fuzzy matching, or data re-mapping) respects KISS, DRY, YAGNI, and separation of concerns; all dependency rules, zero-cost constraints, offline test requirements, and out-of-scope issue tracking rules (`CLAUDE.md`, line 40) are met. Combining a deterministic replay of the evaluated `search_similar_listings` calls with a full live evaluation run 3 (and explicit stop-and-ask gates on schema drift or a flipped default provider) is a strong design.

There are **no blocking issues**. Below are four recommended improvements (including a concrete regex edge case verified against `data/listings`), two optional polish notes, and recommendations on the coordinator's three open questions.

---

## Blocking

None.

The plan respects the Phase 9 deliverable, zero-cost constraint, offline test suite, and hexagonal dependency rules (only `src/autoprice_copilot/tools/listings.py` changes in `src/`, using standard-library modules and existing schema/model types).

---

## Recommended

### R1. Require digits before the dot in `_TOKEN` so letter-dot-digit models like `ID.4` do not regress

- **Where:** `docs/flujo/fase-9/01-plan.md` (Files table, line 53; Decision 1, lines 77 and 80; Decision 3, lines 99–101) and `src/autoprice_copilot/tools/listings.py` (`_TOKEN`, line 11).
- **What is wrong:** Decision 1 explains the fix as *"a dot between digits no longer splits them"* (line 80), but the proposed regex `r"[a-z0-9]+(?:\.[0-9]+)*"` (line 77) allows **letters** before the dot as well. Because of that, any model with a dot between a letter and a digit is fused into one dotted token. Checking all 1,827 distinct models in `data/listings` turns up a real listing affected by this: `Volkswagen ID.4 Pro S` (2023).
  - Current code (`[a-z0-9]+`): `_tokens("ID.4 Pro S")` → `{"id", "4", "pro", "s"}` (matches `"ID.4"`, `"ID 4"`, and `"ID-4"`).
  - Plan's regex (`[a-z0-9]+(?:\.[0-9]+)*`): `_tokens("ID.4 Pro S")` → `{"id.4", "pro", "s"}` (`"ID 4"` and `"ID-4"` now return 0 matches).
  - Preliminary evidence 3 did not flag this because it generated requests from each listing's verbatim first words (`"ID.4"`).
- **Why it matters:** Fixing #6 should not break space/hyphen matching on a real model in the dataset when an equally simple regex matches the stated rule exactly.
- **Proposal:** Use `_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)+|[a-z0-9]+")`. It keeps a dot only between digits (`"2.5"` → `{"2.5"}`, `"2.0T"` → `{"2.0", "t"}`, `"CX-30 2.5 S"` → `{"cx", "30", "2.5", "s"}`) while keeping `"ID.4 Pro S"` → `{"id", "4", "pro", "s"}`. Verified against `data/listings`: `ID.4 Pro S` is the only difference between the two regexes, and no make or model contains a `[a-z][0-9]+\.[0-9]` sequence. Add a case in `tests/test_tools_listings.py` verifying that `"ID 4"` still matches `"ID.4 Pro S"`.

### R2. Report both dropped and gained matches in the dataset strategy comparison

- **Where:** `docs/flujo/fase-9/01-plan.md` (Preliminary evidence 3, lines 35–43; Decision 1, line 83; Decision 5, line 130).
- **What is wrong:** Preliminary evidence 3 reports *"Requests whose matches change vs. today: **2**"* and states *"Only the chosen strategy changes nothing but the bug itself."* Running the same first-word / first-two-words comparison across `data/listings` shows that **14** distinct `(make, request)` pairs change their matched set:
  - **2 lose matches** (`old - new`): `Mazda CX-5` and `Audi RS 4` (the bug).
  - **12 gain matches** (`new - old`): because `"2.0T"`, `"2.5i"`, `"3.0T"`, `"3.7X"`, `"4.0T"` now tokenize as `"2.0"` + `"t"` instead of `"2"` + `"0t"`, requests like `Audi A3 2.0`, `Audi Q5 3.0`, `INFINITI Q70 3.7`, `Subaru Outback 2.5`, and `Subaru Legacy 2.5i` now also match listings such as `A3 2.0T ...`, `Q5 3.0T ...`, `Q70 3.7X`, `Outback 2.5i ...`, and `Legacy 2.5 i Premium`.
- **Why it matters:** All 12 gained matches are sensible improvements, so Decision 1 remains clearly the best strategy. However, claiming only 2 requests change in `04-implementacion.md` and `docs/explicaciones/fase-9.md` would be inaccurate if the comparison checks symmetric difference (`old != new`), or incomplete if it only counts lost matches.
- **Proposal:** In the formal comparison script pasted in `04-implementacion.md` (and summarized in `docs/explicaciones/fase-9.md`), report **dropped** (`old - new`) and **gained** (`new - old`) matches separately for each strategy.

### R3. Keep run 2's full manual-review scope for run 3 (not only heuristic-flagged turns)

- **Where:** `docs/flujo/fase-9/01-plan.md` (Files table, line 56; Decision 4, step 4, line 110) and `docs/EVALS.md` (lines 268, 278, and 284).
- **What is wrong:** Decision 4 step 4 limits manual review to *"the turns the 'I don't know' and currency heuristics flag in run 3 (the report lists them), as `docs/EVALS.md` did for run 2."* In run 2, however, `docs/EVALS.md` also manually inspected **every turn with the wrong tool or a missing citation**, plus **all 6 answers of `moneda-huracan-pesos`** (`docs/EVALS.md`, lines 268 and 284). Three of run 2's nine manual corrections (`nvidia_nim` on `memoria-seguro-obligatorio`, reps 1–3, shifted `correct → incorrect`, a 5-point drop) did not appear under `Turnos para revisión manual` and were caught only by inspecting wrong-tool turns (`docs/EVALS.md`, line 278). Confirming the eliminatory currency rule also requires checking all 6 currency answers, not just heuristic flags.
- **Why it matters:** A narrower manual-review pass in run 3 could miss false-negative refusals and make the corrected run 2 vs. run 3 numbers non-comparable.
- **Proposal:** Apply the exact same manual-review scope as run 2: (1) all turns under `Turnos para revisión manual`, (2) all turns with the wrong tool or a missing citation, and (3) all 6 answers of `moneda-huracan-pesos`.

### R4. Keep `## Decision`, `## Known limitations`, and the measuring-tool notes in `docs/EVALS.md` consistent with run 3

- **Where:** `docs/flujo/fase-9/01-plan.md` (Files table, line 56; Decision 4, lines 117 and 119; Question 1, line 174) and `docs/EVALS.md` (lines 266–290 and 333–368).
- **What is wrong:** Decision 4 explains how the header, `## Manual corrections`, the new Run 3 section, and the qualitative sections will be handled when run 3 replaces the generated block, but does not address three remaining run-2-specific parts of `docs/EVALS.md`:
  1. `## Decision` (lines 348–368) quotes run 2's exact numbers (`96.7 %` vs. `87.5 %`, `97.5 %` vs. `89.2 %`, p95 `10.30 s` vs. `10.14 s`, `4 high-demand 503 errors`) without a "run 2" label.
  2. `## Known limitations` (lines 335, 336, and 342) cites run-2-specific counts and date (`9 of 120 turns`, `2026-11-26 UTC`, `4 503 errors`).
  3. `## Manual corrections (run 2)` currently houses *"Fixes to the measuring tool"* (lines 286–290); overwriting that section for run 3 without preserving those 3 bullets elsewhere would drop that historical record.
- **Why it matters:** Leaving unlabelled run-2 numbers in `## Decision` below a generated run-3 block creates internal contradictions in `docs/EVALS.md`.
- **Proposal:** When updating `docs/EVALS.md` (assuming the decision holds under criterion d):
  - Either update the numbers in `## Decision` to run 3 (noting it confirms run 2) or explicitly label `## Decision` as *"run 2 (confirmed by run 3)"* and show the run 3 decision table in the Run 3 section.
  - Keep run-2 dates/counts in `## Known limitations` explicitly labelled as run 2 (or update them to reflect runs 2–3), and keep the *"Fixes to the measuring tool"* bullets (e.g., under `## Run 1` or a brief run-2 note).

---

## Optional

### O1. Add a dot-only input check (`"..."`) to the new tests

- **Where:** `docs/flujo/fase-9/01-plan.md` (Decision 3, lines 95–101) and `tests/test_tools_listings.py` (lines 70–84).
- **What could be improved:** `test_input_without_letters_or_digits_matches_nothing` tests `"---"` and `"?"` (and stays unchanged as planned). Because `.` is now part of `_TOKEN`, adding a small check for `"..."` as a model (in a new test, leaving the existing one untouched) explicitly guards against stray dots producing tokens.
- **Why it helps:** Covers the new punctuation character in the empty-token boundary case.

### O2. Write `evals/results/run-2/README.md` in English

- **Where:** `docs/flujo/fase-9/01-plan.md` (Created table, line 63; Decision 4, step 1, line 107) and `CLAUDE.md` (line 44).
- **What could be improved:** `evals/results/run-1/README.md` was written in Spanish in Phase 4 (before the current language rule). Writing `evals/results/run-2/README.md` in English follows `CLAUDE.md` while keeping the same content structure.
- **Why it helps:** Keeps new repository documentation aligned with the English-language convention.

---

## Recommendations on the coordinator's open questions

1. **Question 1 (Hand-written parts of `docs/EVALS.md`):** **Recommend YES, with R3 and R4.** Keeping *"Examples where they differ"* and *"Spanish quality"* labelled as run 2 avoids unnecessary work on questions unaffected by the fix (YAGNI), provided run 3 uses run 2's full manual-review scope (R3) and `## Decision` / `## Known limitations` stay consistent with the run-3 header (R4).
2. **Question 2 (Out-of-scope issues of Decision 6):** **Recommend opening BOTH issues** (`enhancement`: spelling variants such as `"CX5"` / `"Mazda 3"`; `bug`: kagglex dataset quality — split two-word makes and mismatched make/model rows) and linking them under "Known issues" in the PR without `Fixes`, per `CLAUDE.md` (line 40). Keeping them out of the READMEs is reasonable for now, though the split two-word makes (`"Land Rover"` returning 0 matches) is worth considering if the coordinator wants all user-visible dataset gaps listed there.
3. **Question 3 (Remove closed #15 from the READMEs' "Known issues"):** **Recommend YES.** PR #18 (`243115f` on `main`) already closed #15, so line 296 in `README.md` and `README.es.md` is stale. Removing one outdated bullet in each README during the README update avoids leaving inaccurate documentation behind.
