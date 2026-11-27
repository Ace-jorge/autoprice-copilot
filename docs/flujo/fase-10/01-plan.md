# Phase 10 — Plan: kagglex data quality (issue #21)

> Author: developer (Claude Code). Status: pending review.
> Sources: `CLAUDE.md`, `docs/PROYECTO.md` (phase 10 row), issue #21, `docs/flujo/fase-9/*` (format, evaluation run 3 and its precedents), `docs/DATOS.md`, `docs/EVALS.md` (section list, "Run 3"), the code of `data/kagglex_cohort4.py`, `data/storage.py`, `pricing/baseline.py`, `tools/listings.py`, `scripts/download_data.py`, `scripts/train_price_model.py`, `Dockerfile`, `tests/conftest.py`, `tests/test_data_kagglex_cohort4.py`, `tests/fixtures/kagglex_cohort4_sample.csv`, `evals/preguntas.yaml`, `evals/results/*.jsonl`, `README.md`, `README.es.md`, and the GitHub issues (`gh issue list --state open`: #16, #7; `gh issue view 20/21`).
> Local paths written as `<path-to-repo>`.

## Objective

Close issue #21. In the kagglex dataset, two-word makes are split between `make` and `model` ("Land" + "Rover Range Rover ..."), so a request for a "Land Rover" finds 0 listings; and some rows carry a model of another make ("Mazda" + "Santa Fe SE"), which pollute the training data of the price model and the odd search. The phase repairs the split makes and discards the wrong-make rows **in the mapping in `data/`**, with rules that can be explained and tested, counted and logged, and never adjusts a value so that a row passes. Then it updates `docs/DATOS.md`, retrains the baseline, updates its metrics, and re-runs the evaluation to report what changed.

| Deliverable | Technology from the job opening | What it is |
|---|---|---|
| Rejoin of two-word makes and wrong-make filter in `data/kagglex_cohort4.py` | Data (Hugging Face), Python | Two explainable rules in the source mapping, with counts and logs |
| Tests on `tests/fixtures/` and in-memory rows | Python, testing | The rules, their limits, and the end-to-end effect ("Land Rover" is found) |
| Baseline retrained + metrics before/after | ML | `docs/DATOS.md` updated, with a control experiment to read the change honestly |
| Deterministic replay + evaluation run 4 | LLM evaluation, NVIDIA NIM, Gemini | Same conditions as run 3, criteria written before running |
| `docs/DATOS.md`, READMEs, `docs/explicaciones/fase-10.md` | — | Data-quality section with counts; #21 leaves "Known issues"; plain-Spanish explanation |

This is a maintenance phase: no new feature, no change to the schema, the tools, the agent, the system prompt or the dependency rules.

## Inherited items and open issues

| Issue | What this plan does |
|---|---|
| **#21** kagglex data quality: split two-word makes and wrong-make rows (`bug`) | **The topic of this phase.** Fixed in `src/autoprice_copilot/data/kagglex_cohort4.py` (decisions 1–3), documented in `docs/DATOS.md` (decision 5). The PR uses `Fixes #21`. **Note:** the issue is **closed** today. PR #24 (`docs(spec): maintenance phases 10 and 11`) had the body "Phase 10 fixes #21 and phase 11 fixes #20", and GitHub closed both issues by keyword when it was merged. Question 1. |
| **#20** `search_similar_listings` misses spelling variants (`enhancement`) | Not included: phase 11. It was closed by the same keyword accident (question 1). It stays in the READMEs' "Known issues". |
| **#7** MCP server startup close to the 30 s timeout (`enhancement`) | Not included. `docs/PROYECTO.md` says it stays open as a documented known issue with no phase. |
| **#16** `search_docs` query varies between runs (`enhancement`) | Not included, same as #7. It matters here only as a known source of noise when comparing run 4 with run 3 (decision 6, risk 2). |

## Investigation (done while writing this plan, read-only)

The spec asks to investigate first. Throw-away scripts in the scratch directory, run against the local dataset (`data/listings`, 54,273 listings at the pinned revision `03b105ba`, 53 makes, both splits). They are repeated formally in `04-implementacion.md`, with the scripts and outputs pasted.

### 1. Two-word makes split between `make` and `model`

