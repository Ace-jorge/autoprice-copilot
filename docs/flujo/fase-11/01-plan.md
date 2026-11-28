# Phase 11 — Plan: `search_similar_listings` misses spelling variants of a model (issue #20)

> Author: developer (Claude Code). Status: pending review.
> Sources: `CLAUDE.md`, `docs/PROYECTO.md` (phase 11 row and the note under the phases table), issue #20 (`gh issue view 20 --comments`), `docs/flujo/fase-9/01-plan.md` (decision 1, the #6 fix, and decision 6, where #20 was found), `docs/flujo/fase-10/01-plan.md`, `03-decision.md` and `06-veredicto.md` (format and precedents), `docs/explicaciones/fase-9.md`, the code of `tools/listings.py`, `tools/models.py`, `config.py`, `data/storage.py`, `tests/test_tools_listings.py`, `evals/preguntas.yaml`, `evals/results/*.jsonl` (run 4), `evals/results/run-3/README.md`, `docs/EVALS.md` (section list, "Run 4", "Known limitations"), `docs/DATOS.md`, `README.md`, `README.es.md`, and the open GitHub issues (`gh issue list --state open`: #20, #16, #7).
> Local paths written as `<path-to-repo>`; the scratch directory as `<scratch>`.

## Objective

Close issue #20. Today a request for a Mazda **"CX5"** finds 0 listings, although the dataset has "CX-5 ..." listings, and **"Mazda 3"** finds 0, although the dataset has "Mazda3 ..." listings. The phase makes the matching of `search_similar_listings` tolerate hyphens and spaces between letters and digits, in both directions ("CX5" finds "CX-5"; "CX-5" finds "CX5"), without bringing back #6 ("CX-5" must still not find "CX-30 2.5 ...") and without breaking the accent fix of phase 4. Then the evaluation is re-run to confirm what changes.

| Deliverable | Technology from the job opening | What it is |
|---|---|---|
| Matching rule in `tools/listings.py` | Function Calling (tool logic) | A letter group and the number next to it count as one word however they are separated ("CX5" = "CX-5" = "CX 5", "335i" = "335 i") |
| Regression tests, both directions | Python, testing | The variants of the issue match; #6, the accent fix and all existing matches still hold |
| Measurement over the dataset + deterministic replay | LLM evaluation, data | Gained and lost matches over 1,922 realistic requests and 1,740 spelling variants; the evaluated tool calls through the old and new rule |
| Evaluation run 5 + `docs/EVALS.md` | LLM evaluation, NVIDIA NIM, Gemini | Same conditions as run 4; criteria written before running |
| READMEs, `docs/explicaciones/fase-11.md` | — | #20 leaves "Known issues"; plain-Spanish explanation |

This is a maintenance phase: no new feature, no change to the tool contract (inputs, outputs, descriptions), the agent, the system prompt, the data or the price model.

## Inherited items and open issues

| Issue | What this plan does |
|---|---|
| **#20** `search_similar_listings` misses spelling variants of a model (`enhancement`) | **The topic of this phase.** Fixed in `src/autoprice_copilot/tools/listings.py` (decision 1), regression tests in `tests/test_tools_listings.py` (decision 3), evaluation re-run (decision 4). The PR uses `Fixes #20`. The issue is **open** (it was reopened in phase 10 after PR #24 closed it by keyword). |
| **#7** MCP server startup close to the 30 s timeout (`enhancement`) | Not included. `docs/PROYECTO.md`: it stays open as a documented known issue, with no phase. |
| **#16** `search_docs` query varies between runs (`enhancement`) | Not included, same as #7. It matters here only as a known source of noise when comparing run 5 with run 4 (decision 4, risk 2). |

## Investigation (done while writing this plan, read-only)

Throw-away scripts in `<scratch>`, run against the local dataset (`data/listings` after phase 10: **53,628 listings, 1,882 distinct make/model pairs**). They are repeated formally in `04-implementacion.md`, with the scripts and outputs pasted.

### 1. How the dataset writes letters and digits

