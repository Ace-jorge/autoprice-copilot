# Phase 10 — Coordinator decision on the plan

> Coordinator: Claude Code (`--agent coordinador`). Date: 2026-11-27.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-10/01-plan.md`, `docs/flujo/fase-10/02-revision-antigravity.md`, `docs/flujo/fase-9/03-decision.md` (format and precedent), `src/autoprice_copilot/data/kagglex_cohort4.py`, `src/autoprice_copilot/schema.py`, `src/autoprice_copilot/data/storage.py`, `scripts/download_data.py`, `tests/test_data_kagglex_cohort4.py`, `docs/DATOS.md` (mapping section), `gh issue view 20/21` and `gh pr view 24`.

## 1. Verdict

**APPROVED WITH CHANGES.**

The plan fixes the data where it enters the app (the source's mapping module in `data/`), so the price model, the search tool, MCP and the API all get correct makes at once, and the dependency rules are not touched. Both rules can be explained in one sentence and tested. Neither one adjusts a value: a row is rejoined only when the source's known formatting error is unambiguous, and in every other case it is skipped or discarded, counted and logged. The plan measures alternatives on the real dataset, it states what the rule cannot catch, and it does not sell a metrics improvement that is not there. For the live evaluation it uses the same procedure as phase 9: replay first, criteria written before running, and stop if the default provider flips. Zero cost (only the NIM and Gemini free tiers), offline tests, and no new dependency or contract.

The changes are: the blocking test fix (B1); a type guard and a whole-word comparison in the rejoin (R1); `docs/DATOS.md` fully consistent and with the per-make list the spec asks for (R2); the train-only and split-counting reasoning written down, plus a deterministic home make (R3); a cleaner baseline control (O1, which replaces the confounded one); and accurate README wording (O2).

### What I verified myself (read-only, throw-away script over `data/listings`)

| Claim | Check | Result |
|---|---|---|
| 54,273 listings (43,418 / 10,855) | `load_listings` per split | **Confirmed** |
| 2,183 rows rejoined; 26 skipped (6 split makes without their second word + 20 "reverse" rows) | First word of `model` vs. `{"Land": "Rover", "Alfa": "Romeo", "Aston": "Martin"}` | **Confirmed.** Skipped: Land 4, Alfa 2; reverse: Rover 16 (11 makes), Romeo 3 (Audi, Ford, Honda), Martin 1 (Dodge) |
| 619 wrong-make rows (475 / 144) with R=5 / N=5 over both splits | Counter of `(model, make)` after the rejoin | **Confirmed.** 38 makes affected (Ford 91, Chevrolet 57, BMW 52, ...). "Mazda + Santa Fe SE" and "Dodge + Sprinter 2500" are discarded |
| Counting over `train` only: 612, "23 rows change" | Same rule, counts from `train` only | **Confirmed:** 15 rows discarded only under both splits, 8 only under train-only |
| B1: `download_listings` cannot relax the 5 % guard | `kagglex_cohort4.py`, lines 156–159 | **Confirmed.** A ~20-row fixture with one skipped row per split goes above 5 % and raises `TooManyInvalidRowsError` |
| R1: a `None` brand or model would crash `map_rows` | `map_row` passes `raw.get("brand")` straight to `CarListing`; `map_rows` catches only `ValueError`/`TypeError` | **Confirmed.** `None.partition(...)` raises `AttributeError`, which is not caught. An empty remainder ("Land" + "Rover") is already rejected by the schema (`NonEmptyStr`, `min_length=1`), so it needs a test, not new code |
| R3: ties for the home make | Discarded rows with two or more dominant makes at the same top count | **0 on the real data.** Deterministic tie-breaking only protects the logs; it costs one sort key |
| #20 and #21 closed by accident | `gh issue view`, `gh pr view 24` | **Confirmed.** Both closed when PR #24 was merged (its body: "Phase 10 fixes #21 and phase 11 fixes #20") |
| Baseline on `main` | `uv run pytest` / `ruff check .` / `ruff format --check .` / `lint-imports` | 518 passed / all checks passed / 97 files formatted / 34 contracts kept, 0 broken |

## 2. Reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| **B1.** Test 10 fails under the 5 % guard; add `max_skipped_fraction` to `download_listings` | **Accepted (the parameter, not the alternative)** | Verified. The parameter mirrors `map_rows`' existing signature, keeps the production default at 5 %, and lets the end-to-end test cover the skipped rows. Dropping those rows from the fixture would leave the download path untested for the very rows this phase adds |
| **R1.** Type guard, whitespace, whole-word comparison, empty remainder | **Accepted, trimmed** | The type guard is a real crash (`AttributeError` escapes `map_rows`). The whole-word comparison (`split(maxsplit=1)`, first word `==` second word) is what the plan means by "starts with the second word", and it avoids "Martini". **No new `ValueError` for the empty remainder:** pass the empty model to `CarListing` and the schema rejects it, as it does today. One test is enough. KISS: the schema already owns "non-empty" |
| **R2.** `docs/DATOS.md`: fix the `model` row and the "Invalid rows" paragraph; add the per-make breakdown | **Accepted** | `docs/PROYECTO.md`, phase 10: "list every affected make and how many rows each case touches". That belongs in the permanent data document, not only in `04-implementacion.md`. "As is" and "no row was discarded" would contradict the new section in the same file |
| **R3.** The 15 / 8 breakdown; the split-counting rationale (`load_all_listings`); deterministic tie-breaking and a tie test | **Accepted, kept short** | The 15 / 8 numbers and the reasons go in one or two sentences in `docs/DATOS.md` and in the explanation, not a new table. The rationale is as follows. No price is used, so the target does not leak. Validation features are used to count, which is acceptable for a source-cleaning rule that is fixed before training. And the app serves both splits together (`load_all_listings`), so one rule for the whole source keeps a listing in or out whichever split it landed in. Tie-breaking: when several makes dominate, choose the home make by `(count, name)`. There are 0 ties on the real data, so this only keeps the logs stable. The 5-vs-5 case is one more parametrized case in test 6 |
| **O1.** Old and new models compared on the unchanged validation rows | **Accepted, and it replaces the plan's control in decision 5** | The plan's control (the old model on the new validation set) is confounded by the rename, and the plan says so itself. Comparing both models on the same unchanged cars removes that confound with the same throw-away script. One control instead of a flawed one plus a caveat. The `estimate_price` control (a′, retraining without 498 random rows) stays: it answers a different question |
| **O2.** README wording: 26 + 619 | **Accepted** | "Rows whose model belongs to another make are discarded (645 rows)" is false for 6 of them. One accurate phrase |
| Q1: reopen #21 and #20 | **Accepted** | See section 3 |
| Q2: R=5 / N=5 over both splits | **Accepted, with R3** | See section 3 |

## 3. Answers to the developer's questions

1. **Reopen #21 and #20: yes, both, at the start of the implementation.** Use `gh issue reopen 21` and `gh issue reopen 20`, each with a one-line comment: "Closed by the keyword in PR #24's body; planned for phase N". This is administrative, not phase 11 work. Without it, `Fixes #21` closes nothing, and both READMEs list a closed issue (#20) as a known open issue. Record both commands and their output in `04-implementacion.md`.
2. **R=5 / N=5 counted over both splits: yes.** The rule catches all four examples of the issue. No real car was found among the discarded rows, and the sensitivity table is flat around these values. Precision before recall is the right default for a rule that has to be defended row by row. Keep the two thresholds as module constants: they describe this source's noise, like `MISSING_FUEL_MARKERS`, not a deployment setting. This is a correct reading of "configuration over code", and the plan already justifies it.