For each make I measured how often the model starts with the same word. A make whose model **always** starts with the same word is a split make:

| Raw make | First word of the model | Rows (train / validation) | Rows that do **not** start with that word |
|---|---|---|---|
| `Land` | `Rover` | 1,991 (1,579 / 412) | 4: "F-PACE 35t Premium", "XK8 Base", "Commander Sport" (train), "Tahoe LT" (validation) |
| `Alfa` | `Romeo` | 142 (111 / 31) | 2: "488 GTB Base", "Ghibli S Q4" (train) |
| `Aston` | `Martin` | 50 (37 / 13) | 0 |

- Those are the only three. The other makes with a first word in ≥ 90 % of their rows all have a real model name there: `Tesla` + "Model" (99 %, "Model 3"), `Rivian` + "R1S" (100 %), `Saturn` + "Sky" (91 %), and makes with 4 rows or fewer (`Suzuki` "SX4", `Maybach` "Type 57", `Lucid` "Air", `Bugatti` "Veyron", `Plymouth` "Prowler"). Every other make is at most 77 % (`McLaren` + "570S").
- The other direction also happens: **20 rows of other makes have a model that starts with the second word of a split make** ("Ford" + "Rover LR2 Base", "Audi" + "Romeo Giulia Base", "Dodge" + "Martin ..."): 16 "Rover", 3 "Romeo", 1 "Martin" (exact list in `04-implementacion.md`). No make in the dataset has a real model that starts with "Rover", "Romeo" or "Martin".
- After the rejoin, no model is left empty (checked).

### 2. Rows with a model of another make

The dataset card does not document the origin (`docs/DATOS.md`), and the data is probably synthetic (KaggleX). The pattern fits that: the same full model text, **trim included**, appears hundreds of times under its real make and once or twice under random makes:

| Model text | Rows per make |
|---|---|
| "Camaro 2SS" | Chevrolet 414, RAM 1, Porsche 1, Toyota 1 |
| "ES 350 Base" | Lexus 162, Mercedes-Benz 3, Acura 1 |
| "IS 250 Base" | Lexus 115, Ford 1, Mazda 1 |
| "Cayenne Platinum Edition" | Porsche 32, BMW 1 |
| "Santa Fe SE" | Hyundai 17, Mazda 1, Toyota 1 |

473 distinct model texts appear under more than one make. I compared three candidate rules (decision 2 has the full reasoning):

