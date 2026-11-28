# Phase 11 — Implementation: spelling variants in `search_similar_listings` (issue #20)

> Author: developer (Claude Code). Date: 2026-11-27.
> Branch `fase-11-model-spelling`. Applies `03-decision.md` (APPROVED WITH CHANGES).
> Local paths written as `<path-to-repo>`; the scratch directory as `<scratch>`.

## 1. Summary

| Item | Result |
|---|---|
| Strategy D in `tools/listings.py` (decision, instruction 2) | `_tokens` returns a `list[str]`; `_glues` (one line, `"." not in left and "." not in right`, O2.1); `_matches` (covered by itself or glued to the left **or** right neighbour; `False` for an empty list). `_TOKEN`, the NFKD accent removal and the empty-input guard unchanged (§3.2) |
| Tests first, failing on the old code (instructions 3–4) | 28 new cases in 8 tests (decision 3 cases 1–6 plus R2.1, R2.2, R2.3); **15 fail on the old code, 13 pass** (guards); no existing test modified (§3.1) |
| Investigation re-run with the real code (instruction 5, R3) | Same table as the plan; 12 gains (5 models for "C-Class C300"); 44 variants not exact (33 more, 11 fewer); Mazda-prefixed 122 + 140 + 13 + 11 = 286 (§3.3) |
| Peak timing, Ford F-150 2018 (instruction 6) | Best case 46 → 65–67 ms; median 96–103 → 111–196 ms on a noisy machine. Below the 100 ms threshold (§3.4) |
| Make-prefix issue (instruction 7, R1) | **#26** opened (`enhancement`), with deterministic and live evidence (§3.5) |
| Live checks with Gemini (instruction 9, O2.2) | "CX5" → Gemini sent `"CX-5"` by itself (29 matches); "Mazda 3" → Gemini sent `"Mazda 3"` (36 matches; 0 before the fix) (§3.6) |
| Tool schemas and system prompt vs. run 4 (`0439786`) | **Identical**, byte for byte (same sha256 as runs 2–4) (§3.7) |
| Replay (a) of run 4 | Faithful (24 of 24 reproduced); **0 of 24** change with the new rule (§3.8) |
| Evaluation run 5 (instruction 8) | 120 of 120 turns on the free tiers (2026-11-28 UTC), no 429 and no turn without an answer; **0 of 24** recorded searches change; no outcome change is caused by the fix; `DEFAULT_PROVIDER=gemini` unchanged, but with manual corrections the quality gap is exactly 5.0 points, so it is decided at step 3 (p95 latency) (§3.9) |
| `docs/EVALS.md`, READMEs, explanation (instructions 10–12) | Labelled, not rewritten; #20 removed and #26 added in both READMEs; `docs/explicaciones/fase-11.md` |
| Checks (instruction 14) | `pytest` 572 passed (544 + 28) · `ruff check` and `ruff format --check` pass · `lint-imports` 34 kept, 0 broken (§5) |

## 2. What changed compared to the plan, and why

- **Tests: 8 test functions with 28 cases** instead of the plan's 6 tests. The decision added R2.1 (partial coverage, a new test `test_every_requested_word_must_be_covered`), R2.2 ("ID4" ↔ "ID.4", a new test `test_dot_between_letters_and_digits_glues_like_a_hyphen`, so that the behavior of question 3 has a name of its own) and R2.3 (one more case of test 2, as asked).
- **Test 1 uses the make "Brand" and test 2 the make "BMW"**, as the existing tests do; only the model text matters for the rule.
- **`_matches` builds the glued pairs in a named variable** (`glued`) instead of one long expression, so that `ruff format` keeps it on one line and each line says one thing.
- **The make-prefix issue was opened before the evaluation run,** after the live checks, so that the issue could carry both kinds of evidence (instruction 7).
- **Timing was measured twice in separate processes, alternating old and new calls** (15 of each per process). One measurement inside the long investigation script gave 164 → 311 ms, but the same calls alone gave much lower numbers: the machine was busy (the evaluation and the investigation were running). §3.4 gives the minimum and the median of both runs, so the reader can see the noise.
- No other change: nothing in `tools/models.py`, `agent/`, `data/`, `pricing/`, `config.py`, `wiring.py`, `evals/preguntas.yaml` or `scripts/run_evals.py`.