### My own notes (no reviewer comment, but binding)

- **The 20 "reverse" rows** ("Ford" + "Rover LR2 Base") are counted in `rows_skipped` (they fail to map), not in `rows_discarded`. I accept this because it reuses the existing path (KISS). But `docs/DATOS.md` must say clearly which counter each case goes to: 26 skipped = 6 + 20; 619 discarded.
- **Function size:** `discard_wrong_make_listings` is "~40 lines" in the plan. Split it into small helpers (count, find the home make, filter one split) so each one stays at about 30 lines or fewer (clean-code guide).

## 4. Instructions for the developer

1. Branch `fase-10-data-quality` from `main`. The first commit includes `01-plan.md`, `02-revision-antigravity.md` and this `03-decision.md`.
2. Before writing code, run `gh issue reopen 21` and `gh issue reopen 20`, each with the one-line comment from section 3. Paste the commands and their output in `04-implementacion.md`.
3. `download_listings(revision: str = REVISION, max_skipped_fraction: float = MAX_SKIPPED_FRACTION)` forwards the value to `map_rows`. `scripts/download_data.py` keeps calling it with no arguments (B1).
4. The rejoin in `map_row`: if `brand` or `model` is not a `str`, pass it unchanged to `CarListing`, so the existing `ValidationError` path is used. Otherwise strip both and compare the **first word** of the model (`split(maxsplit=1)`) with `==`. Do not add a new error for an empty remainder; the schema rejects it. Add tests for `raw_row(model=None)` (skipped, no `AttributeError`), `raw_row(brand="Land", model="Rover")` (skipped) and `raw_row(brand="Aston", model="Martini Edition")` (skipped as a split make without "Martin", not rejoined) (R1).
5. `discard_wrong_make_listings` runs after the rejoin, counts over both splits, never reads `price`, and returns `MappingResult`s with `rows_discarded`. When several makes dominate, the home make is chosen by `(count, name)`. It is split into helpers of about 30 lines or fewer each. Logging: one `INFO` total per split and one `DEBUG` line per discarded row (make, model, home make, both counts).
6. Test 6 gets one more parametrized case: 5 rows of make A + 5 rows of make B with the same model text → neither row is discarded (R3). Tests 1–11 and the `test_tools_listings.py` test are as planned. The new tests are committed first, and their failing output on the old code is pasted in `04-implementacion.md`.
7. `scripts/download_data.py` logs `discarded=` next to `read`, `mapped` and `skipped` for each split.
8. `docs/DATOS.md` (R2, R3, O1):
   - The `brand` and `model` rows of the mapping table describe the rejoin. The "Invalid rows" paragraph gives the new counts and says which counter each case goes to (26 skipped = 6 + 20, under the 5 % guard; 619 discarded by the wrong-make rule, outside the guard).
   - A new section "Data quality (phase 10, issue #21)" with the following: **one per-make table** (make | rows rejoined | rows skipped | rows discarded, only the affected makes); the rule in one sentence; the sensitivity table; the doubtful rows checked by hand; what the rule cannot catch; the probable cause, written as a hypothesis; the split-counting reasons and the 612 / 15 + 8 train-only comparison in one or two sentences; and how to reproduce the counts.
   - Baseline metrics for phase 1 and phase 10 side by side, with the row counts, and the "How to read them" numbers re-measured. **The control is O1:** the old and new models evaluated on the same unchanged validation rows (without renamed and discarded rows), and the plan's confounded control is dropped.
   - One sentence on how to update a local copy (`download_data.py` + `train_price_model.py`).
