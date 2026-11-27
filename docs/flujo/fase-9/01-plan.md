# Phase 9 — Plan: `search_similar_listings` matches "CX-5" with "CX-30 2.5" (issue #6)

> Author: developer (Claude Code). Status: pending review.
> Sources: `CLAUDE.md`, `docs/PROYECTO.md` (phase 9 row), issue #6, `docs/flujo/fase-5/04-implementacion.md` (finding H2), `docs/flujo/fase-4/*` (accent fix, evaluation runs 1 and 2), `docs/flujo/fase-8/01-plan.md` and `03-decision.md` (format and precedents), `docs/explicaciones/fase-5.md`, the code of `tools/listings.py`, `tools/models.py`, `tools/toolbox.py`, `wiring.py`, `config.py`, `tests/test_tools_listings.py`, `scripts/run_evals.py`, `evals/preguntas.yaml`, `evals/results/*.jsonl`, `evals/results/run-1/README.md`, `docs/EVALS.md`, `README.md`, `README.es.md`, and the open GitHub issues (`gh issue list --state open`: #16, #7, #6).
> Local paths written as `<path-to-repo>`.

## Objective

Close issue #6: a request for a Mazda **CX-5** must stop finding **CX-30 2.5 ...** and **CX-50 2.5 ...** listings, so that `total_matches` and `median_price` (the market reference the user sees) only count CX-5 listings. The fix must keep the phase 4 accent fix ("Huracán" finds "Huracan") and the other existing matches ("F-150" finds "F 150"), and the evaluation is re-run to confirm that nothing else changed.

| Deliverable | Technology from the job opening | What it is |
|---|---|---|
| Fix in `tools/listings.py` | Function Calling (tool logic) | Decimal numbers such as "2.5" become one token, so their digits no longer match a model name |
| Regression tests | Python, testing | "CX-5" does not find "CX-30 2.5" / "CX-50 2.5" and they stay out of the median; old matches still work |
| Deterministic replay of the evaluated tool calls | LLM evaluation | Every `search_similar_listings` call recorded in the evaluation, run through the old and the new matching on the real dataset |
| Evaluation run 3 (`run_evals.py`, both providers) + `docs/EVALS.md` | LLM evaluation, NVIDIA NIM, Gemini | Same conditions as run 2; comparison against run 2 with criteria written before running |
| READMEs, `docs/explicaciones/fase-9.md` | — | #6 leaves "Known issues"; plain-Spanish explanation |

This is a maintenance phase: no new feature, no change to the tool contract (inputs, outputs, descriptions), the agent or the system prompt.

## Inherited items and open issues

| Issue | What this plan does |
|---|---|
| **#6** `search_similar_listings` matches CX-5 with CX-30 2.5 listings (`bug`) | **The topic of this phase.** Fixed in `src/autoprice_copilot/tools/listings.py` (decision 1), regression tests in `tests/test_tools_listings.py` (decision 3), evaluation re-run (decision 4). The PR uses `Fixes #6`. |
| **#7** MCP server startup close to the 30 s timeout (`enhancement`) | Not included: phase 10. Stays in the READMEs' known issues. |
| **#16** `search_docs` query written by the LLM varies between runs (`enhancement`) | Not included (different tool, needs its own design decision). It matters here only as a known source of noise when comparing run 3 with run 2 (decision 4, risk 2). Stays open and in the READMEs. |

## Preliminary evidence (gathered while writing this plan, read-only)

Throw-away scripts in the scratch directory, run against the local dataset (`data/listings`, 54,273 listings, 2,465 distinct make/model pairs). They are repeated formally in `04-implementacion.md`, with the scripts and outputs pasted.

1. **Root cause confirmed.** `_tokens` uses `[a-z0-9]+`, so "2.5" splits into "2" and "5". `{"cx", "5"}` (CX-5) is a subset of `{"cx", "30", "2", "5", "s", "select", "package"}` (CX-30 2.5 S Select Package) and of the tokens of "CX-50 2.5 Turbo Premium Package".
2. **Impact reproduced.** With the current code, Mazda CX-5 2020 automatic, 50,000 km (the phase 5 question): **45 matches, median 28,900 USD**, and 2 of the 5 listings returned are CX-30. With decimal numbers kept as one token: **25 matches, median 34,955 USD**, all CX-5. For 2019: 41 → 26 matches, median 28,895 → 31,491 USD.
3. **Strategy comparison over the whole dataset.** For every distinct model in the dataset I took, as a realistic request, its first word and its first two words (e.g. "CX-5", "CX-5 Grand", "Grand Cherokee") and compared which distinct models each strategy matches, against today's behavior:

   | Strategy | Requests whose matches change vs. today | Examples of the changes |
   |---|---|---|
   | **Keep decimal numbers as one token** (chosen) | **2** | "CX-5" stops matching "CX-30 2.5 ..." and "CX-50 2.5 ..." (the bug); Audi "RS 4" stops matching "RS 5 4.2" and "RS 7 4.0T ..." (the same bug) |
   | Requested tokens as a contiguous run in the listing | 2 + **141** | "Q5 Premium" stops finding "Q5 2.0T Premium"; "CTS Luxury" stops finding "CTS 3.6L Luxury" |
   | Requested tokens as a prefix of the listing | 2 + 141 + **61** | "Range Rover" stops finding the dataset's "Rover Range Rover ..." (make "Land"); "Shelby GT500" stops finding "Mustang Shelby GT500" |

   Only the chosen strategy changes nothing but the bug itself.