- **Joined:** "X5", "A4", "Q5", "RAV4", "Mazda3" (122 rows), "Mazda6" (140), "MazdaSpeed3" (13). 164 distinct words of this form.
- **Hyphenated:** "F-150" (1,709 rows), "CX-5" (41), "CX-30" (109), "MX-5" (141), "SLT-1", "Transit-350". 20 distinct words.
- **With a space, letters then number:** Mercedes-Benz "E-Class E 350", "C-Class C 300 4MATIC"; Lexus "RX 350 Base", "GX 460"; "Ram 1500 ST".
- **With a space, number then letters:** every BMW of the 3/4/5 series, "335 i" (229 rows), "328 i xDrive" (210), "530 i"; "X5 xDrive 35i".
- **The dataset itself mixes spellings for the same car:** "C-Class C300" and "C-Class C 300"; "330 330i xDrive" and "330 i xDrive"; "X1 xDrive28i" and "X1 xDrive 28i".

So the problem is wider than the issue's two examples: a user who writes "RX350", "E350" or "335i" (the usual way) also gets 0 listings today. The spec's rule ("tolerate hyphens and spaces between letters and digits") covers both orders, letters-then-number and number-then-letters.

### 2. Strategy comparison

Two sets of requests, built as in phases 9 and 10:

- **Realistic requests:** for every distinct make/model, the make plus the first word and the first two words of the model ("CX-5", "CX-5 Grand", "335 i"): **1,922** requests. They measure collateral changes: what a request written like the dataset finds today and after the change.
- **Spelling variants:** each realistic request with the separator changed at one letter/digit boundary (removed, hyphen, or space). **V1**, letters then an integer ("CX-5" → "CX5" / "CX 5"; "Mazda3" → "Mazda 3"; "E 350" → "E350"): **1,314** variants. **V2**, an integer then a 1–2-letter suffix ("335 i" → "335i"): **426** variants. Decimal numbers are never touched (phase 9). A variant "recovers" when it finds exactly the distinct models that the original spelling finds today.

| Strategy | Realistic requests that gain / lose models vs. today | V1 variants that recover (with 0 matches) | V2 variants that recover (with 0 matches) | Problem |
|---|---|---|---|---|
| Today | — | 180 / 1,314 (1,124) | 107 / 426 (307) | The bug |
| **A.** Split every letter/digit boundary ("cx5" → "cx", "5"), one regex change | 70 / 0 | 1,246 (0) | 392 (0) | **Loses adjacency, the #6 class of bug:** "S3" finds "Q3 45 S line Premium", "S5" finds "A5 45 S line Premium Plus" and "Q5 S line Premium", "340" finds "M340 i xDrive" |
| **B.** Glue letters to the number next to them, on both sides, then compare sets | 7 / **165** | 1,165 (127) | 210 (192) | Glues words that are not one name: "A5 45 S line" → "a5", "45s", "line", so "A5 45" stops finding it; "A8 L" stops finding "A8 L 55" |
| **C.** Today's rule **or** B | 7 / 0 | 1,166 (127) | 213 (190) | No losses, but most variants still find nothing |
| **D.** Glued pairs + coverage (**chosen**, decision 1) | **12 / 0** | **1,299 (0)** | **397 (0)** | 11 variants find fewer models than their original spelling (below) |

**The 12 gains of D over realistic requests are all the same car written another way in the dataset:** "C-Class C300" now also finds "C-Class C 300 ..." (3 models); "SL-Class SL550" finds "SL-Class SL 550"; "330 i" finds "330 330i xDrive"; "X5 xDrive35i" finds "X5 xDrive 35i Sport Activity". No realistic request loses a match, by construction (decision 1).

**The variants of D that do not recover exactly:** 15 of V1 and 29 of V2. 33 of them find **more** models than the original spelling, all the same car in the dataset's other spelling (as above). **11 find fewer:** "428i" does not find "428 Gran Coupe i xDrive" (the "i" is not next to the number), "Ram1500" does not find "Ram Van 1500", "F-150XL" does not find "F-150 Heritage XL SuperCab Flareside", "MC20MC20" does not find "MC20 Base". This is the same adjacency that stops "S3" from finding "Q3 45 S line"; the rule accepts it on purpose (precision first, as in phases 9 and 10), and `docs/explicaciones/fase-11.md` says so.