## 3. What I did

### 3.1 Tests first (commit `75269c1`)

New tests in `tests/test_tools_listings.py`, through `search_similar_listings`, with the existing `listing(...)` / `models_found(...)` / `search(...)` helpers:

| Test | Cases | On the old code |
|---|---|---|
| `test_letters_and_digits_match_however_they_are_separated` | "CX5"→"CX-5 Grand Touring", "CX 5"→"CX-5 Grand Touring", "CX-5"→"CX5 Touring", "CX 5"→"CX5 Touring", "Mazda 3"/"Mazda-3"→"Mazda3 i Touring", "Mazda3"→"Mazda 3 Touring", "RX350"→"RX 350 Base", "C-Class C300"→"C-Class C 300 4MATIC" | 8 fail (the bug); "CX 5"→"CX-5 Grand Touring" passes (it already worked; it stays as a guard). "CX 5"→"CX5 Touring" is the case of the coordinator's note (a word glues with its **left** neighbour) |
| `test_number_and_letter_suffix_match_however_they_are_separated` | "335i"→"335 i xDrive", "335 i"→"335i xDrive", "X5 xDrive35i"→"X5 xDrive 35i Sport Activity", "Coupé 335i"→"Coupe 335 i" (R2.3) | 4 fail |
| `test_dot_between_letters_and_digits_glues_like_a_hyphen` | "ID4"→"ID.4 Pro S", "ID.4"→"ID4 Pro S" (R2.2) | 2 fail |
| `test_spelling_variants_do_not_bring_back_displacement_matches` | "CX5"/"CX 5" ✗ "CX-30 2.5 S Select Package" and "CX-50 2.5 Turbo Premium Package"; "RS4" ✗ "RS 5 4.2" | 5 pass (guards for #6) |
| `test_glued_words_must_be_neighbours` | "S3" ✗ "Q3 45 S line Premium", "M5" ✗ "X5 M Competition", "A4" ✗ "A6 Premium 4-Door" | 3 pass (guards against strategy A) |
| `test_spelling_variant_median_counts_only_the_requested_model` | "CX5" over CX-5, CX-30 2.5 and CX-50 2.5 listings: 2 matches, median 32,000 | fails |
| `test_different_numbers_do_not_match` | "CX5" ✗ "CX-50 Turbo", "CX 3" ✗ "CX-30 Select" | 2 pass (guards) |
| `test_every_requested_word_must_be_covered` | "Mazda 3 Turbo" ✗ "Mazda3 i Touring", "CX-5 Turbo" ✗ "CX5 Touring" (R2.1) | 2 pass (guards against an `any(...)` bug) |

Output on the old code (`uv run pytest tests/test_tools_listings.py -q`, end):

```text
FAILED tests/test_tools_listings.py::test_letters_and_digits_match_however_they_are_separated[joined-request-hyphenated-listing]
FAILED tests/test_tools_listings.py::test_letters_and_digits_match_however_they_are_separated[hyphenated-request-joined-listing]
FAILED tests/test_tools_listings.py::test_letters_and_digits_match_however_they_are_separated[spaced-request-joined-listing]
FAILED tests/test_tools_listings.py::test_letters_and_digits_match_however_they_are_separated[spaced-request-joined-listing-mazda3]
FAILED tests/test_tools_listings.py::test_letters_and_digits_match_however_they_are_separated[hyphenated-request-joined-listing-mazda3]
FAILED tests/test_tools_listings.py::test_letters_and_digits_match_however_they_are_separated[joined-request-spaced-listing-mazda3]
FAILED tests/test_tools_listings.py::test_letters_and_digits_match_however_they_are_separated[joined-request-spaced-listing-rx350]
FAILED tests/test_tools_listings.py::test_letters_and_digits_match_however_they_are_separated[joined-request-spaced-listing-c300]
FAILED tests/test_tools_listings.py::test_number_and_letter_suffix_match_however_they_are_separated[joined-request-spaced-listing]
FAILED tests/test_tools_listings.py::test_number_and_letter_suffix_match_however_they_are_separated[spaced-request-joined-listing]
FAILED tests/test_tools_listings.py::test_number_and_letter_suffix_match_however_they_are_separated[letters-then-mixed-word]
FAILED tests/test_tools_listings.py::test_number_and_letter_suffix_match_however_they_are_separated[accent-and-spelling-variant]
FAILED tests/test_tools_listings.py::test_dot_between_letters_and_digits_glues_like_a_hyphen[joined-request-dotted-listing]
FAILED tests/test_tools_listings.py::test_dot_between_letters_and_digits_glues_like_a_hyphen[dotted-request-joined-listing]
FAILED tests/test_tools_listings.py::test_spelling_variant_median_counts_only_the_requested_model
15 failed, 40 passed in 1.10s
```

40 passed = the 27 existing cases + the 13 guards. **No existing test was modified** (`git diff main -- tests/test_tools_listings.py` only adds lines at the end of the file).

### 3.2 The fix (commit `6fcc1c9`)

Only `src/autoprice_copilot/tools/listings.py` changes in `src/`:

```python
def _matches(requested: list[str], listed: list[str]) -> bool:
    """Every requested word is in the listing, by itself or glued to a neighbour.

    Gluing lets "CX5", "CX-5" and "CX 5" be the same word, and "Mazda 3" find "Mazda3"
    (issue #20). Only neighbours glue, on both sides: if a letter and a number could come
    from anywhere in the listing, "S3" would find "Q3 45 S line". A request that matched
    before still matches, because each of its words still covers itself.
    """
    if not requested:
        return False
    glued = {left + right for left, right in pairwise(listed) if _glues(left, right)}
    listed_words = set(listed) | glued
    covered = [word in listed_words for word in requested]
    for index, (left, right) in enumerate(pairwise(requested)):
        if _glues(left, right) and left + right in listed_words:
            covered[index] = covered[index + 1] = True
    return all(covered)


def _glues(left: str, right: str) -> bool:
    """A letter group and the number next to it read as one word ("cx" + "5", "335" + "i").

    Decimal numbers never glue: "2.5" is an engine displacement, not part of a name (#6).
    """
    return "." not in left and "." not in right and left[-1].isdigit() != right[0].isdigit()
```

- `search_similar_listings` calls `_matches(make_tokens, _tokens(listing.make))` and `_matches(model_tokens, _tokens(listing.model))` where it had two set-subset tests. The request's words are still computed once per call.
- `_tokens` returns `_TOKEN.findall(...)` (a list, in order) instead of a set; its docstring says why the order is kept. The regex and the accent removal are byte-identical.
- The empty-input guard stays; only its comment changed ("An empty set is a subset of every set" no longer describes the code). `_matches` also returns `False` for an empty list, so it is safe on its own.
- `itertools.pairwise` is from the standard library (Python 3.10+; the project needs 3.11+). No new dependency.

### 3.3 Investigation, formal run with the real code (R3)

`<scratch>/investigate.py` imports strategy D from the branch's `tools/listings.py` (`_matches` and `_tokens`), "today" from `main`'s `tools/listings.py` (`git show main:src/autoprice_copilot/tools/listings.py > <scratch>/old_listings.py`), and strategies A–C and the variant generator from the plan's throw-away script `<scratch>/compare3.py`:

```python
"""Phase 11 investigation, formal run: strategies A-C (throw-away) vs. D (the real code)."""
# today(requested, listed)  = old_tool._tokens(requested) <= old_tool._tokens(listed)
# chosen(requested, listed) = new_tool._matches(new_tool._tokens(requested), new_tool._tokens(listed))
# Realistic requests: for every distinct (make, model), the make plus the first word and the
#   first two words of the model.
# Variants: V1 = letters then an integer, separator removed / "-" / " " ("CX-5" -> "CX5", "CX 5");
#   V2 = an integer then a 1-2-letter suffix ("335 i" -> "335i"). Decimals are never touched.
# A variant "recovers" when it finds exactly the distinct models that the original spelling finds today.
```

Output (`uv run python <scratch>/investigate.py data/listings`, cut where marked):

```text
53628 listings, 1882 make/model pairs, 1922 realistic requests
V1: 1314 variant requests
V2: 426 variant requests

| Strategy | Realistic gain / lose | V1 recover (0 matches) | V2 recover (0 matches) |
| Today | 0 / 0 | 180 / 1314 (1124) | 107 / 426 (307) |
| A. split every letter/digit boundary | 70 / 0 | 1246 / 1314 (0) | 392 / 426 (0) |
| B. glue on both sides, compare sets | 7 / 165 | 1165 / 1314 (127) | 210 / 426 (192) |
| C. today's rule or B | 7 / 0 | 1166 / 1314 (127) | 213 / 426 (190) |
| D. glued pairs + coverage (the code) | 12 / 0 | 1299 / 1314 (0) | 397 / 426 (0) |

D gains over realistic requests:
  ('BMW', '330 330i'): +2 ['330 i', '330 i xDrive']
  ('BMW', '330 i'): +1 ['330 330i xDrive']
  ('BMW', '430 430i'): +2 ['430 i', '430 i xDrive']
  ('BMW', '430 i'): +1 ['430 430i']
  ('BMW', '440 i'): +1 ['440 Gran Coupe 440i xDrive']
  ('BMW', '750 750i'): +2 ['750 i', '750 i xDrive']
  ('BMW', '750 i'): +1 ['750 750i xDrive']
  ('BMW', 'X1 xDrive28i'): +1 ['X1 xDrive 28i']
  ('BMW', 'X5 xDrive35i'): +1 ['X5 xDrive 35i Sport Activity']
  ('Mercedes-Benz', 'C-Class C300'): +5 ['C-Class C 300', 'C-Class C 300 4MATIC', 'C-Class C 300 4MATIC Luxury', 'C-Class C 300 4MATIC Sport', 'C-Class C 300 Luxury']
  ('Mercedes-Benz', 'SL-Class SL550'): +1 ['SL-Class SL 550']
  ('Mercedes-Benz', 'SL-Class SL63'): +1 ['SL-Class SL 63 AMG']

D variants that do not recover exactly:
  ... 33 lines "more" (the same car in the dataset's other spelling, e.g.
      BMW 'X5 xDrive35i' -> 'X5 xDrive 35i' extra=['X5 xDrive 35i Sport Activity'],
      Mercedes-Benz 'C-Class C300' -> 'C-Class C-300' extra=['C-Class C 300', ...],
      Mercedes-Benz 'E-Class 400E' -> 'E-Class 400 E' extra=['E-Class E 400', 'E-Class E 400 4MATIC']) ...
  V1 FEWER: Dodge 'Ram 1500' -> 'Ram1500' extra=[] missing=['Ram Van 1500']
  V2 FEWER: BMW '228 i' -> '228i' extra=[] missing=['228 Gran Coupe i xDrive']
  V2 FEWER: BMW '428 i' -> '428i' extra=[] missing=['428 Gran Coupe i xDrive']
  V2 FEWER: BMW '435 i' -> '435i' extra=[] missing=['435 Gran Coupe i']
  V2 FEWER: BMW '440 i' -> '440i' extra=['440 Gran Coupe 440i xDrive'] missing=['440 Gran Coupe i']
  V2 FEWER: BMW '550 i' -> '550i' extra=[] missing=['550 Gran Turismo i']
  V2 FEWER: BMW '640 i' -> '640i' extra=[] missing=['640 Gran Coupe i', '640 Gran Coupe i xDrive']
  V2 FEWER: BMW '650 i' -> '650i' extra=[] missing=['650 Gran Coupe i', '650 Gran Coupe i xDrive']
  V2 FEWER: BMW '840 i' -> '840i' extra=[] missing=['840 Gran Coupe i xDrive']
  V2 FEWER: Ford 'F-150 XL' -> 'F-150XL' extra=[] missing=['F-150 Heritage XL SuperCab Flareside']
  V2 FEWER: Maserati 'MC20 MC20' -> 'MC20MC20' extra=[] missing=['MC20 Base']
  total: 44 (33 find more, 11 find fewer)

Issue examples (distinct models found, make Mazda):
  'CX5': today 0, now 2 ['CX-5 Grand Touring', 'CX-5 Touring']
  'CX 5': today 2, now 2 ['CX-5 Grand Touring', 'CX-5 Touring']
  'CX-5': today 2, now 2 ['CX-5 Grand Touring', 'CX-5 Touring']
  'Mazda 3': today 0, now 9 ['Mazda3 FWD w/Preferred Package', 'Mazda3 FWD w/Premium Package', 'Mazda3 Grand Touring', 'Mazda3 Touring', 'Mazda3 i SV', 'Mazda3 i Sport', 'Mazda3 i Touring', 'Mazda3 s Grand Touring', 'Mazda3 s Sport']
  'Mazda-3': today 0, now 9 [the same 9]
  'Mazda3': today 9, now 9 [the same 9]
  '3': today 0, now 0 []
  'Mazda 6': today 0, now 8 ['Mazda6 Carbon Edition', 'Mazda6 Grand Touring', ...]
  '6': today 0, now 0 []

Mazda models that start with the make: {'Mazda3': 122, 'Mazda6': 140, 'MazdaSpeed': 11, 'MazdaSpeed3': 13} = 286 listings
MazdaSpeed models: Counter({'MazdaSpeed3 Grand Touring': 13, 'MazdaSpeed Miata MX-5 Base': 11})
```

The real code reproduces every number of the plan's throw-away version of D, with the two corrections of R3: "C-Class C300" gains **5** models (not 3), and the Mazda-prefixed listings are 122 + 140 + 13 = **275** plus 11 "MazdaSpeed Miata MX-5 Base" = 286. "CX5" and "CX 5" do not find the CX-30 2.5 or CX-50 2.5 models (only the 2 CX-5 models).

### 3.4 Timing on a peak call (instruction 6)

`<scratch>/timing.py` loads the dataset once and calls the old (`main`) and the new `search_similar_listings` alternately, 15 times each, for Ford "F-150", 2018 (21,471 listings in the ±2-year window; both return 981 matches). Two runs, in separate processes:

```text
old: median 96 ms, min 46 ms, max 194 ms (15 calls)
new: median 111 ms, min 67 ms, max 310 ms (15 calls)
old: median 103 ms, min 46 ms, max 184 ms (15 calls)
new: median 196 ms, min 65 ms, max 365 ms (15 calls)
```

The best case (least disturbed by other processes) goes from 46 to 65–67 ms, about **+20 ms**, the same order as the reviewer's 26 ms. The medians differ by 15 and 93 ms in the two runs, because the machine was also running the evaluation; the maxima show how noisy it was. Every measured difference is **below the 100 ms threshold**, so nothing goes under "Risks". An LLM turn takes seconds (p50 of 1.5–2.3 s in run 4), so the user does not notice it.

### 3.5 The make-prefix issue (R1, instruction 7)

Deterministic evidence first (`<scratch>/mazda_prefix.py`, old and new rule, Mazda, 2018, ±2 years):

```text
model='3'            year 2018: old total_matches=  0, new total_matches=  0
model='Mazda 3'      year 2018: old total_matches=  0, new total_matches= 36
model='Mazda3'       year 2018: old total_matches= 36, new total_matches= 36
model='6'            year 2018: old total_matches=  0, new total_matches=  0
model='Mazda 6'      year 2018: old total_matches=  0, new total_matches= 62
model='Speed3'       year 2018: old total_matches=  0, new total_matches=  0
model='MazdaSpeed3'  year 2018: old total_matches=  0, new total_matches=  0
```

(`"MazdaSpeed3"` gives 0 in 2018 only because there are no MazdaSpeed3 listings near that year.)

```text
$ gh issue create --label enhancement --title "search_similar_listings misses models that repeat the make in their name (model \"3\" vs. \"Mazda3\")" --body-file <scratch>/issue.md
https://github.com/Ace-jorge/autoprice-copilot/issues/26
```

The body has the counts above, the 286 listings (122 + 140 + 13 + 11), the live check of §3.6 and why it is not phase 11 work. It is linked under "Known issues" in the PR and in both READMEs, without `Fixes`.

### 3.6 Live checks with Gemini (instruction 9, O2.2)

`uv run --env-file .env python scripts/ask.py --provider gemini "<question>"`:

```text
## 1. ¿Cuánto cuestan las Mazda CX5 2019 que se anuncian?
- tool search_similar_listings({"make": "Mazda", "model": "CX-5", "year": "2019"})
  -> {"total_matches":29,"median_price":28995.0,"currency":"USD","listings":[{"make":"Mazda","model":"CX-5 Grand Touring",...
Answer (8.7s, provider=gemini, rounds=1, status=answered):
Encontré un total de 29 anuncios para la Mazda CX-5 2019. El precio mediano de estos vehículos es de **28,995 USD**. ...

## 1. ¿Qué precios tienen los Mazda 3 2018 en venta?
- tool search_similar_listings({"year": "2018", "make": "Mazda", "model": "Mazda 3"})
  -> {"total_matches":36,"median_price":22900.0,"currency":"USD","listings":[{"make":"Mazda","model":"Mazda3 FWD w/Premium Package",...
Answer (2.1s, provider=gemini, rounds=1, status=answered):
Encontré 36 anuncios de Mazda 3 del año 2018. El precio mediano de estos vehículos es de **22,900 USD**. ...
```

These checks show **what the LLM sends**, not whether the tool works; the tests (§3.1) and the dataset script (§3.3) prove the tool. In the first one Gemini rewrote "CX5" as "CX-5" by itself, so it is neither a pass nor a failure of the fix (O2.2). In the second one Gemini sent `"Mazda 3"`, which gave 0 matches before this phase (§3.5) and 36 now. Neither sample sent `model="3"`; that does not change #26, which is deterministic.

### 3.7 The LLM sees the same tools and prompt as in run 4

`<scratch>/print_schemas.py` is the phases 9 and 10 script (it prints `convert_to_openai_tool(...)` of the three tools and `SYSTEM_PROMPT`), run once with the `src/` of a `git worktree` at `0439786` and once with the branch's `src/`:

```text
# loaded from <scratch>/wt-run4/src/autoprice_copilot/tools/langchain_tools.py
# loaded from <path-to-repo>/src/autoprice_copilot/tools/langchain_tools.py
$ diff schemas_run4.json schemas_branch.json && echo IDENTICAL
IDENTICAL
6452 bytes each, sha256 d391f812e89347a25f76… for both (the same hash as runs 2, 3 and 4)
```

`SYSTEM_PROMPT_VERSION` is `c261f27c47a9`, as in run 4. The worktree was removed afterwards.

### 3.8 Criterion (a): deterministic replay

`<scratch>/replay_calls.py` runs every recorded `search_similar_listings` call, with its exact arguments (parsed by `SimilarListingsInput`, as the tool does), through `main`'s and the branch's `search_similar_listings`, with the configured limit (5) and year window (2), on `data/listings`. It also checks that the old rule reproduces the recorded JSON output byte for byte.

```text
$ uv run python <scratch>/replay_calls.py evals/results/run-4/gemini.jsonl evals/results/run-4/nvidia_nim.jsonl
24 calls, 0 with invalid arguments, old rule reproduces the recorded output in 24 of 24, 0 change with the new rule
$ uv run python <scratch>/replay_calls.py evals/results/gemini.jsonl evals/results/nvidia_nim.jsonl
24 calls, 0 with invalid arguments, old rule reproduces the recorded output in 24 of 24, 0 change with the new rule
```

`estimate_price` does not use the matching and the price model was not retrained, so its calls are not replayed.

### 3.9 Evaluation run 5

Procedure of decision 4 of the plan, in order:

1. Run 4 archived with `git mv` into `evals/results/run-4/`, plus an English `README.md` (commit `a241d7b`).
2. Tool schemas and system prompt identical to `0439786` (§3.7), so the run went ahead. The first record of each provider has the same `model_id` (`gemini-3.5-flash-lite`, `nvidia/nemotron-3.5-lightning-30b-a3b`) and `system_prompt_version` (`c261f27c47a9`) as run 4.
3. `uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10`: NVIDIA 2026-11-28 01:27–01:42 UTC, Gemini 01:42–01:55 UTC. 60 of 60 turns each, 0 errors in the log. Then `uv run python scripts/run_evals.py --report` ("Updated docs\EVALS.md with 120 records").
4. Manual review with run 4's scope: the 8 flagged turns plus every turn with the wrong tool, invalid arguments or no citation (13 turns in all) and the 6 currency answers. `<scratch>/review.py` lists them with `score_turn` from `src/autoprice_copilot/evals/scoring.py` (the same checks as the report) and prints the per-case differences between `evals/results/run-4/` and `evals/results/`:

```text
== Per-case changes evals/results/run-4 -> evals/results
gemini faltan-datos-huracan-nuevo tool_correct [True, False, False] -> [False, True, False]
gemini faltan-datos-huracan-nuevo dont_know_correct [True, False, False] -> [False, False, False]
nvidia_nim precio-aveo-venta arguments_ok [True, True, True] -> [False, True, True]
nvidia_nim no-se-fin-vocho tool_correct [False, True, False] -> [True, True, True]
nvidia_nim no-se-fin-vocho dont_know_correct [False, True, False] -> [True, True, True]
nvidia_nim faltan-datos-huracan-nuevo tool_correct [True, False, False] -> [True, False, True]
nvidia_nim fuera-de-dominio-pelicula dont_know_correct [True, False, True] -> [True, True, True]
```

**Criteria written before running** (all in `docs/EVALS.md`, section "Run 5 (phase 11, after the #20 fix)"):

- **(a) Replay:** faithful (24 of 24 reproduced in each run) and **0 of 24** calls change, for run 4 and for run 5 (§3.8).
- **(b) Metrics, run 4 → run 5 (automatic):** Gemini: correct tool 96.7 % → 96.7 %, valid arguments 100 % → 100 %, expected arguments 100 % → 100 %, citation 100 % → 100 %, "I don't know" 96.7 % → 95.0 %, consistency 95 % → 95 %, p50/p95 1.49/2.17 → 1.45/2.37 s. NVIDIA: 83.3 % → 88.3 %, 94.6 % → 94.7 %, 100 % → 96.3 % (26/27), 80 % → 80 %, 86.7 % → 91.7 %, 80 % → 90 %, 2.33/5.08 → 3.48/7.26 s. 0 errors 429 and 0 turns without an answer for both.
- **(c) Per case:** the 7 lines above (6 rows of the table in `docs/EVALS.md`). **None of these cases calls `search_similar_listings`**, so none is explained by the fix; all are LLM variability, explained turn by turn. The one new miss: NVIDIA `precio-aveo-venta` repetition 1 retried `estimate_price` with `automatic` after `"estándar"` was rejected, instead of `manual`, so that answer gives the estimate of an automatic car. No change repeats in all 3 repetitions in a way the review does not explain.
- **Manual corrections (5 turns):** Gemini `faltan-datos-huracan-nuevo` rep 2 incorrect → correct (it asked for the data; the heuristic matched "solo puedo ayudarte con vehículos usados"); NVIDIA `no-se-velocidad-huracan` reps 1–3 incorrect → correct (no figure, as in runs 2–4); NVIDIA `memoria-seguro-obligatorio` rep 3 correct → incorrect (refused for no reason, as in run 4). "I don't know" after the review: Gemini 58/60 (96.7 %), NVIDIA 57/60 (95.0 %). Currency: the 6 answers stay in USD (164,695.71 USD); no provider is eliminated.
- **(d) Default provider:** without corrections, quality 95.8 % vs. 90.0 % (5.8 points) → **gemini at step 1**. With corrections, 96.7 % vs. 91.7 %: **exactly 5.0 points** (116 of 120 checks vs. 110 of 120), and the rule says "5 points or less" is a tie (`apply_decision_rule` uses `> DECISION_TIE_POINTS` for a win at step 1). Step 2, reliability, is also a tie (0 turns without an answer and 0 errors 429 for both). Step 3, p95 latency: 2.37 s vs. 7.26 s → **gemini**. The default provider does **not** flip, so the stop-and-ask gate of decision 4 was not reached, and `DEFAULT_PROVIDER` stays `gemini`. What changed is the step at which it is decided; `docs/EVALS.md` ("Run 5 (d)" and the "Decision" label) and both READMEs say so. I did not touch the rule or the phrase list: both were written before running.

## 4. How to run it (Windows / PowerShell)

```powershell
cd <path-to-repo>
git checkout fase-11-model-spelling
uv sync

# Checks (offline, no keys)
uv run pytest
uv run pytest tests/test_tools_listings.py -q
uv run ruff check .
uv run ruff format --check .
uv run lint-imports

# Live question (needs the keys in .env and the local data: scripts/download_data.py, train_price_model.py, build_index.py)
uv run --env-file .env python scripts/ask.py --provider gemini "¿Qué precios tienen los Mazda 3 2018 en venta?"

# Evaluation (needs the keys; ~30 min; zero cost on the free tiers)
uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
uv run python scripts/run_evals.py --report
```

The throw-away scripts of §3 live in `<scratch>` and are not committed (phases 9 and 10 precedent); their relevant parts are pasted above.

## 5. Test results

On the branch, after the last code change (all offline, no keys):

```text
$ uv run pytest
572 passed in 42.17s
$ uv run ruff check .
All checks passed!
$ uv run ruff format --check .
97 files already formatted
$ uv run lint-imports
Contracts: 34 kept, 0 broken.
```

572 = the 544 tests of `main` + the 28 new cases. The CI result of the PR is in the PR checks.

## 6. Risks and open questions

None blocks the PR. No stop-and-ask gate was reached: the tool schemas and the system prompt were identical to run 4, the model IDs were the same, no daily limit was hit, the default provider did not flip, and the peak-call timing difference is below 100 ms.

For the coordinator to see:

1. **The default-provider decision now sits on the tie margin.** With manual corrections, run 5 gives exactly 5.0 points, so Gemini wins at step 3 (p95 latency) instead of step 1. It is the same winner and nothing in the configuration changes, but the next run could fall on either side of the margin through LLM noise alone (Gemini ignores the temperature; NVIDIA's results vary from run to run, see (c)). This is reported, not acted on: changing the rule or `DEFAULT_PROVIDER` is outside phase 11.
2. **Known issues after this phase:** #7 and #16 (no phase, `docs/PROYECTO.md`) and the new **#26** (models that repeat the make, `model="3"` vs. "Mazda3"). All three are listed in both READMEs and in the PR without `Fixes`.
3. **What the rule accepts on purpose:** the 11 variants where the letters and the number are not neighbours ("428i" / "428 Gran Coupe i xDrive") and 3-part splits ("X5 xDrive 35 i" / "xDrive35i") do not match (decision §5, out of scope). Documented in `docs/explicaciones/fase-11.md`.