4. **Run 2 of the evaluation is not affected.** None of the **24** `search_similar_listings` calls recorded in `evals/results/gemini.jsonl` and `nvidia_nim.jsonl` (run 2) returns a different result with the new tokens: in `precio-cx5-millas` both providers only called `estimate_price`, whose input does not go through `_tokens`. So the fix should not move any metric; run 3 confirms it live.
5. **What changed in the code since run 2** (`git diff 5b0119b HEAD -- src/autoprice_copilot/agent src/autoprice_copilot/tools`): the tool descriptions moved to constants in `tools/models.py` (phase 5, shared with MCP) and a `Toolbox` was added; `SYSTEM_PROMPT_VERSION` is still `c261f27c47a9`, the same as in run 2. Decision 4 checks that the tool schemas sent to the LLM are byte-for-byte the same as in run 2, so a difference between runs cannot be blamed on them.

## Files

### Modified

| File | What it is for |
|---|---|
| `src/autoprice_copilot/tools/listings.py` | `_TOKEN` keeps decimal numbers as one token (`[a-z0-9]+(?:\.[0-9]+)*`); `_tokens` docstring explains why ("2.5" must not give a "5" that matches "CX-5"). Nothing else changes |
| `tests/test_tools_listings.py` | Regression tests for #6 (decision 3). The existing tests (whole words, hyphen, accents) stay unchanged and must keep passing |
| `evals/results/gemini.jsonl`, `evals/results/nvidia_nim.jsonl` | Run 3 records (decision 4) |
| `docs/EVALS.md` | Generated block rebuilt with `--report` from run 3; manual corrections redone for the turns the heuristics flag in run 3; new section "Run 3 (phase 9, after the #6 fix)" with the run 2 vs. run 3 comparison (decision 4) |
| `README.md`, `README.es.md` | Remove #6 from "Known issues"; update the evaluation summary table and the "Tested live" rows of the two providers (three evaluation runs) only where run 3 changes them |

### Created

| File | What it is for |
|---|---|
| `evals/results/run-2/` (`gemini.jsonl`, `nvidia_nim.jsonl`, `README.md`) | Run 2 archived with `git mv`, like `run-1/`. `--report` reads only the top-level `*.jsonl`, so the archive is not mixed into run 3 |
| `docs/explicaciones/fase-9.md` | Plain-Spanish explanation (the bug, why the "5" of "2.5" matched, why this fix and not the others, how the evaluation confirms it, interview questions), with "Arquitectura y principios en esta fase" |
| `docs/flujo/fase-9/04-implementacion.md` | Implementation report with the throw-away scripts and their outputs (in `/fase-implementa`) |

### Not modified (on purpose)

`src/autoprice_copilot/` except `tools/listings.py` (in particular `tools/models.py`: the tool descriptions, which are part of what is evaluated; `agent/`, the system prompt, `schema.py`, `data/` mappings, `config.py`), `evals/preguntas.yaml` (the cases must stay the same as in run 2 for the comparison; see "Out of scope"), `scripts/run_evals.py`, `src/autoprice_copilot/evals/`, `.github/workflows/`, `Dockerfile`, `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/`, `.agents/`.

## Technical decisions

### 1. The fix: a decimal number is one token

```python
# Before: "2.5" -> "2", "5"   After: "2.5" -> "2.5"
_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)*")
```

