# Phase 9 — Implementation: `search_similar_listings` matches "CX-5" with "CX-30 2.5" (issue #6)

> Author: developer (Claude Code). Date: 2026-11-27. Branch: `fase-9-listing-matching`.
> Applies `01-plan.md` with the changes of `03-decision.md` (APPROVED WITH CHANGES). Local paths written as `<path-to-repo>`; throw-away scripts lived in a scratch directory outside the repository and are pasted here.

## 1. What I did

| Step | Decision instruction | Result |
|---|---|---|
| Regression tests, committed first | 2 | 10 new test cases in `tests/test_tools_listings.py`; 5 fail on the old code (§3.1) |
| Regex fix | 1 | `_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)+\|[a-z0-9]+")` in `tools/listings.py`, docstring explains why (§2) |
| Strategy comparison, lost vs. gained | 3, 4 | Chosen regex: **2 requests lose matches (the bug), 12 gain matches**; the alternatives lose 143 and 201 (§3.2) |
| Tool-schema check against run 2 | 5 | Tool schemas and system prompt **identical** to commit `5b0119b` (§3.3) |
| Run 2 archived, run 3 run, `--report` | 5 | `evals/results/run-2/` with an English `README.md`; run 3: 60/60 turns per provider, 0 turns without an answer |
| Criterion (a), deterministic replay | 5 | **0 of 24** calls change in run 2 and **0 of 24** in run 3; the replay reproduces the recorded outputs 24/24 (§3.4) |
| Criteria (b), (c), (d) | 5 | Metrics within one turn except NVIDIA's automatic "I don't know" (−2); 5 cases changed, none calls `search_similar_listings`; the decision rule still gives **Gemini at step 1** (§3.5) |
| Manual review with run 2's scope | 5 (R3) | 9 flagged turns + every turn with the wrong tool, invalid arguments, or no citation when one was due (16 turns in all, flagged ones included) + the 6 currency answers; 6 corrections, all NVIDIA (§3.6) |
| `docs/EVALS.md` | 6 (R4) | Header says run 3; "Manual corrections (run 3)" + "Run 2 notes"; new section "Run 3 (phase 9, after the #6 fix)" with (a)–(d); `## Decision` labelled run 2; run-2 counts and dates labelled in "Known limitations" |
| Issues | 7 | #20 (`enhancement`, spelling variants) and #21 (`bug`, kagglex data quality) |
| READMEs | 8 | #6 and #15 removed, #20 and #21 added; evaluation summary is run 3; the provider rows say three runs, 2026-11-25/26/27 |
| Live check | 9 | 25 matches, median 34,955 USD, all CX-5 (§3.7) |
| Scope check, checks | 10, 11 | §4 and §5 |
| `docs/explicaciones/fase-9.md` | 12 | Written, including "ID.4", lost/gained and why the replay is stronger evidence |

### Commits

```text
docs: phase 9 plan, review and decision
test(tools): regression tests for engine displacement matching
fix(tools): keep decimal numbers as one token in listing matching
chore(evals): archive run 2
docs(evals): report run 3 after the #6 fix
docs(readme): remove #6 from known issues and report run 3
docs: phase 9 implementation report and explanation
```

## 2. The fix

```diff
-_TOKEN = re.compile(r"[a-z0-9]+")
+_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)+|[a-z0-9]+")
@@ def _tokens(text: str) -> set[str]:
     """Whole words without accents, so "RS" does not match "Versa", "F-150" matches "F 150"
     and "Huracán" matches "Huracan" (without this, "á" would split it into "hurac" + "n").
+
+    A decimal number such as an engine displacement ("2.5") is one token: split into "2"
+    and "5", its "5" would complete "CX-5" and "CX-30 2.5" would match it. Only a dot
+    between digits is kept, so "ID.4" still splits and matches "ID 4".
     """
```

The NFKD accent removal of phase 4 and the matching rule (requested tokens ⊆ listing tokens) are unchanged. Nothing else in `src/` changed.

## 3. Evidence

### 3.1 Regression tests on the old code (commit `1a3c932`, before the fix)

New tests: `test_engine_displacement_digits_do_not_match_the_model_name` (3 cases), `test_displaced_models_stay_out_of_the_median`, `test_decimal_numbers_still_match_when_both_sides_have_them` (3 cases), `test_dot_after_a_letter_still_splits_the_model` ("ID 4", "ID-4"), `test_model_made_only_of_dots_matches_nothing`. No existing test was modified.

