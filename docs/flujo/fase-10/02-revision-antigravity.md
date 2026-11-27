# Phase 10 — Technical review of the plan

> Reviewer: Antigravity.
> Reviewed: `docs/flujo/fase-10/01-plan.md` against `docs/PROYECTO.md`, `CLAUDE.md`, `pyproject.toml`, `src/autoprice_copilot/data/kagglex_cohort4.py`, `src/autoprice_copilot/data/storage.py`, `src/autoprice_copilot/schema.py`, `src/autoprice_copilot/pricing/baseline.py`, `src/autoprice_copilot/tools/listings.py`, `scripts/download_data.py`, `scripts/train_price_model.py`, `scripts/run_evals.py`, `tests/conftest.py`, `tests/test_data_kagglex_cohort4.py`, `tests/test_tools_listings.py`, `tests/fixtures/kagglex_cohort4_sample.csv`, `docs/DATOS.md`, `docs/EVALS.md`, `evals/results/run-2/README.md`, `Dockerfile`, `README.md`, and `README.es.md`.

Overall, the plan is thorough, well-evidenced, and tightly scoped to Phase 10 (`docs/PROYECTO.md`, line 222). Confining both fixes to `src/autoprice_copilot/data/kagglex_cohort4.py` respects all hexagonal dependency rules (all 34 `import-linter` contracts stay valid), separation of concerns, and the data-schema principle (*"Changing the data source = writing a new mapping, nothing else"*). Choosing a 3-entry `TWO_WORD_MAKES` table and two named module constants over automatic detection or a generic `data/quality.py` module is good KISS/YAGNI discipline. Zero-cost constraints, offline test requirements, and the evaluation replay + control experiment design are solid, and a read-only check against `data/listings` confirms the investigation counts (`2,183` rejoined, `6` + `20` = `26` un-rejoinable split-make rows, `619` wrong-make rows, `1,803` distinct `train` models before and after).

There is **one blocking issue** (the planned end-to-end download test will fail under the existing 5 % skip guard), **three recommended improvements**, **two optional polish notes**, and brief recommendations on the two open questions for the coordinator.

---

## Blocking

### B1. Test 10 (`test_download_listings_repairs_the_quality_sample`) will fail with `TooManyInvalidRowsError` as planned