- The matching rule stays the same: **every requested word must appear among the listing's words** (set subset). Only what counts as a "word" changes: a dot between digits no longer splits them. "CX-5" → `{"cx", "5"}`; "CX-30 2.5 S" → `{"cx", "30", "2.5", "s"}`; no "5" in the second set, so no match.
- The dot is only kept when digits follow it, so "2.0T" gives `"2.0"`, `"t"` (both sides of a comparison are tokenized the same way, so this is consistent) and text such as "Sr." is not affected.
- The make goes through the same `_tokens`; no make in the dataset contains a decimal number, so makes do not change.
- It is the cause, not a symptom: the false match comes from engine displacements ("2.5", "3.6L", "4.0T"), which appear in **277 distinct models, 4,790 listings** of the dataset. Preliminary evidence 3 shows it changes only the two affected requests.

Discarded:
- **Contiguous run of tokens, or prefix of the listing's model:** they also fix CX-5, but change the matches of 141 and 202 other realistic requests (preliminary evidence 3), many of them correct today ("Q5 Premium" → "Q5 2.0T Premium", "Shelby GT500" → "Mustang Shelby GT500"). Too much behavior change for a bug fix, and "re-run the evals to confirm nothing else changed" would no longer be true by construction.
- **Removing displacement tokens** (dropping `\d\.\d` from the text before tokenizing): it also fixes CX-5, but throws away information. A request that includes the displacement ("A4 2.0T") would then match every A4. Keeping the number whole costs the same and loses nothing.
- **Splitting the dataset's `model` into model and `version` in `data/`** (the schema has a `version` field): the source has no separate trim column, so the split would be guesswork; it would change the mapping, the stored data, the price model's training input and `docs/DATOS.md`. Much larger than the bug, and outside the tool.
- **Fuzzy matching or asking the LLM to choose listings:** non-deterministic or harder to test, and it changes the tool contract. KISS.

### 2. The accent fix of phase 4 is kept untouched

The NFKD decomposition and the removal of combining marks in `_tokens` do not change; only the regex applied afterwards does. The existing tests `test_accents_do_not_change_the_match` ("Huracán" ↔ "Huracan EVO Base", "Huracan" ↔ "Huracán EVO", "F-150" ↔ "F 150"), `test_model_matches_whole_words_only` ("RS" ≠ "Versa", "F-150", "F 150", "Grand Cherokee" ≠ "Cherokee") and `test_input_without_letters_or_digits_matches_nothing` stay **unchanged**, so they prove the old behavior still holds. The report says explicitly that no existing test was modified.

### 3. Regression tests (in `tests/test_tools_listings.py`, through the public function)

The tests call `search_similar_listings`, not the private `_tokens`, as the existing ones do. New cases:

1. `test_engine_displacement_digits_do_not_match_the_model_name` (parametrized): "CX-5" does **not** find "CX-30 2.5 S Select Package" nor "CX-50 2.5 Turbo Premium Package"; Audi "RS 4" does **not** find "RS 5 4.2". (The two cases found in preliminary evidence 3.)
2. `test_displaced_models_stay_out_of_the_median`: one CX-5 search over CX-5 listings and CX-30 2.5 listings with different prices: `total_matches` and `median_price` count only the CX-5 ones. This is the impact described in the issue.
3. `test_decimal_numbers_still_match_when_both_sides_have_them` (parametrized): "A4 2.0T" finds "A4 2.0T Premium"; "CX-5" still finds "CX-5 Grand Touring". This guards against the fix being too strict.

### 4. Re-running the evaluation: run 3, compared with run 2

**Procedure** (same as `docs/EVALS.md` describes for run 2, so the runs are comparable):

1. Archive run 2: `git mv evals/results/{gemini,nvidia_nim}.jsonl evals/results/run-2/` plus a `README.md` in the style of `run-1/README.md` (commit, prompt version, why it was archived). This follows the phase 4 precedent (`chore(evals): archive run 1`).
2. Before running, check that the tool schemas sent to the LLM are identical to run 2: a throw-away script prints `convert_to_openai_tool(...)` of the three tools at commit `5b0119b` (in a `git worktree` in the scratch directory) and on the phase branch, and diffs them. If they differ, I **stop** and report it (a different schema would make the comparison meaningless).
3. Run: `uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10`, then `uv run python scripts/run_evals.py --report`. Same 20 cases, same prompt, temperature 0, each provider alone, 10 s pause.
4. Redo the manual review of the turns the "I don't know" and currency heuristics flag in run 3 (the report lists them), as `docs/EVALS.md` did for run 2.

**Criteria, written before running** ("nothing else changed" means all of these):