**The issue's two examples with D:** "CX5" and "CX 5" find the CX-5 listings and not the CX-30 2.5 / CX-50 2.5 ones; "Mazda 3", "Mazda-3" and "Mazda3" find the "Mazda3 ..." listings.

### 3. Evaluation run 4, replayed

All **24** `search_similar_listings` calls recorded in `evals/results/*.jsonl` (run 4) return the same number of matches with D. No evaluated case asks for a car written in a variant spelling (the cases use "CX-5", "Wrangler", "Huracán", "RAV4", ...). `estimate_price` does not use the matching and the price model is not retrained, so its calls cannot change. The re-run (decision 4) therefore measures only LLM variability, and it is the confirmation the issue asks for.

### 4. Cost

The throw-away version of D took about 1.7× the time of today's rule to compare one model text against all 53,628 listings (2.2 s vs. 1.3 s in an unoptimised script that also checks the make on every listing). The real tool checks the year, the transmission and the make before the model (short-circuit `and`), so only listings of the requested make reach the model comparison. The report measures one real call before and after; if it adds more than ~100 ms, it is reported.

## Files

### Modified

| File | What it is for |
|---|---|
| `src/autoprice_copilot/tools/listings.py` | `_tokens` returns the ordered words instead of a set; new `_glues` (one-line rule) and `_matches` (coverage, ~15 lines); `search_similar_listings` uses `_matches` for make and model. Docstrings explain the *why* (decision 1). The regex `_TOKEN`, the accent removal and the empty-input guard do not change |
| `tests/test_tools_listings.py` | Regression tests for #20 in both directions, plus the guards (decision 3). Existing tests unchanged |
| `evals/results/gemini.jsonl`, `evals/results/nvidia_nim.jsonl` | Run 5 records (decision 4) |
| `docs/EVALS.md` | Generated block rebuilt from run 5; manual corrections redone; new section "Run 5 (phase 11, after the #20 fix)"; run-4 parts labelled, not rewritten (decision 4) |
| `README.md`, `README.es.md` | Remove #20 from "Known issues"; one sentence on run 5 in "Evaluation" and the dates in "Tested live vs. with mocks" (decision 5) |

### Created

| File | What it is for |
|---|---|
| `evals/results/run-4/` (`gemini.jsonl`, `nvidia_nim.jsonl`, `README.md`) | Run 4 archived with `git mv`, like runs 1–3; `README.md` in English |
| `docs/explicaciones/fase-11.md` | Plain-Spanish explanation, with "Arquitectura y principios en esta fase" |
| `docs/flujo/fase-11/04-implementacion.md` | Implementation report with the throw-away scripts and their outputs (in `/fase-implementa`) |

### Not modified (on purpose)