| Rule | Rows discarded | Problem |
|---|---|---|
| **Same full model text, another make has ≥ 5 rows and ≥ 5× this make's rows** (chosen) | **619** (475 train / 144 validation), 559 distinct make/model pairs | Misses wrong rows whose text is unique (see "what it cannot catch" below) |
| Same **first word** of the model, dominant make ≥ 90 % and ≥ 10 rows | 627 | **Discards real cars:** Dodge "Grand Caravan" (first word "Grand" belongs to Jeep's Grand Cherokee), Lincoln "LS V8" (Lexus LS), Lincoln "Continental Reserve" (Bentley Continental), Chevrolet "1500 Cheyenne" (RAM 1500): 69 rows that the chosen rule keeps, most of them real |
| Same full model text, dominant make ≥ 90 % of its rows | 506 | Misses "Mazda + Santa Fe SE" (Hyundai has 17 of 19 = 89 %), one of the issue's own examples |

Sensitivity of the chosen rule (ratio R, minimum rows N of the home make): R=3/N=3: 669 · R=3/N=5: 636 · **R=5/N=5: 619** · R=5/N=10: 546 · R=10/N=any: 533. All four examples of the issue are discarded with R=5/N=5. Computing the home make over `train` only instead of both splits changes 23 rows (612 instead of 619).

**Doubtful rows checked by hand.** The chosen rule discards "Dodge Sprinter 2500" (1 row, year 2001) and "GMC Suburban 2500 LS" (2 rows, 2004 and 2006). Dodge sold the Sprinter in the US from 2003 and GMC stopped using the Suburban name after 1999, so these rows are wrong too: the synthetic generator mixes years as well. I found no row the rule discards that looks like a real car.

**What it cannot catch.** A wrong row whose exact model text does not appear under its real make (for example, 79 make/model pairs appear only once in the whole dataset), or whose home make has fewer than 5 rows ("Niro Plug-In Hybrid EX Premium": Kia 3, Nissan 2). Those stay, and `docs/DATOS.md` says so. Precision first: a discarded real car is worse than a kept wrong row, because the rule must be defensible row by row.

### 3. Impact

- **Total:** 26 rows rejected by the split-make rule + 619 wrong-make rows = **645 rows (1.19 %)**: 54,273 → 53,628 (`train` 43,418 → 42,920, `validation` 10,855 → 10,708). 2,183 rows get their make rejoined.
- **Searches** (`search_similar_listings`, run over all 1,922 realistic requests built from the dataset's makes and the first one and two words of each model, as in phase 9): **42 requests go from 0 matches to > 0** (every Land Rover, Alfa Romeo and Aston Martin request); **16 requests lose matches**, all of them odd combinations that only existed because of wrong rows ("Ford Tundra" 7 → 1, "Cadillac Sierra" 3 → 1, "Chevrolet 1500" 659 → 656). No other request changes. So for a user, the visible effect is the two-word makes; the wrong-make rows mainly hurt the **training data**.
- **Baseline metrics** (validation split; both models trained by the throw-away script with the project's own `BaselinePriceModel.train`, which is deterministic: retraining on the old data gives byte-identical estimates):

  | | Train / validation rows | MAE (USD) | R² | Range coverage |
  |---|---|---|---|---|
  | Today | 43,418 / 10,855 | 14,863 | 0.120 | 79.6 % |
  | After the fix | 42,920 / 10,708 | 14,916 | 0.119 | 79.7 % |

  The metrics do not move in a meaningful way, and that is expected: 1.2 % of rows, most of them in common models. The goal is correct data, not a better number; the report says so instead of selling an improvement.
- **Evaluation run 3, replayed** with the exact arguments recorded in `evals/results/*.jsonl`: **0 of 24** `search_similar_listings` calls change (no evaluated case asks for a two-word make or a wrong-make combination). The **39 valid `estimate_price` calls all change**, because the model is retrained: median shift 7.9 %, maximum 23 % (`moneda-huracan-pesos`, Lamborghini Huracán, 133,859 → 164,696 USD). Decision 6 adds a control experiment to tell whether such shifts come from the cleaning or would happen with any retraining on a slightly different set.

### 4. Probable cause (hypothesis, not verified)

The split matches a scraper that took the first word of the car's name as the make ("Land Rover Range Rover ..." → "Land" + "Rover Range Rover ..."); the wrong-make rows match a synthetic generator that sampled `brand` and `model` with some independence. Neither is documented on the dataset card, so `docs/DATOS.md` writes it as a hypothesis.

## Files

### Modified

| File | What it is for |
|---|---|
| `src/autoprice_copilot/data/kagglex_cohort4.py` | Rejoin of known two-word makes in `map_row`; rejection of split-make rows that cannot be rejoined; new `discard_wrong_make_listings` applied across both splits in `download_listings`; `MappingResult` gets a `rows_discarded` count (decisions 1–3) |
| `scripts/download_data.py` | Log the new count per split next to `read`, `mapped` and `skipped` |
| `tests/test_data_kagglex_cohort4.py` | New tests for both rules and the end-to-end download (decision 4). Existing tests unchanged |
| `tests/test_tools_listings.py` | One new test: a raw "Land" + "Rover Range Rover ..." row, mapped with `map_row`, is found by a "Land Rover" / "Range Rover" request (the user-visible bug of the issue). Existing tests unchanged |
| `docs/DATOS.md` | Rows mapped and discarded, the mapping rule for `brand`, a new "Data quality (phase 10)" section with the counts of the investigation, the rule, its sensitivity and what it cannot catch; baseline metrics updated with a before/after table (decision 5) |
| `evals/results/gemini.jsonl`, `evals/results/nvidia_nim.jsonl` | Run 4 records (decision 6) |
| `docs/EVALS.md` | Generated block rebuilt from run 4, manual corrections redone, new section "Run 4 (phase 10, after the #21 data fix)", labels on run-3 parts (decision 6) |
| `README.md`, `README.es.md` | Remove #21 from "Known issues"; one sentence in "About the data" pointing to the data-quality section; one sentence on run 4 in "Evaluation" and the dates in "Tested live vs. with mocks" (decision 7) |

### Created

| File | What it is for |
|---|---|
| `tests/fixtures/kagglex_cohort4_quality_sample.csv` | Small raw sample (~20 rows, copied from real rows of the dataset with their ids): split makes, split-make rows that cannot be rejoined, wrong-make rows, a home make with enough rows, and real cars that share a first word ("Grand Caravan" / "Grand Cherokee"). Used only by the new tests, so the existing 30-row sample and the many tests built on it stay as they are |
| `evals/results/run-3/` (`gemini.jsonl`, `nvidia_nim.jsonl`, `README.md`) | Run 3 archived with `git mv`, like `run-1/` and `run-2/`; `README.md` in English |
| `docs/explicaciones/fase-10.md` | Plain-Spanish explanation, with "Arquitectura y principios en esta fase" |
| `docs/flujo/fase-10/04-implementacion.md` | Implementation report with the throw-away scripts and their outputs (in `/fase-implementa`) |

### Not modified (on purpose)

`schema.py` (no new field), `tools/` code (the matching already works once the make is right: "Land Rover" → `{"land", "rover"}`), `pricing/` (same algorithm, only retrained), `agent/`, the system prompt, `config.py`, `wiring.py`, `rag/` and the index (the documents do not depend on the listings), `evals/preguntas.yaml`, `scripts/run_evals.py`, `Dockerfile` (it already runs `download_data.py` and `train_price_model.py` at build time, so a rebuilt image gets the fix), `tests/fixtures/kagglex_cohort4_sample.csv`, `docs/explicaciones/fase-1.md` (historical: it explains the phase-1 metrics as they were), `pyproject.toml` (no new dependency or contract), `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/`, `.agents/`.

## Technical decisions

### 1. Rejoin of known two-word makes, inside `map_row`

```python
# Raw first word of the make -> full make. Only the three found in the investigation.
TWO_WORD_MAKES = {"Land": "Land Rover", "Alfa": "Alfa Romeo", "Aston": "Aston Martin"}
```

- If `brand` is one of the keys and `model` starts with the second word ("Rover", "Romeo", "Martin"), the make becomes the full name and that word is removed from the model: "Land" + "Rover Range Rover 5.0L Supercharged" → "Land Rover" + "Range Rover 5.0L Supercharged". This is a repair of a known formatting error of the source, which the spec asks for ("rejoin known two-word makes"); no information is added or lost.
- If `brand` is one of the keys but the model does **not** start with the second word ("Land" + "Tahoe LT"), the row is rejected with a `ValueError` ("make 'Land' without 'Rover' at the start of the model"). We cannot know whether the make or the model is wrong, so the row is not adjusted.
- If the model starts with one of those second words but `brand` is another make ("Ford" + "Rover LR2 Base"), the row is rejected the same way: the model belongs to a Land Rover.
- Rejecting with `ValueError` reuses the existing path of `map_rows`: the row is skipped, counted in `rows_skipped`, logged with its id and reason, and it counts toward the 5 % guard (26 rows, 0.05 %).
- Exact, case-sensitive words: the mapping is for a pinned revision whose values are known; the tests pin them.

Discarded:
- **Making the tool tolerate split makes** (searching "Land Rover" across make + model): the issue allows it, but it leaves the price model trained with the make "Land" and every other consumer of the data (MCP, API, Radar later) with the wrong make. The error is in the data, so it is fixed where the data enters the app (`docs/PROYECTO.md`: "Changing the data source = writing a new mapping, nothing else"). SOLID S / separation of concerns.
- **Detecting split makes automatically** (any make whose model always starts with the same word): it would also "rejoin" Rivian + "R1S" and break Tesla's "Model 3". An explicit table of three makes, backed by the investigation, is simpler and cannot surprise.
- **Rejoining the 26 rows that cannot be rejoined by guessing** (for example, moving "Ford" + "Rover LR2 Base" to Land Rover): that is adjusting a value so that the row passes, which the spec forbids.

### 2. Wrong-make rows: same full model text, much more frequent under another make

```python
# A row is discarded when another make has at least HOME_MAKE_MIN_ROWS rows with exactly
# the same model text and at least HOME_MAKE_MIN_RATIO times as many as this row's make.
HOME_MAKE_MIN_ROWS = 5
HOME_MAKE_MIN_RATIO = 5
```

- The rule in one sentence (the one `docs/DATOS.md` and the explanation will use): *"If exactly the same model text, trim included, appears at least 5 times under another make, and at least 5 times more often than under this make, the row is discarded."*
- **Full text, not the first word:** a trim text such as "Santa Fe SE" or "IS 250 Base" identifies a car. A first word does not: "Grand" is Jeep's Grand Cherokee and Dodge's Grand Caravan; "LS" and "Continental" are real names of two makes each. The first-word rule would discard 69 more rows, most of them real cars (investigation 2).
- **Ratio and minimum, not a share:** a share threshold (≥ 90 %) misses "Mazda + Santa Fe SE" (89 %), one of the issue's examples, because a second wrong row (Toyota) lowers the share. A ratio compares each make with the home make on its own.
- **5 and 5:** the smallest values for which all four examples of the issue are discarded and the sensitivity table flattens (R=5/N=5 and R=5/N=3 give the same 619 rows). The constants are named, with the *why* in a comment. They stay in the module, not in `config.py`: they describe this source's noise, like `MISSING_FUEL_MARKERS`, and changing them means re-documenting `docs/DATOS.md`, not a deployment setting.
- **Counted over both splits together:** the rule uses only make and model texts, never the price, so using the validation rows to count does not leak the target. One count for the whole source also keeps one listing in or out regardless of the split it landed in. Counting on `train` only changes 23 rows; the report says so.
- **Counted and logged:** `download_listings` returns, per split, how many rows were discarded; `scripts/download_data.py` logs it. Each discarded row is logged at `DEBUG` (make, model, home make, counts), and one `INFO` line per split gives the total, so a normal download does not print 619 lines but nothing is hidden.
- **Applied after the rejoin**, so "Land Rover" counts as one make and its "Range Rover ..." texts are compared correctly.
- **Not part of the 5 % guard:** that guard exists to catch a broken mapping (rows that fail to parse). A rule that removes too much would show in the logged count, the tests and `docs/DATOS.md`. Adding a second guard for one number known in advance is YAGNI.

Code shape (in the module, ~40 lines): `discard_wrong_make_listings(results: dict[str, MappingResult]) -> dict[str, MappingResult]` builds one `Counter` of `(model, make)` over all splits, finds the home make of each model text, filters each split and returns new `MappingResult`s with `rows_discarded`. `download_listings` calls it after mapping both splits. `map_rows` does not change its contract.

Discarded:
- **First-word rule, share rule:** investigation 2 and the bullets above.
- **A hand-written list of models per make:** 1,800 model texts, a maintenance burden, and it would encode my knowledge of cars instead of a rule anyone can re-run.
- **Fixing the make of a wrong row** (moving "Mazda + Santa Fe SE" to Hyundai): adjusting a value; we do not know whether the price came with the make or the model.
- **A generic `data/quality.py` module:** only one source exists; a rule written for its synthetic noise belongs to its mapping module. If Radar's data needs a similar rule, it can be moved then. YAGNI.

### 3. `MappingResult` and the stored data

- `MappingResult` gains `rows_discarded: int = 0` (a default, so `map_rows` and its existing tests do not change). `rows_skipped` keeps meaning "failed to map" (now including the 26 split-make rows).
- The Parquet files keep the same columns; only the rows and the `make`/`model` values of 2,183 rows change. `storage.py` does not change. A local copy is updated with `uv run python scripts/download_data.py` and `uv run python scripts/train_price_model.py` (the RAG index does not need a rebuild). `docs/DATOS.md` and the PR say so.

### 4. Tests (offline, no download)

In `tests/test_data_kagglex_cohort4.py`, arrange-act-assert, behavior names. Unit cases use the existing `raw_row(...)` helper; the end-to-end case uses the new fixture.

1. `test_map_row_rejoins_known_two_word_makes` (parametrized): Land/Rover, Alfa/Romeo, Aston/Martin → full make and the model without the second word.
2. `test_map_rows_skips_a_split_make_without_its_second_word`: "Land" + "Tahoe LT" is skipped, counted and logged with its id.
3. `test_map_rows_skips_a_model_that_starts_with_the_second_word_of_another_make`: "Ford" + "Rover LR2 Base" (and "Audi" + "Romeo Giulia Base").
4. `test_real_model_names_that_start_like_a_make_are_kept`: Tesla "Model 3 Long Range" and Rivian "R1S ..." are untouched (guards against a too-broad rejoin).
5. `test_wrong_make_row_is_discarded_when_the_home_make_dominates`: 5 Hyundai "Santa Fe SE" + 1 Mazda "Santa Fe SE" → the Mazda row is discarded, the Hyundai rows are kept, the count is 1.
6. `test_wrong_make_row_is_kept_when_the_evidence_is_weak` (parametrized): the home make has 4 rows (below the minimum); the ratio is below 5 (Kia 13, Hyundai 3).
7. `test_only_the_full_model_text_is_compared`: many Jeep "Grand Cherokee Limited" rows do not discard a Dodge "Grand Caravan SE".
8. `test_wrong_make_rows_are_counted_across_splits`: home rows in `train`, the wrong row in `validation` → discarded from `validation`, counted there.
9. `test_discarded_rows_are_logged`: one `INFO` total per split, the row details at `DEBUG`.
10. `test_download_listings_repairs_the_quality_sample` (with the new fixture and `load_dataset` monkeypatched, like the existing download test): exact expected `listings`, `rows_skipped` and `rows_discarded` per split, and the rejoined makes.
11. `test_sample_fixture_has_no_quality_problems`: the existing 30-row sample goes through `download_listings` with 0 skipped and 0 discarded (it is the base of many other tests; this proves the phase does not change them).

In `tests/test_tools_listings.py`: `test_two_word_make_from_the_source_is_found`: a raw "Land" + "Rover Range Rover Sport HSE" row, mapped with `map_row`, is found by `make="Land Rover", model="Range Rover Sport"`. On the old code it gives 0 matches.

The tests are committed first and the report pastes their failing output on the old code, as in phase 9. Nothing external to mock except `load_dataset`, which is already monkeypatched in the existing test.

### 5. `docs/DATOS.md` and the retraining

- "Listings dataset" table: rows mapped and discarded per split; "53 brands" stays true (Land, Alfa and Aston become their full names); the `brand` row of the mapping table points to the rejoin.
- New section **"Data quality (phase 10, issue #21)"**: the two problems with the counts of the investigation (the tables above), the probable cause as a hypothesis, both rules in plain words, the sensitivity table, the doubtful rows checked by hand, what the rule cannot catch, and how to reproduce the counts.
- **Baseline metrics:** re-run `scripts/train_price_model.py`; the metrics table shows phase 1 and phase 10 side by side, with the row counts, because the validation set itself changed. The "How to read them" bullets are re-measured where they quote numbers (top 1 % share of squared error, R² without the top 1 %, log R², median absolute error) with the same one-off diagnosis as phase 1, and the range quantiles are updated.
- **Control for reading the metrics** (pasted in `04-implementacion.md`, one line in `docs/DATOS.md`): the old model (trained on the old `train`) evaluated on the **new** `validation`. Caveat written next to it: the old model has never seen the make "Land Rover", so part of its error on those rows is the rename, not the cleaning.

### 6. Re-running the evaluation: run 4, compared with run 3

**Procedure** (the phase 9 procedure, so runs stay comparable):

1. Archive run 3 with `git mv evals/results/{gemini,nvidia_nim}.jsonl evals/results/run-3/`, plus a `README.md` in English in the style of `run-2/README.md`.
2. Before running, check that the tool schemas sent to the LLM and the system prompt are byte-identical to run 3 (commit `dbb5abe`), with the same throw-away script as phase 9. If they differ, **stop** and report it. Nothing in `tools/` or `agent/` changes in this phase, so they must be identical.
3. Run with the retrained model and the new listings: `uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10`, then `uv run python scripts/run_evals.py --report`.
4. Manual review with run 3's scope: every flagged turn, every turn with the wrong tool, invalid arguments, or no citation when one was due, and all 6 answers of `moneda-huracan-pesos`.

**Criteria, written before running** (what "report what changed" means):

- **(a) Deterministic replay, the main evidence.** Every `search_similar_listings` call recorded in run 3 and run 4 through the old listings and the new ones (expected for run 3: 0 of 24, already measured); every valid `estimate_price` call through the old and the retrained model, with the old and new estimate and the % change per case (preliminary for run 3: 39 calls, median 7.9 %, max 23 %). First, replaying with the old data must reproduce the recorded outputs of run 3, so the replay is faithful.
- **(a′) Control experiment for the estimates.** Retrain on the **old** `train` minus 498 random rows (the same number the fix removes, fixed seed) and replay the same `estimate_price` calls. If the shifts are of the same size, they are normal retraining variance of a tree ensemble, not something specific to the cleaning; if the cleaning moves an estimate much more than the control (for example the Huracán), the report names it and checks which discarded rows were near that car (same make, model or year). Either way it is reported, not explained away.
- **(b) Live metrics per provider:** a table run 3 vs. run 4 with every metric of the generated block and its delta.
- **(c) Per case:** every case whose outcome differs between run 3 and run 4 in any repetition, explained by reading its turns: either it involves a tool result changed by the fix (criterion a), or it is LLM variability. A change that criterion (a) cannot explain and that repeats in all 3 repetitions is reported as a finding.
- **(d) Default provider:** the decision rule of `docs/EVALS.md` is re-applied to run 4. If it gives `DEFAULT_PROVIDER=gemini` again, one paragraph says so. **If it flips, I stop** and write it under "Risks and open questions" in `04-implementacion.md`.

**`docs/EVALS.md`** (the phase 9 labelling, not rewriting): the header says the generated block is run 4; "Manual corrections" is redone for run 4 and the current "Manual corrections (run 3)" text is kept under a short "Run 3 notes" subsection next to "Run 2 notes"; the "Run 3" section stays as it is; a new section "Run 4 (phase 10, after the #21 data fix)" holds criteria (a)–(d); "Decision" keeps its text with a label saying which run it was last re-applied to; "Known limitations" labels run-specific counts. "Run 1", "Examples where they differ (run 2)" and "Spanish quality (run 2)" do not change.

Discarded:
- **Not re-running the evaluation, since the replay shows 0 search changes:** the spec asks for it, and the estimates do change for every price question, so the answers the user reads change.
- **Running only the price cases:** `run_evals.py` has no case filter; adding one is a script change for a single use (phase 9 precedent).

### 7. READMEs

- Remove the #21 bullet from "Known issues and limitations" in both READMEs, kept in sync.
- "About the data": one sentence: split makes are rejoined and rows whose model belongs to another make are discarded (645 rows, 1.2 %), with a link to the data-quality section of `docs/DATOS.md`.
- "Evaluation": one sentence on run 4, with numbers updated only where run 4 changes them; "Tested live vs. with mocks": the two provider rows say four evaluation runs, with the dates.

### 8. Branch, commits and PR

Branch `fase-10-data-quality` from `main`. Conventional Commits, small: `docs: phase 10 plan, review and decision` → `test(data): kagglex split makes and wrong-make rows` → `fix(data): rejoin two-word makes and discard wrong-make rows` → `chore(data): log discarded rows in download_data` → `docs(data): document kagglex data quality and retrained baseline` → `chore(evals): archive run 3` → `docs(evals): report run 4 after the #21 data fix` → `docs(readme): remove #21 from known issues` → `docs: phase 10 implementation report and explanation`. One PR to `main` with `Fixes #21`; under "Known issues": #7, #16 and #20, without `Fixes`.

### Rules of "Architecture and design principles" that this plan touches

- **Separation of concerns / SOLID S:** the fix is in `data/`, where the raw columns live; the tool, the price model and the entry points do not change, and they all get correct data at once.
- **"Changing the data source = writing a new mapping, nothing else"** (`docs/PROYECTO.md`, data schema): both rules are in the source's mapping module, specific to its noise.
- **KISS / YAGNI:** an explicit table of three makes instead of an automatic detector; two named constants instead of a configurable quality framework; no new module; no second guard (decisions 1–3).
- **Clean code:** named constants with the *why*, explicit `ValueError` reasons that reach the existing log, `logging` (not `print`), type hints, behavior-named tests. **Configuration over code:** the two thresholds stay as module constants, not in `config.py`; this is a deliberate reading of the rule, justified in decision 2 (they describe the source, not the deployment). No other rule is bent.

## Test plan

- **New automated tests** (decision 4), offline, no keys, no dataset download: in-memory raw rows and the new small fixture; `load_dataset` monkeypatched as today. Nothing else external to mock: the mapping depends on no port.
- **Existing tests unchanged:** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` (34 contracts) pass. The new tests are committed first and fail on the old code (output pasted).
- **Manual / live checks** (outputs pasted in `04-implementacion.md`, no keys, paths as `<path-to-repo>`):
  - The investigation scripts, re-run formally: per-make counts, both rules, the sensitivity table, the search impact (gained/lost requests), the doubtful rows.
  - `scripts/download_data.py` log (the new counts) and `scripts/train_price_model.py` metrics.
  - The replay and the control experiment (criteria a and a′), the schema diff against `dbb5abe`, evaluation run 4 on the NVIDIA NIM and Gemini free tiers (zero cost), criteria (b)–(d).
  - One live question through `scripts/ask.py` or `POST /chat` with Gemini: "¿Cuánto cuestan los Land Rover Range Rover Sport 2018 que se anuncian?", pasting the `search_similar_listings` call and its result (expected: matches > 0 if the LLM sends make "Land Rover").
- **What is mocked:** nothing new. CI keeps running without internet or keys (constraint 4).

## Risks and open questions

### Risks

1. **Free-tier limits.** Run 3 was made today (2026-11-27); a full run uses ~130 requests per provider and Gemini's RPD is 500. If a provider hits its daily limit, the run continues the next day with the same command (records are appended per turn) and the report says so.
2. **Live noise can look like a change.** Gemini ignores the temperature and `search_docs` queries vary (#16). Criteria (a) and (c) exist to tell noise from the fix.
3. **Individual estimates move although the metrics do not.** Up to 23 % in the preliminary replay. The control experiment (a′) shows whether that is normal retraining variance; the report and the explanation say plainly that a retrained model gives different numbers for the same car.
4. **The rule keeps some wrong rows** (unique texts, weak evidence). Documented in `docs/DATOS.md` as a known limitation, not hidden.
5. **Model IDs may disappear** from the free tiers, or **the decision rule may flip** by noise: I stop and ask in both cases, as in phase 9.
6. **Existing local copies and images keep the old data** until `download_data.py` and `train_price_model.py` are re-run (or the image is rebuilt). The PR and `docs/DATOS.md` say it; the code cannot detect an old Parquet file, and adding a data-version check is outside the phase.

### Questions for the coordinator

1. **Issues #21 and #20 are closed by accident** (keyword "fixes #N" in the body of PR #24). With #21 closed, `Fixes #21` in this phase's PR does nothing, and both READMEs list two closed issues as open. My proposal: at the start of the implementation, `gh issue reopen 21` and `gh issue reopen 20`, each with a one-line comment ("Closed by the keyword in PR #24's body; it is planned for phase 10/11"). Reopening #20 is administrative, not phase 11 work. Alternative: reopen only #21 and leave #20 to the phase 11 plan.
2. **Thresholds of the wrong-make rule:** is R=5 / N=5, counted over both splits, acceptable? My proposal: yes (decision 2: it catches every example of the issue, no real car found among the discarded rows, and the sensitivity table is flat around it). The alternative "count on `train` only" changes 23 rows.

## Out of scope

- Splitting `model` into `model` + `version` (the trim), or any other change to the schema.
- Fixing the make of a wrong row instead of discarding it, or guessing the make of the 26 rows that cannot be rejoined.
- Using `accident` / `clean_title`, filtering price outliers, or tuning the baseline (`docs/DATOS.md` lists them as possible improvements; they are not this issue).
- Any change to `search_similar_listings` (#20 is phase 11), the tool descriptions, the system prompt, `agent/`, `config.py` defaults or `DEFAULT_PROVIDER`.
- A data-version check that detects an old local Parquet file (risk 6).
- Editing `evals/preguntas.yaml`, adding a case filter to `run_evals.py`, re-running the `nvidia_nim-thinking` variant, or redoing "Examples where they differ" and "Spanish quality".
- Issues #7 and #16.
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