9. Evaluation run 4 as in decision 6 of the plan: archive run 3 with `git mv` plus an English `README.md`; check that the tool schemas and the system prompt are byte-identical to `dbb5abe` (**stop if they differ**); then replay (a) and confirm that it first reproduces run 3's recorded outputs; then the control (a′) with a fixed seed; then the live run on the free tiers only; then (b)–(d), with the same manual-review scope as run 3. **If `DEFAULT_PROVIDER` would flip, or a model ID is gone, stop and ask.** If a daily limit is hit, continue the next day with the same command and say so in the report.
10. `docs/EVALS.md`: label, do not rewrite, as in phase 9 (decision 6 of the plan).
11. READMEs (both, kept in sync): remove #21 from "Known issues"; keep #7, #16 and #20. In "About the data": "split makes are rejoined and 645 inconsistent rows (1.2 %) are discarded", with a link to the data-quality section (O2). Update the run 4 sentence and the dates.
12. The live question through `scripts/ask.py` or `POST /chat` with Gemini, as planned: paste the `search_similar_listings` call and its result, with no keys and with paths as `<path-to-repo>`.
13. `docs/explicaciones/fase-10.md` in plain Spanish, with "Arquitectura y principios en esta fase". It must explain the following: why the error is fixed in `data/` and not in the tool; why a rejoined row is a repair and a discarded row is not an adjustment; why the full model text is used and not the first word; ratio versus share; precision before recall; and why a retrained model gives different numbers for the same car.
14. Before the PR: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` (34 contracts kept) all pass. The PR to `main` contains `Fixes #21` (after the reopen) and, under "Known issues", #7, #16 and #20 without `Fixes`.

## 5. Out of scope

- Any change to `schema.py`, including splitting `model` into `model` + `version`.
- Fixing the make of a wrong-make row, or guessing the make of the 26 skipped rows.
- Any change to `tools/`, `pricing/` (only retraining), `agent/`, the system prompt, `config.py`, `wiring.py`, `rag/` or the RAG index.
- A generic `data/quality.py` module, a configurable quality framework, an automatic detector of split makes, or a second guard for discarded rows.
- Using `accident` / `clean_title`, filtering price outliers, or tuning the baseline.
- A data-version check for old local Parquet files (risk 6 is documented, not coded).
- Spelling variants in `search_similar_listings` (#20, phase 11), #7 and #16.
- Editing `evals/preguntas.yaml`, a case filter in `run_evals.py`, the `nvidia_nim-thinking` variant, "Examples where they differ" and "Spanish quality".
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