`tools/models.py` (the tool descriptions are part of what is evaluated), `agent/`, the system prompt, `schema.py`, `data/` (the data is not changed to fit the tool: the dataset's mixed spellings are real and the tool must tolerate them), `pricing/` and the trained model (`estimate_price` does not use the matching), `config.py` (no new setting: decision 2), `wiring.py`, `rag/`, `mcp_server/`, `api/`, `docs/DATOS.md` (the matching rule of the tool is not documented there), `evals/preguntas.yaml`, `scripts/run_evals.py`, `pyproject.toml` (no new dependency or contract), `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/`, `.agents/`.

## Technical decisions

### 1. The rule: glued pairs + coverage

Today a listing matches when **every requested word is among the listing's words** (set subset). The new rule keeps that and adds one tolerance:

> A letter group and the number next to it count as one word, whether they are written together, with a hyphen or with a space: "CX5" = "CX-5" = "CX 5", "Mazda3" = "Mazda 3", "335i" = "335 i".

How it works (words as today: lower case, no accents, a decimal number is one word):

1. **The listing's words** are its words plus each pair of neighbouring words **glued** when one ends in a letter and the next starts with a digit, or the reverse. "CX-5 Grand Touring" → {cx, 5, grand, touring, **cx5**}; "335 i xDrive" → {335, i, xdrive, **335i**}.
2. **A requested word is covered** if it is among the listing's words ("CX5" → "cx5" is there), **or** if it glued to its neighbour is ("Mazda 3" → "mazda" + "3" = "mazda3", which is a word of "Mazda3 i Touring").
3. The listing matches when **every requested word is covered**.

```python
def _glues(left: str, right: str) -> bool:
    """A letter group and a number next to it are one word ("cx" + "5"). Decimal numbers never
    glue: "2.5" is an engine displacement, not part of a name (issue #6)."""
    return "." not in left + right and left[-1].isdigit() != right[0].isdigit()
```

`_matches(requested_words, listed_words)` builds the set of step 1 and checks steps 2–3 (~15 lines). `search_similar_listings` computes the requested words once per call, as today, and uses `_matches` for the make and the model. Makes have no digits, so for the make the rule is exactly today's subset test (no glued pairs exist); one function for both keeps it DRY.

**Why it fixes #20 without bringing back #6.** A glued pair joins only **neighbouring** words, so "CX-30 2.5 S" gives "cx30" but never "cx5": the "5" of "2.5" is inside a decimal word and decimals never glue. "CX5" is not among {cx, 30, 2.5, s, cx30}, so no match, as today. "RS 4" still does not find "RS 5 4.2".

**Why no match is lost.** If today every requested word is among the listing's words, step 2 covers each of them by itself. The rule only adds matches; investigation 2 confirms it (0 losses over 1,922 realistic requests).

**Any separator, not only hyphens and spaces.** The rule glues neighbouring words whatever is between them, because the only separators that appear between a letter group and a number in the dataset are the hyphen, the space and the dot of "ID.4", and phase 9 already made "ID.4" equal to "ID 4" and "ID-4". Checking the separator would add code (keeping the text between words) for no measured difference: with "hyphen or space only", "hyphen, space or dot" and "any separator" the counts of investigation 2 are identical. The only effect beyond the spec's words is that "ID4" now finds "ID.4" (1 listing), consistent with phase 9.

Discarded (investigation 2 has the numbers):
- **A. Split every letter/digit boundary** (the simplest change, one regex): it loses adjacency, so "S3" finds "Q3 45 S line" and "S5" finds "A5 45 S line". That is the same kind of false match as #6, which the spec forbids.
- **B. Glue on both sides, then compare sets:** 165 realistic requests lose matches, because gluing joins words that are not one name ("45 S line").
- **C. Today's rule or B:** no losses, but 127 V1 and 190 V2 variants still find nothing.
- **Normalising the data in `data/`** (rewriting "CX-5" as "CX5" in the stored listings): the user's spelling still varies, so the tool would need the rule anyway; and it would change the stored data, the price model's training input and `docs/DATOS.md` for a matching problem. The tool is where matching lives (SOLID S).
- **Fuzzy matching (edit distance) or synonyms:** out of scope by the spec, non-deterministic in its thresholds, and it would match "CX-3" with "CX-5".
- **Telling the LLM in the tool description how to write models:** it does not help the MCP and API clients, it changes what is evaluated, and the dataset itself mixes spellings ("C300" / "C 300").

### 2. The phase 4 accent fix and the phase 9 decimal fix are kept

`_TOKEN` (decimal numbers as one word, a dot after a letter splits) and the NFKD accent removal do not change; `_tokens` only returns a list (order is needed to know the neighbours) instead of a set. The existing tests stay **unchanged**: `test_accents_do_not_change_the_match`, `test_model_matches_whole_words_only`, `test_engine_displacement_digits_do_not_match_the_model_name`, `test_displaced_models_stay_out_of_the_median`, `test_decimal_numbers_still_match_when_both_sides_have_them`, `test_dot_after_a_letter_still_splits_the_model`, `test_model_made_only_of_dots_matches_nothing`, `test_input_without_letters_or_digits_matches_nothing` and `test_two_word_make_from_the_source_is_found`. The report states that no existing test was modified.

### 3. Regression tests (in `tests/test_tools_listings.py`, through the public function)

The tests call `search_similar_listings` with in-memory `CarListing`s through the existing `listing(...)` and `models_found(...)` helpers, as the current tests do. New cases (names may be adjusted for length):

1. `test_letters_and_digits_match_however_they_are_separated` (parametrized, **both directions**): "CX5" and "CX 5" find "CX-5 Grand Touring"; "CX-5" and "CX 5" find "CX5 Touring"; "Mazda 3", "Mazda-3" find "Mazda3 i Touring"; "Mazda3" finds "Mazda 3 Touring"; "RX350" finds "RX 350 Base"; "C-Class C300" finds "C-Class C 300 4MATIC".
2. `test_number_and_letter_suffix_match_however_they_are_separated` (parametrized, both directions): "335i" finds "335 i xDrive"; "335 i" finds "335i xDrive"; "X5 xDrive35i" finds "X5 xDrive 35i Sport Activity".
3. `test_spelling_variants_do_not_bring_back_displacement_matches` (parametrized, the #6 guard on the new paths): "CX5" and "CX 5" do not find "CX-30 2.5 S Select Package" nor "CX-50 2.5 Turbo Premium Package"; "RS4" does not find "RS 5 4.2".
4. `test_glued_words_must_be_neighbours` (parametrized, the adjacency guard that discards strategy A): "S3" does not find "Q3 45 S line Premium"; "M5" does not find "X5 M Competition"; "A4" does not find "A6 Premium 4-Door".
5. `test_spelling_variant_median_counts_only_the_requested_model`: a "CX5" search over CX-5 and CX-30 2.5 listings with different prices: `total_matches` and `median_price` count only the CX-5 ones (the user-visible effect of the issue, like the phase 9 median test).
6. `test_different_numbers_do_not_match`: "CX5" does not find "CX-50 Turbo" and "CX 3" does not find "CX-30 Select" (a glued pair is a whole word: "cx5" is not a prefix match of "cx50").

The tests are committed first, and the report pastes their failing output on the old code (every case of 1, 2 and 5 that gives 0 matches today must fail; the few that already match today, such as "CX 5" → "CX-5 Grand Touring", pass and are kept as guards; 3, 4 and 6 are guards and are expected to pass on the old code too. The report lists which case is which).

### 4. Re-running the evaluation: run 5, compared with run 4

**Procedure** (the phases 9 and 10 procedure, so runs stay comparable):

1. Archive run 4 with `git mv evals/results/{gemini,nvidia_nim}.jsonl evals/results/run-4/`, plus a `README.md` in English in the style of `run-3/README.md`.
2. Before running, check that the tool schemas sent to the LLM and the system prompt are byte-identical to run 4 (commit `0439786`, the merge of phase 10; `src/` has not changed since run 4 was recorded), with the throw-away script of phases 9 and 10. Nothing in `tools/models.py` or `agent/` changes, so they must be identical. If they differ, **stop** and report it.
3. Run: `uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10`, then `uv run python scripts/run_evals.py --report`.
4. Manual review with run 4's scope: every flagged turn, every turn with the wrong tool, invalid arguments, or no citation when one was due.

**Criteria, written before running:**

- **(a) Deterministic replay, the main evidence.** Every `search_similar_listings` call recorded in run 4 and run 5 through the old rule (`main`) and the new one, on the real dataset. Replaying run 4 with the old rule must first reproduce its recorded outputs (the replay is faithful). Expected for run 4: 0 of 24 change (already measured). For run 5, every changed call is listed with its old and new `total_matches` and `median_price`; a change is expected only if the LLM wrote a model in a variant spelling.
- **(b) Live metrics per provider:** a table run 4 vs. run 5 with every metric of the generated block and its delta.
- **(c) Per case:** every case whose outcome differs between run 4 and run 5 in any repetition, explained by reading its turns: either it involves a tool result changed by the fix (criterion a), or it is LLM variability (Gemini 3.5 Flash-Lite ignores the temperature; #16). A change that criterion (a) cannot explain and that repeats in all 3 repetitions is reported as a finding.
- **(d) Default provider:** the decision rule of `docs/EVALS.md` is re-applied to run 5. If it gives `DEFAULT_PROVIDER=gemini` again, one paragraph says so. **If it flips, I stop** and write it under "Risks and open questions" in `04-implementacion.md`.

**`docs/EVALS.md`** (label, do not rewrite, as in phases 9 and 10): the header says the generated block is run 5; "Manual corrections" is redone for run 5 and the current run-4 text is kept under a "Run 4 notes" subsection next to "Run 3 notes" and "Run 2 notes"; the "Run 4" and "Run 3" sections stay as they are; a new section "Run 5 (phase 11, after the #20 fix)" holds criteria (a)–(d); "Decision" keeps its text with a label saying which run it was last re-applied to; "Known limitations" labels run-specific counts and adds the run 5 date.

Discarded:
- **Not re-running, since the replay shows 0 changes:** issue #20 asks for it ("`scripts/run_evals.py` is run again"), and the phase 9 and 10 precedent is to confirm live. Question 2.
- **Adding a spelling-variant case to `evals/preguntas.yaml`:** the cases must stay identical for the comparison with run 4. The live check below covers the variant path instead.

### 5. READMEs

- Remove the #20 bullet from "Known issues and limitations" in both READMEs, kept in sync; #7 and #16 stay.
- "Evaluation": one sentence on run 5 (phase 11, after the #20 fix), numbers updated only where run 5 changes them, and "Runs 2 to 4 are archived"; "Tested live vs. with mocks": the two provider rows say five evaluation runs, with the dates.

### 6. Branch, commits and PR

Branch `fase-11-model-spelling` from `main`. Conventional Commits, small: `docs: phase 11 plan, review and decision` → `test(tools): spelling variants of letters and digits in listing matching` → `fix(tools): match letter and digit groups however they are separated` → `chore(evals): archive run 4` → `docs(evals): report run 5 after the #20 fix` → `docs(readme): remove #20 from known issues` → `docs: phase 11 implementation report and explanation`. One PR to `main` with `Fixes #20`; under "Known issues": #7 and #16, without `Fixes`. **The PR body must not contain the words "fix", "fixes", "close" or "resolve" followed by any other issue number** (that is how PR #24 closed #20 and #21 by accident).

### Rules of "Architecture and design principles" that this plan touches

- **KISS:** the rule adds one small helper and a coverage check (~20 lines) to the single function that matches; no new module, no new setting, no fuzzy-matching library. It is not the simplest possible change (that is strategy A, one regex), and the plan says why: A brings back the #6 class of false matches, which the spec forbids. The extra lines buy precision, measured.
- **DRY:** one `_matches` for make and model, in the single implementation of the tool, so the agent, the MCP server and the API get it at once.
- **SOLID S / separation of concerns:** matching stays in `tools/`; the data in `data/` is not rewritten to suit the tool.
- **SOLID O / L:** the tool contract (inputs, outputs, descriptions, errors) does not change; no port or adapter is touched.
- **Configuration over code:** the rule has no threshold or number to configure, so nothing goes to `config.py`. No rule is broken.
- **Clean code:** private helpers with docstrings that explain the *why* (decimals never glue because of #6; neighbours only because of the "S3" / "Q3 45 S line" case), type hints, behavior-named tests in arrange-act-assert form.

## Test plan

- **New automated tests** (decision 3), offline, no keys, no dataset download: in-memory `CarListing` objects, as the current tests. Nothing external to mock: the tool logic depends on no port.
- **Existing tests unchanged:** `uv run pytest` (544 today), `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` (34 contracts) pass. The new tests are committed first and the report pastes their output on the old code.
- **Manual / live checks** (outputs pasted in `04-implementacion.md`, no keys, paths as `<path-to-repo>`):
  - The investigation scripts re-run formally: the strategy table, the 12 gains, the 44 variants that do not recover exactly (with the 11 that find fewer), and the issue's two examples.
  - One real call to `search_similar_listings` over the dataset, timed before and after (investigation 4).
  - The schema and prompt diff against `0439786`, the replay (a), evaluation run 5 on the NVIDIA NIM and Gemini free tiers (zero cost), criteria (b)–(d).
  - Two live questions through `scripts/ask.py` or `POST /chat` with Gemini, pasting the `search_similar_listings` call and its result: "¿Cuánto cuestan las Mazda CX5 2019 que se anuncian?" and "¿Qué precios tienen los Mazda 3 2018 en venta?". They show what the LLM actually sends as `model` (see question 1).
- **What is mocked:** nothing new. CI keeps running without internet or keys (constraint 4).

## Risks and open questions

### Risks

1. **Free-tier limits.** Runs 3 and 4 were made on 2026-11-27 (UTC); a full run uses ~130 requests per provider and Gemini's RPD is 500. If a provider hits its daily limit, the run continues the next day with the same command (records are appended per turn) and the report says so.
2. **Live noise can look like a change.** Gemini ignores the temperature and `search_docs` queries vary (#16). Criteria (a) and (c) exist to tell noise from the fix; nothing in the evaluated path is expected to change.
3. **The rule finds more listings, and some may be a different version of the car.** It only adds matches where the dataset writes the same letters and number in another way, and the 12 measured gains are the same car. But the matching was always "same words", not "same car": "330 i" now also finds "330 330i xDrive", which is an xDrive version, exactly as "330 i" already found "330 i xDrive" today. Nothing new in kind; it is documented in the explanation.
4. **The LLM may not send the spelling the user wrote.** If it splits "Mazda 3" into make "Mazda" and model "3", the listing "Mazda3 i Touring" still does not match: its word is "mazda3", and the requested word is "3". That is the make repeated inside the model name, not a separator between letters and digits (286 listings: "Mazda3", "Mazda6", "MazdaSpeed3"). See question 1.
5. **Model IDs may disappear** from the free tiers, or **the decision rule may flip** by noise: I stop and ask in both cases, as in phases 9 and 10.

### Questions for the coordinator

1. **Model names that repeat the make ("Mazda3" requested as model "3").** It is outside the spec's rule (no separator involved) and closer to the "removing the make from the model" normalisation that issue #20 mentions but `docs/PROYECTO.md` does not ask for. My proposal: do not fix it in this phase; if the live check shows the LLM sending model "3" for "Mazda 3", open an `enhancement` issue with that evidence and list it under "Known issues" in the PR and both READMEs (it is a user-visible miss). If the LLM sends "Mazda 3" or "Mazda3", which this phase fixes, only mention it as a limitation in `docs/explicaciones/fase-11.md`. Alternative: open the issue in any case.
2. **Run 5:** run the full evaluation even though the replay of run 4 shows 0 changes? My proposal: yes, issue #20's "Done when" asks for it, it costs nothing on the free tiers, and it confirms that the tool still behaves the same for the evaluated cases.
3. **Gluing across any separator** (decision 1, last paragraph): is the side effect "ID4" finds "ID.4" acceptable? My proposal: yes; it is consistent with phase 9 ("ID.4" = "ID 4" = "ID-4") and the counts are identical with or without it.

## Out of scope

- Synonyms ("Clase C" / "C-Class"), fuzzy matching, edit distance, or matching by the LLM (excluded by the spec).
- Removing the make from the model name ("3" finding "Mazda3"; question 1).
- The 11 variants where the letters and the number are not neighbours in the listing ("428i" / "428 Gran Coupe i xDrive"): accepted on purpose (investigation 2).
- Any change to the data in `data/`, `docs/DATOS.md`, the price model, `tools/models.py` (tool descriptions), the system prompt, `agent/`, `config.py` or `DEFAULT_PROVIDER`.
- Editing `evals/preguntas.yaml`, adding a case filter to `run_evals.py`, re-running the `nvidia_nim-thinking` variant, or redoing "Examples where they differ" and "Spanish quality".
- Issues #7 and #16 (`docs/PROYECTO.md`: they stay open as documented known issues).
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
