# Phase 10 — Code review

> Reviewer: Antigravity.
> Reviewed: branch `fase-10-data-quality` (`ef5236d`) against `main` (`ebad94c`), PR #25, `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-10/03-decision.md`, `docs/flujo/fase-10/04-implementacion.md`, `src/autoprice_copilot/data/kagglex_cohort4.py`, `scripts/download_data.py`, `tests/test_data_kagglex_cohort4.py`, `tests/test_tools_listings.py`, `tests/fixtures/kagglex_cohort4_quality_sample.csv`, `docs/DATOS.md`, `docs/EVALS.md`, `evals/results/run-3/`, `evals/results/*.jsonl`, `README.md`, `README.es.md`, `docs/explicaciones/fase-10.md`, and GitHub issues #7, #16, #20, #21.

The implementation cleanly carries out every instruction in `03-decision.md` (including B1, R1–R3, and O1–O2 from the plan review) and adheres to the constraints, schema rules, and hexagonal architecture of `docs/PROYECTO.md`. All production code changes stay inside `src/autoprice_copilot/data/kagglex_cohort4.py` and `scripts/download_data.py`, tests were committed before the fix with `load_dataset` mocked, CI is green on Python 3.11 and 3.12, both #21 and #20 were reopened as agreed, and PR #25 is cleanly scoped with `Fixes #21` and the remaining open issues linked under "Known issues".

### Independent checks run during review

- `git diff --stat main...HEAD`: 19 files changed. In `src/`, only `src/autoprice_copilot/data/kagglex_cohort4.py` changed (`schema.py`, `tools/`, `pricing/`, `agent/`, `config.py`, `wiring.py`, `rag/`, `evals/preguntas.yaml`, `scripts/run_evals.py`, `Dockerfile`, `pyproject.toml`, and `tests/fixtures/kagglex_cohort4_sample.csv` untouched).
- `uv run ruff check .`: all checks passed; `uv run ruff format --check .`: 97 files already formatted.
- `uv run lint-imports`: 34 contracts kept, 0 broken.
- `uv run pytest tests/test_data_kagglex_cohort4.py tests/test_tools_listings.py -v`: 96 passed in 0.33 s (all existing tests untouched + 26 new test cases).
- GitHub Actions CI on PR #25 (`gh pr checks 25`): all 4 jobs passing (Python 3.11 and 3.12).
- Archive integrity: `evals/results/run-3/gemini.jsonl` and `nvidia_nim.jsonl` are byte-for-byte identical to `main:evals/results/*.jsonl`.
- Report integrity: `docs/EVALS.md` matches `replace_auto_section(doc, render_report(records, cases))` byte-for-byte over the 120 records of run 4.
- Data-table arithmetic: verified sums of `docs/DATOS.md` lines 184–215 (`2,183` rejoined, `26` skipped, `619` discarded) and `53` distinct makes in `data/listings` (which caught R1 below).
- Diff, PR, and issue hygiene: 0 secrets and 0 local absolute paths found across `git diff main...HEAD` and PR #25's body; `gh issue list --state open` shows #21, #20, #16, and #7 open; PR #25 includes `Fixes #21` and lists #7, #16, and #20 under "Known issues" without `Fixes`.

---

## Blocking

None.

- **Architecture & dependency rules:** Only `src/autoprice_copilot/data/kagglex_cohort4.py` changes in `src/`, importing only standard-library modules (`collections`, `dataclasses`, `logging`, `math`, `re`, `typing`), `datasets`, `pydantic`, and `autoprice_copilot.schema`. Raw dataset columns stay confined to `data/`, `CarFeatures`/`CarListing`/`PriceModel` are untouched, and all 34 `import-linter` contracts pass.
- **Correctness, clean code & principles:**
  - `rejoin_two_word_make` (`kagglex_cohort4.py`, lines 122–144) guards non-string inputs so `CarListing` raises `ValidationError` (avoiding uncaught `AttributeError`), strips whitespace, matches the exact first word via `split(maxsplit=1)`, lets `CarListing` reject an empty remainder (`"Land"` + `"Rover"`), and raises explicit `ValueError` messages for un-rejoinable rows.
  - `discard_wrong_make_listings` and its four small helpers (`_count_makes_per_model`, `_home_make`, `_belongs_to_another_make`, `_discard_from_split`, lines 202–261) are each well under 30 lines, typed, never read `price`, break ties deterministically via `(-make_counts[make], make)`, preserve `rows_discarded` via `replace`, and log totals at `INFO` and row details at `DEBUG`.
  - `download_listings` (lines 264–270) forwards `max_skipped_fraction` with the 5 % production default intact; `scripts/download_data.py` keeps calling it with no arguments and logs `discarded=`.