- **Where:** `docs/flujo/fase-10/01-plan.md` (Created table, line 111; Decision 1, line 132; Decision 4, item 10, line 184) and `src/autoprice_copilot/data/kagglex_cohort4.py` (`MAX_SKIPPED_FRACTION`, line 33; `map_rows`, lines 130–153; `download_listings`, lines 156–159).
- **What is wrong:** `tests/fixtures/kagglex_cohort4_quality_sample.csv` is planned as a ~20-row raw sample split across `train` and `validation` that includes split-make rows that cannot be rejoined (which `map_rows` rejects and counts in `rows_skipped`). However, `download_listings(revision: str = REVISION)` currently calls `map_rows(dataset[split])` with the hardcoded default `MAX_SKIPPED_FRACTION = 0.05` (5 %) and does not accept `max_skipped_fraction`. In any split with fewer than 20 rows, even a single skipped row produces `skipped_fraction > 0.05` (e.g., `1/10 = 10 %`, `1/19 = 5.3 %`), so `download_listings()` will raise `TooManyInvalidRowsError`.
- **Why it matters:** As planned, test 10 will fail on the real implementation unless either the signature of `download_listings` or the fixture composition changes.
- **Proposal:** Add an optional parameter `max_skipped_fraction: float = MAX_SKIPPED_FRACTION` to `download_listings` and forward it to `map_rows` (leaving the production default at 5 %), so test 10 can pass `max_skipped_fraction=1.0`—matching how `test_map_rows_skips_and_counts_invalid_rows` already tests `map_rows`. (Alternative if you prefer not to change `download_listings`'s signature: keep un-rejoinable split-make rows out of the ~20-row fixture and cover them solely via `map_rows(..., max_skipped_fraction=1.0)`.)

---

## Recommended

### R1. Specify null/type safety, whitespace stripping, and whole-word matching for the split-make rule in `map_row`

- **Where:** `docs/flujo/fase-10/01-plan.md` (Decision 1, lines 122–133; Decision 4, items 1–4, lines 175–178) and `src/autoprice_copilot/data/kagglex_cohort4.py` (`map_row`, lines 103–120; `map_rows`, lines 143–146).
- **What is wrong:** Decision 1 describes the rejoin/rejection rule as checking whether `model` *"starts with the second word"*, without specifying how `map_row` handles `None`/non-string `brand` or `model`, surrounding whitespace, word boundaries, or a bare second word with no model text after it (e.g., `"Land"` + `"Rover"`).
- **Why it matters:** Today `map_row` passes `raw.get("brand")` and `raw.get("model")` straight to `CarListing`, where Pydantic turns missing or non-string values into `ValidationError` (a `ValueError`), which `map_rows` catches via `except (ValueError, TypeError)` (`kagglex_cohort4.py`, line 145). Calling `.startswith()` or `.split()` before guarding `isinstance(..., str)` would raise an uncaught `AttributeError` on `None` inputs and crash `map_rows` instead of skipping the row. Likewise, a raw `model.startswith(second_word)` check without a word boundary would falsely reject unrelated words such as `"Martini..."` or `"Rovera..."`, and stripping a bare `"Rover"` would leave an empty model string.
- **Proposal:** Extract a small helper called by `map_row` that:
  1. Passes non-string `brand` or `model` straight through to `CarListing` so Pydantic still raises `ValidationError` (`ValueError`).
  2. Strips whitespace from `brand` and `model` and splits `model` with `split(maxsplit=1)` to compare the exact first word (`first_word == second_word`) instead of a raw prefix.
  3. Raises `ValueError` when a split make has no remaining model text after its second word (e.g., `"Land"` + `"Rover"`).
  Add unit test cases in `tests/test_data_kagglex_cohort4.py` for `raw_row(brand="Land", model="Rover")` (empty remainder) and `raw_row(model=None)` (skipped cleanly, no `AttributeError`).

### R2. Cover all stale lines and the full per-make breakdown in the `docs/DATOS.md` update

- **Where:** `docs/flujo/fase-10/01-plan.md` (Investigation 1–2, lines 34–73; Decision 5, lines 191–196) and `docs/DATOS.md` (lines 53–56 and 69).
- **What is wrong:**
  1. Decision 5 notes updating the `brand` row of the mapping table in `docs/DATOS.md` (line 55), but misses line 56 (`model` → `model`, currently *"as is, with the version included"*, which is no longer "as is" for the 2,183 rejoined rows) and line 69 (`Invalid rows`, currently *"On the pinned revision no row was discarded."*).
  2. `docs/PROYECTO.md` (Phase 10, line 222) asks to *"list every affected make and how many rows each case touches"*. Decision 5 says the new `docs/DATOS.md` section carries *"the two problems with the counts of the investigation (the tables above)"*, but Investigation 1–2 only break down the 3 split makes by make—deferring the 20 reverse split-make rows and the per-make counts of the 619 wrong-make rows to `04-implementacion.md`.
- **Why it matters:** Leaving *"as is"* and *"no row was discarded"* in `docs/DATOS.md` contradicts the new data-quality section in the same file, and including the per-make counts for both cases in `docs/DATOS.md` ensures the permanent data documentation directly fulfills the spec rather than hiding the list only in a phase implementation log.
- **Proposal:** Update Decision 5 so `docs/DATOS.md` also updates lines 56 and 69 (distinguishing `rows_skipped` under the 5 % guard from `rows_discarded`) and includes the per-make breakdown for the 20 reverse split-make rows and the 619 wrong-make rows in the new "Data quality (phase 10, issue #21)" section. (Note: `docs/DATOS.md` line 157's `1,803` distinct `model` values in `train` stays `1,803` after the fix, as verified against `data/listings`, though confirming the infrequent-category count after retraining is still good practice.)

### R3. Explain the 23-row `train`-only difference, document the split-counting tradeoff, and break ties deterministically in `discard_wrong_make_listings`

- **Where:** `docs/flujo/fase-10/01-plan.md` (Investigation 2, line 68; Decision 2, lines 153–158; Decision 4, item 6, line 180; Question 2, line 263).
- **What is wrong:**
  1. Investigation 2 states *"Computing the home make over `train` only instead of both splits changes 23 rows (612 instead of 619)"* without explaining why a net difference of 7 corresponds to 23 changed rows (`15` discarded only under `both`, `8` discarded only under `train`—symmetric difference `23`).
  2. Decision 2 justifies counting across both splits by noting `price` is never touched (no target leakage), which is true, but skips the covariate-peeking question an interviewer will likely ask (using `validation` feature counts when filtering `train`) and the strongest practical reason for counting across both splits here: `search_similar_listings` loads `train` and `validation` together via `load_all_listings` (`storage.py`, line 43).
  3. Decision 2 does not mention deterministic tie-breaking when picking `home_make` for `DEBUG` logs if two makes share the top count for a model text, and Decision 4 does not test a tie case (e.g., 5 rows Make A + 5 rows Make B → neither discarded).
- **Why it matters:** Explaining the tradeoff and the 23-row breakdown directly supports `docs/PROYECTO.md` constraint 6 (defending the design in an interview). Deterministic tie-breaking and a tie test guard against unstable logs and off-by-one or missing-ratio bugs in `discard_wrong_make_listings`.
- **Proposal:** Document the exact `15` / `8` symmetric-difference breakdown and the `load_all_listings` rationale in `docs/DATOS.md` and `docs/explicaciones/fase-10.md`; break ties deterministically (e.g., alphabetically) when selecting `home_make` for logging in `discard_wrong_make_listings`; and add a 5-vs-5 tie case to test 6's `@pytest.mark.parametrize`.

---

## Optional

### O1. Add an unconfounded baseline control on unchanged validation rows

- **Where:** `docs/flujo/fase-10/01-plan.md` (Decision 5, line 196).
- **What could be improved:** The planned baseline control evaluates the old model on the new `validation` split, which has a known confound noted by the plan itself: the old model treats the 456 renamed `Land Rover` / `Alfa Romeo` / `Aston Martin` rows as unseen categories (`NaN`).
- **Why it helps:** Adding a 2-line check in the one-off script evaluating both the old and new models on the intersection of unchanged validation rows (excluding the renamed and discarded rows) gives an apples-to-apples comparison on the exact same cars without the unseen-category penalty.

### O2. Keep the README "About the data" phrasing aligned with the 26 + 619 breakdown

- **Where:** `docs/flujo/fase-10/01-plan.md` (Decision 7, line 224).
- **What could be improved:** Decision 7 summarizes the README sentence as *"split makes are rejoined and rows whose model belongs to another make are discarded (645 rows, 1.2 %)"*, which attributes all 645 discarded rows to the wrong-make rule, whereas 6 of them are split makes missing their second word (26 un-rejoinable split-make rows + 619 wrong-make rows = 645).
- **Why it helps:** Phrasing it as *"split makes are rejoined and 645 inconsistent rows (1.2 %) are discarded"* (or giving the 26 + 619 split) keeps `README.md` / `README.es.md` strictly consistent with `docs/DATOS.md`.

---

## Recommendations on the coordinator's open questions

1. **Question 1 (Reopening #21 and #20):** **Recommend YES for both.** Reopening `#21` is required so `Fixes #21` in this phase's PR actually closes it on merge, and reopening `#20` with a one-line note cleans up the accidental keyword closure from PR #24 without doing any Phase 11 work (and keeps the READMEs accurate when they list `#20` as an open known issue).
2. **Question 2 (R=5 / N=5 counted over both splits):** **Recommend YES, with R3.** `R=5 / N=5` is well-justified by the sensitivity table, catches every example in `#21` with no false positives found, and counting over both splits is consistent with how `load_all_listings` serves both splits together for `search_similar_listings` without leaking `price`—provided `docs/DATOS.md` and `docs/explicaciones/fase-10.md` state the covariate-peeking nuance and the `15` / `8` (`23`-row) difference vs. `train`-only clearly.