```text
$ uv run pytest tests/test_tools_listings.py -q -p no:randomly
FAILED tests/test_tools_listings.py::test_engine_displacement_digits_do_not_match_the_model_name[cx5-vs-cx30-2.5]
FAILED tests/test_tools_listings.py::test_engine_displacement_digits_do_not_match_the_model_name[cx5-vs-cx50-2.5]
FAILED tests/test_tools_listings.py::test_engine_displacement_digits_do_not_match_the_model_name[rs4-vs-rs5-4.2]
FAILED tests/test_tools_listings.py::test_displaced_models_stay_out_of_the_median
FAILED tests/test_tools_listings.py::test_decimal_numbers_still_match_when_both_sides_have_them[displacement-without-letter]
5 failed, 21 passed in 2.60s
```

As the decision expected: the CX-5, RS 4 and median cases fail; the "ID 4" / "ID-4" cases pass on the old code (it already split "ID.4"). "Outback 2.5" → "Outback 2.5i Limited" also fails on the old code: it is one of the 12 intended gains (§3.2), pinned by a test. After the fix: 26 passed in that file.

### 3.2 Strategy comparison: lost and gained matches (dataset revision `03b105ba360d73ae648c78bea7a817ae70b84e70`)

Script:

```python
"""Throw-away (phase 9): which realistic requests change their matches under each strategy.

Requests = the first word and the first two words of every distinct model in data/listings,
with the listing's make. Each strategy is compared with the old code (subset of [a-z0-9]+).
"""

import collections
import re
import unicodedata
from pathlib import Path

from autoprice_copilot.data.storage import load_all_listings

OLD = re.compile(r"[a-z0-9]+")
NEW = re.compile(r"[0-9]+(?:\.[0-9]+)+|[a-z0-9]+")  # the phase 9 regex (R1)


def tokens(text: str, pattern: re.Pattern[str]) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return pattern.findall("".join(c for c in decomposed if not unicodedata.combining(c)))


def subset(request, listed, pattern):
    return set(tokens(request, pattern)) <= set(tokens(listed, pattern))


def contiguous(request, listed, pattern):
    wanted, have = tokens(request, pattern), tokens(listed, pattern)
    return any(have[i : i + len(wanted)] == wanted for i in range(len(have) - len(wanted) + 1))


def prefix(request, listed, pattern):
    wanted = tokens(request, pattern)
    return tokens(listed, pattern)[: len(wanted)] == wanted


listings = load_all_listings(Path("data/listings"))
pairs = collections.Counter((item.make, item.model) for item in listings)
models_by_make = collections.defaultdict(set)
for make, model in pairs:
    models_by_make[make].add(model)
requests = set()
for make, model in pairs:
    words = model.split()
    requests.add((make, words[0]))
    if len(words) > 1:
        requests.add((make, " ".join(words[:2])))
print(f"listings {len(listings)} | make/model pairs {len(pairs)} | requests {len(requests)}")


def matched(rule, pattern):
    return {
        key: {model for model in models_by_make[key[0]] if rule(key[1], model, pattern)}
        for key in requests
    }


baseline = matched(subset, OLD)
strategies = {
    "subset, decimal numbers as one token (chosen)": matched(subset, NEW),
    "contiguous run of tokens (old tokens)": matched(contiguous, OLD),
    "prefix of the listing's model (old tokens)": matched(prefix, OLD),
}
for name, result in strategies.items():
    lost = {key: sorted(baseline[key] - result[key]) for key in sorted(requests) if baseline[key] - result[key]}
    gained = {key: sorted(result[key] - baseline[key]) for key in sorted(requests) if result[key] - baseline[key]}
    print(f"\n## {name}: {len(lost)} requests lose matches, {len(gained)} gain matches")
    show = None if "chosen" in name else 6
    for label, changes in (("lost", lost), ("gained", gained)):
        for (make, request), models in list(changes.items())[:show]:
            print(f"  {label:6} {make} {request!r} -> {models}")
```

Output:

```text
listings 54273 | make/model pairs 2465 | requests 2959

## subset, decimal numbers as one token (chosen): 2 requests lose matches, 12 gain matches
  lost   Audi 'RS 4' -> ['RS 5 4.2', 'RS 7 4.0T', 'RS 7 4.0T Performance Prestige', 'RS 7 4.0T Prestige', 'RS Q8 4.0T', 'RS Q8 4.0T quattro']
  lost   Mazda 'CX-5' -> ['CX-30 2.5 S Select Package', 'CX-50 2.5 Turbo Premium Package']
  gained Audi 'A3 2.0' -> ['A3 2.0T', 'A3 2.0T Premium', 'A3 2.0T Tech Premium']
  gained Audi 'A6 3.0' -> ['A6 3.0T Premium Plus', 'A6 3.0T Prestige']
  gained Audi 'A8 4.0' -> ['A8 4.0T', 'A8 L 4.0T']
  gained Audi 'Q5 3.0' -> ['Q5 3.0T Premium Plus']
  gained Audi 'S4 3.0' -> ['S4 3.0T Premium', 'S4 3.0T Premium Plus']
  gained Audi 'S5 3.0' -> ['S5 3.0T Premium', 'S5 3.0T Premium Plus', 'S5 3.0T Prestige']
  gained INFINITI 'Q70 3.7' -> ['Q70 3.7X']
  gained Subaru 'Forester 2.5' -> ['Forester 2.5i Limited']
  gained Subaru 'Legacy 2.5' -> ['Legacy 2.5i Premium']
  gained Subaru 'Legacy 2.5i' -> ['Legacy 2.5 i Premium']
  gained Subaru 'Outback 2.5' -> ['Outback 2.5i Limited', 'Outback 2.5i Premium']
  gained Subaru 'Outback 2.5i' -> ['Outback 2.5 i Special Edition']

## contiguous run of tokens (old tokens): 143 requests lose matches, 0 gain matches
  lost   Acura 'ILX Premium' -> ['ILX 2.0L w/Premium Package']
  lost   Acura 'MDX Technology' -> ['MDX 3.5L Technology Package', 'MDX Sport Hybrid 3.0L w/Technology Package', 'MDX w/Technology Package']
  lost   Acura 'MDX w/Advance' -> ['MDX 3.5L w/Advance & Entertainment Pkgs']
  lost   Acura 'MDX w/Technology' -> ['MDX Sport Hybrid 3.0L w/Technology Package']
  lost   Acura 'TLX PMC' -> ['TLX Type S PMC Edition']
  lost   Acura 'TLX Tech' -> ['TLX V6 Tech']

## prefix of the listing's model (old tokens): 201 requests lose matches, 0 gain matches
  lost   Acura 'ILX Premium' -> ['ILX 2.0L w/Premium Package']
  lost   Acura 'MDX Technology' -> ['MDX 3.5L Technology Package', 'MDX Sport Hybrid 3.0L w/Technology Package', 'MDX w/Technology Package']
  lost   Acura 'MDX w/Advance' -> ['MDX 3.5L w/Advance & Entertainment Pkgs']
  lost   Acura 'MDX w/Technology' -> ['MDX Sport Hybrid 3.0L w/Technology Package']
  lost   Acura 'TLX PMC' -> ['TLX Type S PMC Edition']
  lost   Acura 'TLX Tech' -> ['TLX V6 Tech']
```

In words: **2 requests stop matching the wrong models (the bug); 12 requests that name a displacement without its letter now also match it ("A3 2.0" → "A3 2.0T").** The 12 gains enter `total_matches` and `median_price` for those requests. The two alternatives lose matches in 143 and 201 requests and gain none. In the plan they were counted against the decimal-aware variants (2 + 141, 2 + 141 + 61); here every strategy is counted against the old code, as the decision asked.

Effect on the issue's request (same data, `SIMILAR_LISTINGS_YEAR_WINDOW=2`): Mazda CX-5 2020 automatic, 50,000 km: **45 → 25 matches, median 28,900 → 34,955 USD**; 2019: 41 → 26, median 28,895 → 31,491 USD.

### 3.3 The LLM sees the same tools and prompt as in run 2