- **Tests:** 26 offline arrange-act-assert test cases (25 in `tests/test_data_kagglex_cohort4.py`, 1 in `tests/test_tools_listings.py`) cover the main paths, error/skip paths (`None`, whole-word boundary, empty remainder, wrong make under another make, 5 % guard), cross-split counting, weak evidence and 5-vs-5 ties, logging levels, the 21-row real fixture, zero impact on the 30-row fixture, and end-to-end `"Land Rover"` search.

---

## Recommended

### R1. Fix the double-counted affected-makes count (`43 of 53` → `41 of 53`) in `docs/DATOS.md`

- **Where:** `docs/DATOS.md` ("Rows per make", lines 180–188; same count in `docs/flujo/fase-10/04-implementacion.md`, lines 185 and 187).
- **What is wrong:** `docs/DATOS.md` line 180 states *"Only the affected makes (43 of 53)"*, above a table that lists `Land Rover` and `Land` as two separate rows and `Alfa Romeo` and `Alfa` as two separate rows (43 entries in the table: `Land Rover`, `Alfa Romeo`, `Aston Martin`, `Land`, `Alfa`, plus 38 other makes). Because `Land`/`Land Rover` and `Alfa`/`Alfa Romeo` are the same two makes before and after rejoining—and the dataset has 53 distinct makes in both raw and cleaned form—only **41 of 53** distinct makes are affected, not 43 of 53.
- **Why it matters:** Saying `43 of 53` double-counts two makes against a 53-make denominator right above rows `Land Rover`, `Alfa Romeo`, `Aston Martin`, `Land`, and `Alfa`, which is an avoidable arithmetic contradiction in the permanent data documentation.
- **Proposal:** Either merge the `Land` (`4` skipped) and `Alfa` (`2` skipped) rows into `Land Rover` (`1,991 | 4 |`) and `Alfa Romeo` (`142 | 2 |`) and write `41 of 53`, or keep the separate rows to preserve the raw-vs-rejoined distinction and reword line 180 to *"Only the affected makes (41 of 53; 43 rows because Land/Land Rover and Alfa/Alfa Romeo appear under both names)."* (Optionally align lines 185 and 187 of `04-implementacion.md` if convenient.)

---

## Optional

### O1. Add a unit assertion for deterministic tie-breaking in `_home_make` when discarding a third make

- **Where:** `tests/test_data_kagglex_cohort4.py` (`test_discarded_rows_are_logged`, lines 323–337).
- **What is wrong:** `test_wrong_make_row_is_kept_when_the_evidence_is_weak[tie-between-two-makes]` verifies that a 5-vs-5 tie discards neither make, and `test_discarded_rows_are_logged` verifies `INFO` and `DEBUG` logging for a single dominant make, but no test directly exercises `_home_make`'s deterministic alphabetical tie-breaker (`(-make_counts[make], make)`) when two dominant makes tie (e.g., 5 Porsche + 5 Audi) and a third make (1 BMW) is discarded.
- **Why it matters:** Minor defense-in-depth for the tie-breaking rule in `kagglex_cohort4.py` line 225 (note that the real dataset has 0 such ties, so this is purely for future maintainability).
- **Proposal:** If you touch the test file in a follow-up, add one small test passing 5 Porsche, 5 Audi (in that order), and 1 BMW with the same model text, asserting BMW is discarded and the `DEBUG` log names `Audi` (alphabetically first) with counts `5` and `1`.