- **(a) Deterministic, the main evidence:** replay every `search_similar_listings` call recorded in run 2 **and** run 3 through the old matching (`main`) and the new one, on the real dataset. Only calls whose model collides with a decimal number (in practice, "CX-5" with a year where CX-30/CX-50 exist) may return a different result. Expected for run 2: 0 of 24 (already measured). For run 3, every changed call is listed with its old and new `total_matches` and `median_price`.
- **(b) Live, per provider:** a table run 2 vs. run 3 with every metric of the generated block and its delta.
- **(c) Per case:** every case whose outcome (correct tool, correct "I don't know", citation, expected arguments) differs between run 2 and run 3 in any repetition is listed and explained by reading its turns: either it involves a `search_similar_listings` result changed by the fix (criterion a), or it does not, and then it is LLM variability (Gemini 3.5 Flash-Lite ignores the temperature; #16 makes `search_docs` queries vary). A change that criterion (a) cannot explain and that repeats in all 3 repetitions is reported as a finding, not explained away.
- **(d) The default-provider decision:** the decision rule of `docs/EVALS.md` is re-applied to run 3. If it gives the same result (`DEFAULT_PROVIDER=gemini`), one paragraph says so. **If it flips, I stop** and write it under "Risks and open questions" in `04-implementacion.md`: changing the default provider is outside this phase and needs a coordinator decision.

**What happens to the hand-written parts of `docs/EVALS.md`:** the header says the generated block is run 3; "Manual corrections" is redone for run 3; a new section "Run 3 (phase 9, after the #6 fix)" holds criteria (a)–(d). The qualitative sections ("Examples where they differ", "Spanish quality") keep their "run 2" label and are not redone: they describe answers to questions the fix does not touch (criterion a), and redoing them would be an evaluation exercise outside this phase. The "Run 1" section stays as it is. Question 1.

Discarded:
- **Running only the cases that call `search_similar_listings`:** `run_evals.py` has no case filter, adding one is a script change for a single use, and the spec asks to confirm that *nothing else* changed, which needs every case.
- **Keeping run 2 as the main report and storing run 3 aside:** `--report` reads `evals/results/*.jsonl`, so keeping run 2 as the generated block means juggling files or adding a `--results-dir` option, and the main tables would describe a run made before the fix. The phase 4 precedent (archive the old run, the new one becomes the report) is simpler and already understood by the reader of `docs/EVALS.md`.
- **Comparing only the live metrics:** with 60 turns per provider, a 5-point difference is 3 turns, and Gemini ignores the temperature. Live noise alone cannot prove "nothing else changed"; that is why criterion (a) is deterministic and comes first.
- **Re-running the `nvidia_nim-thinking` variant:** it was informative only, it never completed in run 2 (memory), and the fix does not affect reasoning. Out of scope.

### 5. Documentation

- `README.md` / `README.es.md`: remove the #6 bullet from "Known issues"; in "Evaluation", mention run 3 in one sentence and update numbers only where run 3 changes them; in "Tested live vs. with mocks", the two provider rows say three evaluation runs, with the dates.
- `docs/explicaciones/fase-9.md`: in Spanish, for someone learning. It covers what tokens are, why "2.5" gave a "5", the comparison of the three strategies with the numbers, why a deterministic replay is stronger evidence than re-running an LLM, and interview questions.
- No change to `docs/DATOS.md`: the matching rule of the tool is not documented there.

### 6. Issues found outside the phase

To be recorded with `gh issue create` during the implementation and linked from the PR under "Known issues" (no `Fixes`), if the coordinator agrees (question 2):

1. **`enhancement`: `search_similar_listings` misses spelling variants of a model.** "CX5" (no hyphen) gives `{"cx5"}`, which does not match "CX-5 ..." `{"cx", "5"}`; "Mazda 3" does not match the dataset's "Mazda3 ...". It is a recall problem (fewer matches), the opposite of #6, and fixing it needs normalization rules that would change many matches.
2. **`bug`: data quality of the kagglex dataset, not documented in `docs/DATOS.md`.** Two-word makes are split between `make` and `model` ("Land" + "Rover Range Rover 5.0L Supercharged", "Alfa" + "Romeo Stelvio Base", "Aston" + "Martin Vantage"), and some rows have a model of another make ("Mazda" + "Santa Fe SE", "BMW" + "Cayenne Platinum Edition"). A user asking for a "Land Rover" gets 0 matches. It belongs to `data/` and `docs/DATOS.md`, not to this tool fix.

### 7. Branch, commits and PR

Branch `fase-9-listing-matching` from `main`. Conventional Commits, small: `docs: phase 9 plan, review and decision` → `test(tools): regression tests for engine displacement matching` → `fix(tools): keep decimal numbers as one token in listing matching` → `chore(evals): archive run 2` → `docs(evals): report run 3 after the #6 fix` → `docs(readme): remove #6 from known issues` → `docs: phase 9 implementation report and explanation`. One PR to `main` with `Fixes #6`.

### Rules of "Architecture and design principles" that this plan touches

- **KISS / YAGNI:** a one-line regex change that fixes the cause, instead of a new matching algorithm, a data re-mapping or a case filter in `run_evals.py` (decisions 1 and 4).
- **DRY:** the fix is in the single implementation of the tool, so the agent, the MCP server and the API get it at once; no entry point changes.
- **SOLID: S / separation of concerns:** the fix stays in `tools/` (matching is the tool's logic); the dataset's quality problems are recorded for `data/` instead of being patched in the tool (decision 6).
- **Clean code:** the regex stays a named module constant (`_TOKEN`), the docstring explains the *why*, the tests follow arrange-act-assert with behavior names. No rule is broken.

## Test plan

- **New automated tests** (decision 3), offline, no keys, no dataset download: they build `CarListing` objects in memory with the existing `listing(...)` helper, as the current tests do. Nothing external to mock: the tool logic depends on no port.
- **Existing tests unchanged:** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports` pass. Order of commits: the regression tests are committed first and fail on the old code (the report pastes the failing output), then the fix makes them pass.
- **Manual / live checks** (outputs pasted in `04-implementacion.md`, no keys, paths as `<path-to-repo>`):
  - The strategy comparison of preliminary evidence 3 and the CX-5 2019/2020 before/after (throw-away scripts over `data/listings`).
  - The tool-schema diff between commit `5b0119b` and the branch (decision 4, step 2).
  - Evaluation run 3 against the real NVIDIA NIM and Gemini free tiers (zero cost) and criteria (a)–(d).
  - One question through `scripts/ask.py` or `POST /chat` with Gemini: "¿Cuánto vale un Mazda CX-5 2020 automático con 50,000 km?", to show the median the user sees now (25 matches, ~34,955 USD expected).
- **What is mocked:** nothing new. CI keeps running without internet or keys (constraint 4); the evaluation, as always, runs only locally.

## Risks and open questions

### Risks

1. **Free-tier limits.** A full run uses ~130 requests per provider; Gemini's RPD is 500. If a provider hits its daily limit, the run is continued the next day with the same command (records are appended per turn) and the report says so. A turn without an answer is not counted as wrong (existing rule).
2. **Live noise can look like a change.** Gemini ignores the temperature and `search_docs` queries vary (#16), so some metrics may move by a few turns between runs without any relation to the fix. Criteria (a) and (c) exist to tell the two apart; the report does not hide any change.
3. **The models behind the IDs can change.** Run 2 was on 2026-11-26. If `gemini-3.5-flash-lite` or `nvidia/nemotron-3.5-lightning-30b-a3b` is no longer available free, I stop and ask: switching model IDs would make run 3 incomparable with run 2.
4. **The decision rule could flip by noise** (criterion d): I stop and ask, I do not change `DEFAULT_PROVIDER`.
5. **Real data only on the local machine.** The before/after numbers depend on the downloaded dataset revision (pinned in `data/kagglex_cohort4.py`); the report states the revision.

### Questions for the coordinator

1. **Hand-written parts of `docs/EVALS.md`:** is it enough to redo the manual corrections and add the "Run 3" comparison section, keeping "Examples where they differ" and "Spanish quality" labelled as run 2? My proposal: yes.
2. **Issues of decision 6:** open both (spelling variants, dataset quality), only one, or none? My proposal: both, linked under "Known issues" in the PR, not in the READMEs (they are not user-visible failures of a fixed feature yet).
3. **README "Known issues" lists #15, which is closed** (CRLF line endings, fixed by PR #18). Since this phase edits that list, may I remove the #15 bullet in the same commit? My proposal: yes, one line in each README; it is a stale line, not new work.

## Out of scope

- Any other change to the matching rule (contiguous runs, prefixes, spelling variants such as "CX5" / "Mazda 3", synonyms such as "Clase C").
- Fixing the dataset's split makes or wrong-make rows, or splitting `model` into `model` + `version` in `data/` (recorded as an issue, decision 6).
- Changing `tools/models.py` (tool descriptions), the system prompt, `agent/`, `config.py` defaults or `DEFAULT_PROVIDER`.
- Editing `evals/preguntas.yaml`, even its stale note in `comparacion-huracan-2020` about the accent finding: the cases must be identical to run 2 for the comparison.
- Adding a case filter or a results-directory option to `scripts/run_evals.py`; re-running the `nvidia_nim-thinking` variant; redoing the Spanish-quality review.
- Issue #16 (`search_docs` query variability) and issue #7 (phase 10).
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