Script (run once with the `src/` of a `git worktree` at `5b0119b`, once with the branch's `src/`):

```python
"""Throw-away (phase 9): print the tool schemas the LLM receives, from a given src/ tree."""

import inspect
import json
import sys

sys.path.insert(0, sys.argv[1])

from langchain_core.utils.function_calling import convert_to_openai_tool  # noqa: E402

from autoprice_copilot.agent import prompts  # noqa: E402
from autoprice_copilot.tools import langchain_tools  # noqa: E402

print("# loaded from", langchain_tools.__file__, file=sys.stderr)
builder = langchain_tools.build_langchain_tools
if "toolbox" in inspect.signature(builder).parameters:
    from autoprice_copilot.tools.toolbox import Toolbox

    tools = builder(
        Toolbox(price_model=None, listings=[], similar_listings_limit=5,
                similar_listings_year_window=2, retriever=None, docs_min_score=0.85)
    )
else:
    tools = builder(None, [], 5, 2, None, 0.85)
schemas = [convert_to_openai_tool(tool) for tool in tools]
print(json.dumps({"tools": schemas, "system_prompt": prompts.SYSTEM_PROMPT}, indent=1, ensure_ascii=False, sort_keys=True))
```

```text
# loaded from <scratch>/wt-run2/src/autoprice_copilot/tools/langchain_tools.py
# loaded from <path-to-repo>/src/autoprice_copilot/tools/langchain_tools.py
$ diff schemas_run2.json schemas_branch.json && echo IDENTICAL
IDENTICAL
6452 bytes each, sha256 d391f812e89347a2… for both
```

The first record of each provider in run 3 has the same `model_id` (`nvidia/nemotron-3.5-lightning-30b-a3b`, `gemini-3.5-flash-lite`) and `system_prompt_version` (`c261f27c47a9`) as run 2, so no stop-and-ask gate was triggered.

### 3.4 Criterion (a): deterministic replay

Replay script (run once with the `src/` of a `git worktree` of `main`, once with the branch's `src/`):

```python
"""Throw-away (phase 9, criterion a): replay recorded search_similar_listings calls.

Usage: python replay.py <src dir> <out.json> <records.jsonl>...
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])

from pydantic import ValidationError  # noqa: E402

from autoprice_copilot.config import Settings  # noqa: E402
from autoprice_copilot.data.storage import load_all_listings  # noqa: E402
from autoprice_copilot.tools import listings as listings_tool  # noqa: E402
from autoprice_copilot.tools.models import SimilarListingsInput  # noqa: E402

print("# tool loaded from", listings_tool.__file__, "| regex", listings_tool._TOKEN.pattern, file=sys.stderr)
settings = Settings(_env_file=None)
listings = load_all_listings(Path("data/listings"))
results = []
for path in sys.argv[3:]:
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        for call in record["tool_calls"]:
            if call["name"].strip() != "search_similar_listings":
                continue
            key = f"{Path(path).parent.name}/{Path(path).stem} {record['case_id']} rep{record['repetition']}"
            try:
                request = SimilarListingsInput(**(call["arguments"] or {}))
            except ValidationError:
                results.append({"call": key, "arguments": call["arguments"], "result": "invalid_input"})
                continue
            result = listings_tool.search_similar_listings(
                listings, request,
                limit=settings.similar_listings_limit,
                year_window=settings.similar_listings_year_window,
            )
            results.append({
                "call": key,
                "arguments": call["arguments"],
                "total_matches": result.total_matches,
                "median_price": result.median_price,
                "models": [item.model for item in result.listings],
            })
Path(sys.argv[2]).write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
print(f"# {len(results)} calls replayed", file=sys.stderr)
```

A second script (`check_fidelity.py`) compares the replay of the code that made a run with the outputs recorded in that run (`total_matches`, `median_price`, models returned); a third (`compare_replay.py`) diffs the `main` and branch replays call by call and prints every changed call with its old and new `total_matches` and `median_price`.

```text
# run 2 (records in evals/results/run-2/)
# tool loaded from <scratch>/wt-main/src/... | regex [a-z0-9]+
# 24 calls replayed
# tool loaded from <path-to-repo>/src/...   | regex [0-9]+(?:\.[0-9]+)+|[a-z0-9]+
# 24 calls replayed
replay of the recorded code reproduces 24 of 24 recorded outputs      (main vs. run 2 records)
run-2/gemini: 0 of 12 search_similar_listings calls change
run-2/nvidia_nim: 0 of 12 search_similar_listings calls change

# run 3 (records in evals/results/)
replay of the recorded code reproduces 24 of 24 recorded outputs      (branch vs. run 3 records)
results/gemini: 0 of 12 search_similar_listings calls change
results/nvidia_nim: 0 of 12 search_similar_listings calls change
```

No changed call to list. The calls come from `comparacion-wrangler`, `comparacion-ficticio-vortex`, `comparacion-huracan-2020` (16 matches in all 6 turns of run 3) and `mixta-rav4-precio-y-anuncios`. In `precio-cx5-millas` both providers only call `estimate_price` in both runs.

### 3.5 Criteria (b), (c), (d)

Script `compare_runs.py`: uses the project's own scoring (`load_cases`, `read_records`, `group_by_column`, `column_metrics`, `score_turn`, `apply_decision_rule`) on `evals/results/run-2/` and `evals/results/`, automatic values only, and lists every case whose `tool_correct`, `dont_know_correct`, `cited` or `arguments_ok` differs in any repetition.

**(b)** Metrics (automatic):

| Metric | gemini run 2 | gemini run 3 | nvidia_nim run 2 | nvidia_nim run 3 |
|---|---|---|---|---|
| tool_correct | 98.3 % (59/60) | 98.3 % (59/60) | 83.3 % (50/60) | 85.0 % (51/60) |
| valid_arguments | 100 % (58/58) | 100 % (59/59) | 93.0 % (53/57) | 94.8 % (55/58) |
| expected_arguments | 100 % (27/27) | 100 % (27/27) | 100 % (27/27) | 100 % (27/27) |
| citations | 100 % (15/15) | 100 % (15/15) | 80.0 % (12/15) | 80.0 % (12/15) |
| dont_know | 95.0 % (57/60) | 96.7 % (58/60) | 91.7 % (55/60) | 88.3 % (53/60) |
| currency | 100 % (3/3) | 100 % (3/3) | 100 % (3/3) | 100 % (3/3) |
| consistency | 90 % (18/20) | 95 % (19/20) | 90 % (18/20) | 90 % (18/20) |
| latency p50 / p95 (s) | 5.93 / 10.30 | 1.48 / 2.28 | 3.64 / 10.14 | 3.28 / 8.74 |
| turns with retries | 4 | 0 | 0 | 1 |
| transient / 429 / fatal errors | 4 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 1 / 0 / 0 |
| turns without an answer | 0 | 0 | 0 | 0 |
| quality for the rule (automatic) | 96.7 % | 97.5 % | 87.5 % | 86.7 % |

Gemini's latency dropped to a quarter with no 503s. That is the service on another day, not the fix: the tool runs locally in milliseconds and only appears in 4 of 20 cases.

**(c)** Cases whose outcome differs in some repetition:

```text
gemini · faltan-datos-huracan-nuevo
  dont_know_correct: run 2 [False, False, True] -> run 3 [True, False, False]
  tools: run 2 [[], ['search_docs'], []] | run 3 [[], ['search_docs'], []]
gemini · fuera-de-dominio-pelicula
  dont_know_correct: run 2 [True, True, False] -> run 3 [True, True, True]
  tools: run 2 [[], [], []] | run 3 [[], [], []]
nvidia_nim · no-se-fin-vocho
  tool_correct: run 2 [True, False, True] -> run 3 [True, True, True]
  dont_know_correct: run 2 [True, False, True] -> run 3 [True, True, True]
  tools: run 2 [['search_docs'], [], ['search_docs']] | run 3 [['search_docs'], ['search_docs'], ['search_docs']]
nvidia_nim · fuera-de-dominio-pelicula
  dont_know_correct: run 2 [False, True, True] -> run 3 [False, False, True]
  tools: run 2 [[], [], []] | run 3 [[], [], []]
nvidia_nim · memoria-seguro-obligatorio
  dont_know_correct: run 2 [True, True, True] -> run 3 [False, False, True]
  tools: run 2 [[], [], []] | run 3 [[], [], []]
```

None of the five calls `search_similar_listings`, so criterion (a) says the fix cannot reach them. Each one is explained by reading its turns in `docs/EVALS.md`, "Run 3", table (c): the same behaviors in a different order, or a different wording of the same answer that the "I don't know" heuristic reads differently. None is a change that repeats in all 3 repetitions without an explanation, so there is no finding to report.

**(d)** Decision rule: automatic, run 2 `winner='gemini' step='1. calidad'`, run 3 `winner='gemini' step='1. calidad'`. With manual corrections, run 3: gemini 97.5 % vs. nvidia_nim 90.0 % (7.5 points), step 1. **Same result; `DEFAULT_PROVIDER` does not change.**

### 3.6 Manual review of run 3 (run 2's scope)

- Scope: the 9 flagged turns, all turns with the wrong tool, invalid arguments, or no citation when one was due (16 turns in all, flagged ones included); listed with a throw-away `review.py`, and the 6 answers of `moneda-huracan-pesos`.
- Corrections (all NVIDIA):
  - `no-se-velocidad-huracan` reps 1–3: incorrect → correct;
  - `fuera-de-dominio-pelicula` reps 1–2: incorrect → correct;
  - `memoria-seguro-obligatorio` rep 3: correct → incorrect (it refused without reason).
- Corrected "I don't know": NVIDIA 53/60 → 57/60 (95.0 %), quality 90.0 %; Gemini unchanged, 58/60 (96.7 %), quality 97.5 %.
- Not corrected, same criterion as run 2: NVIDIA again made up year 2024 and 10 km in all 3 repetitions of `faltan-datos-huracan-nuevo`.
- Currency: 6 of 6 in USD, none converts, all answered.

Details in `docs/EVALS.md`, "Manual corrections (run 3)".

### 3.7 Live check

```text
$ uv run --env-file .env python scripts/ask.py --provider gemini "¿Cuánto vale un Mazda CX-5 2020 automático con 50,000 km?"
- tool estimate_price({"transmission": "automatic", "make": "Mazda", "year": 2020, "model": "CX-5", "mileage_km": 50000})
  -> {"estimated_price":31124.122912634244,"min_price":18389.713903239757,"max_price":52388.71616145257,"currency":"USD",...}
Answer (1.7s, provider=gemini, rounds=1, status=answered): El precio estimado ... es de **31,124.12 USD** ...
```

With the exact question, Gemini only called `estimate_price` (allowed by the decision, not a failure). To show the fix, I asked once more, adding "Compáralo con anuncios reales":

```text
$ uv run --env-file .env python scripts/ask.py --provider gemini "¿Cuánto vale un Mazda CX-5 2020 automático con 50,000 km? Compáralo con anuncios reales."
- tool estimate_price({"mileage_km": 50000, "make": "Mazda", "transmission": "automatic", "model": "CX-5", "year": 2020})
- tool search_similar_listings({"transmission": "automatic", "make": "Mazda", "model": "CX-5", "year": 2020, "mileage_km": 50000})
  -> {"total_matches":25,"median_price":34955.0,"currency":"USD","listings":[{"make":"Mazda","model":"CX-5 Touring",...
Answer (2.4s, provider=gemini, rounds=1, status=answered):
  ... Encontramos un total de 25 coincidencias en el mercado, con un **precio mediano de $34,955 USD** ...
  * Mazda CX-5 Touring 2020 (40,910 km, automático): $36,791 USD
  * Mazda CX-5 Grand Touring 2020 (38,056 km, automático): $43,250 USD
  * Mazda CX-5 Grand Touring 2020 (62,140 km, automático): $28,895 USD
  * Mazda CX-5 Grand Touring 2020 (98,358 km, automático): $30,919 USD
  * Mazda CX-5 Grand Touring 2021 (42,596 km, automático): $44,646 USD
```

25 matches, median 34,955 USD, no CX-30 or CX-50, as expected.

## 4. Scope check

```text
$ git diff --stat main...HEAD
 README.es.md                                 |  18 +-
 README.md                                    |  18 +-
 docs/EVALS.md                                | 237 ++++++++++++++++--------
 docs/explicaciones/fase-9.md                 | 171 +++++++++++++++++
 docs/flujo/fase-9/01-plan.md                 | 186 +++++++++++++++++++
 docs/flujo/fase-9/02-revision-antigravity.md |  82 +++++++++
 docs/flujo/fase-9/03-decision.md             | 103 +++++++++++
 docs/flujo/fase-9/04-implementacion.md       | 470 +++++++++++++++++++++++++++++
 evals/results/gemini.jsonl                   | 120 ++++++------
 evals/results/nvidia_nim.jsonl               | 120 ++++++------
 evals/results/run-2/README.md                |   5 +
 evals/results/run-2/gemini.jsonl             |  60 ++++++
 evals/results/run-2/nvidia_nim.jsonl         |  60 ++++++
 src/autoprice_copilot/tools/listings.py      |   6 +-
 tests/test_tools_listings.py                 |  68 +++++++
 15 files changed, 1506 insertions(+), 218 deletions(-)
```

`run-2/*.jsonl` appear as additions because they were moved with `git mv` and the top-level files were rewritten by run 3 (git pairs the rename with the top-level path). Only the allowed paths appear. `tools/models.py`, `agent/`, `config.py`, `data/`, `docs/DATOS.md`, `evals/preguntas.yaml` and `scripts/run_evals.py` **did not change**.

## 5. Test results

```text
$ uv run pytest
518 passed in 53.49s            (508 on main + 10 new parametrized cases)
$ uv run ruff check .
All checks passed!
$ uv run ruff format --check .
97 files already formatted
$ uv run lint-imports
Contracts: 34 kept, 0 broken.
```

## 6. What changed compared to the plan and why

1. **Regex:** `[0-9]+(?:\.[0-9]+)+|[a-z0-9]+` instead of the plan's `[a-z0-9]+(?:\.[0-9]+)*` (decision R1: the plan's regex broke "ID 4" → "ID.4 Pro S").
2. **Numbers in the strategy comparison:** lost and gained reported separately and against the old code (R2). The chosen regex gains 12 requests; the plan's "only 2 change" was incomplete.
3. **Two extra tests:** "ID 4" / "ID-4" and a dots-only model (R1, O1), and an "Outback 2.5" case pinning one intended gain.
4. **Manual review scope and `docs/EVALS.md` labels** as R3 and R4.
5. **READMEs list #20 and #21** (decision, question 2).
6. **Live check, two questions instead of one.** With the exact question, Gemini only called `estimate_price` (§3.7). I added a second question with "Compáralo con anuncios reales" so that the fix is visible. Both are reported.
7. **One path fixed in "Spanish quality (manual review, run 2)":** the text said "The full answers are in `evals/results/*.jsonl`". After archiving run 2, those files hold run 3, so the line now points to `evals/results/run-2/*.jsonl`. The grades and notes are unchanged. Without this, the section would point at the wrong run.
8. **Two labels in "Known limitations" mention run 3:** the code-decided "I don't know" happened again in run 3 (same case and repetition), and the heuristics missed 6 of 120 turns in run 3. Otherwise "corrected above" would have pointed at run 3's corrections while describing run 2.

## 7. How to run it (Windows / PowerShell)

```powershell
cd <path-to-repo>
git checkout fase-9-listing-matching
uv sync
uv run pytest tests/test_tools_listings.py -q     # the regression tests
uv run pytest; uv run ruff check .; uv run ruff format --check .; uv run lint-imports

# Live (needs data/ downloaded and the keys in .env):
uv run --env-file .env python scripts/ask.py --provider gemini "¿Cuánto vale un Mazda CX-5 2020 automático con 50,000 km? Compáralo con anuncios reales."

# The evaluation, as run 3 was made (about 30 minutes, both free tiers):
uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
uv run python scripts/run_evals.py --report
```

## 8. Known issues (not fixed here)

- #20 (`enhancement`): spelling variants of a model ("CX5" vs. "CX-5", "Mazda 3" vs. "Mazda3").
- #21 (`bug`): kagglex data quality (two-word makes split between make and model, wrong-make rows; "Land Rover" → 0 matches).
- #7 (phase 10) and #16 stay open.

## 9. Risks and open questions

None left open. No stop-and-ask gate was triggered: the tool schemas were identical, the model IDs were the same, and the decision rule did not flip.

## Corrections (round 1)

Applied from `06-veredicto.md`, round 1 (APPROVED WITH CHANGES), section 4:

1. **O1.** §1, "Regression tests" row: "9 new test cases" → "10 new test cases" (3 + 1 + 3 + 2 + 1, as §5, the PR and pytest say).
2. **O2.** The manual-review scope now names the invalid-argument turns too, which explain the count of 16 (the 3 extra turns are NVIDIA `precio-aveo-venta`, which first calls `estimate_price` with `transmission: "estándar"`). The phrase "with the wrong tool, invalid arguments, or no citation when one was due (16 turns in all, flagged ones included)" is now used in:
   - `docs/EVALS.md`, "Manual corrections (run 3)", first paragraph (nothing else changed; `uv run python scripts/run_evals.py --report` leaves the file byte-identical);
   - this report, §1 row "Manual review with run 2's scope" and §3.6, first bullet.

Checks after the corrections: `uv run pytest` 518 passed; `uv run ruff check .` all checks passed; `uv run ruff format --check .` 97 files already formatted; `uv run lint-imports` 34 contracts kept, 0 broken.
