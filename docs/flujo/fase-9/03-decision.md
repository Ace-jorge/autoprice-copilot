# Phase 9 — Coordinator decision on the plan

> Coordinator: Claude Code (`--agent coordinador`). Date: 2026-11-27.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-9/01-plan.md`, `docs/flujo/fase-9/02-revision-antigravity.md`, `docs/flujo/fase-8/03-decision.md` (format and precedent), `src/autoprice_copilot/tools/listings.py`, `tests/test_tools_listings.py`, `evals/results/*.jsonl`, the section list of `docs/EVALS.md`, "Known issues and limitations" in `README.md` / `README.es.md`, and `gh issue list --state all`.

## 1. Verdict

**APPROVED WITH CHANGES.**

The plan fixes the cause, not a symptom. The "5" of "2.5" is a token, and that token completes the "CX-5" request. The fix is one regex in the single implementation of the tool, so the agent, MCP and the API all get it at once. The plan compares the alternatives with numbers from the real dataset, writes the "nothing else changed" criteria before running, and puts the deterministic replay ahead of live LLM noise. It also stops and asks if the default provider would flip or if the model IDs are gone. It respects every constraint: zero cost (only the NIM and Gemini free tiers), offline tests with in-memory `CarListing`, no secrets, no change to the dependency rules (only `tools/listings.py` changes in `src/`, with the standard library).

The changes below are: the more precise regex from the reviewer (R1); an honest count of what the fix changes, which is 2 requests that lose matches **and 12 that gain them**, not "only 2" (R2); and keeping `docs/EVALS.md` comparable and consistent (R3, R4).

### What I verified myself (read-only, throw-away scripts over `data/listings`)

| Claim | Check | Result |
|---|---|---|
| Dataset size | `load_all_listings` | 54,273 listings, 2,465 make/model pairs: **confirmed** |
| CX-5 2020 automatic: 45 → 25 matches, median 28,900 → 34,955 USD; 2019: 41 → 26, 28,895 → 31,491 | Old regex vs. both new regexes, year window 2 | **Confirmed** for both the plan's regex and R1's regex |
| R1: the plan's regex turns `ID.4 Pro S` into `{"id.4", "pro", "s"}` | `_tokens` with the three regexes | **Confirmed.** R1's regex keeps `{"id", "4", "pro", "s"}`. It is the only make/model pair of the dataset where the two new regexes differ. No make changes its tokens |
| Plan, evidence 3: "only 2 requests change" | First word and first two words of every model (2,959 requests), old vs. new matched sets | **Incomplete.** 2 requests **lose** matches (`Mazda CX-5`, `Audi RS 4`: the bug). **12 gain** matches (`Audi A3 2.0` → `A3 2.0T`, `Subaru Outback 2.5` → `Outback 2.5i Limited`, `INFINITI Q70 3.7` → `Q70 3.7X`, ...). The results are identical for the plan's regex and R1's. R2 is correct |
| Plan, evidence 4: 0 of the 24 `search_similar_listings` calls of run 2 change | Every recorded call replayed through the old and R1's regex, with the configured limit and year window | **0 of 24: confirmed.** The calls come from 4 cases: `comparacion-ficticio-vortex`, `comparacion-huracan-2020`, `comparacion-wrangler`, `mixta-rav4-precio-y-anuncios` |
| Every open issue is listed in the READMEs' "Known issues" | `gh issue list` vs. `README.md` lines 291–296 | Open #6, #7 and #16 are all listed; closed #15 is still listed (stale). This matters for question 2 |
| Baseline on `main` | `uv run pytest` / `ruff check .` / `lint-imports` | 508 passed / all checks passed / 34 contracts kept, 0 broken |

## 2. Reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| **R1.** `_TOKEN = r"[0-9]+(?:\.[0-9]+)+\|[a-z0-9]+"`, so a dot is kept only between digits; test that "ID 4" still finds "ID.4 Pro S" | **Accepted** | Verified: the plan's regex breaks "ID 4" / "ID-4" for a real listing, and contradicts the plan's own rule ("a dot between digits"). R1's regex is just as short and matches the rule exactly. Same 2 lost / 12 gained elsewhere |
| **R2.** Report dropped and gained matches separately | **Accepted** | Verified: 12 requests gain matches. They are reasonable ("A3 2.0" should find "A3 2.0T"), but they also enter the median. "Only the bug changes" would be false in the report, the explanation and the PR. Honesty about behavior changes is part of a bug fix |
| **R3.** Run 3 uses run 2's full manual-review scope: flagged turns, every wrong-tool or missing-citation turn, all 6 `moneda-huracan-pesos` answers | **Accepted** | Without the same scope, the corrected numbers of run 2 and run 3 are not comparable. Run 2's 5-point correction on `memoria-seguro-obligatorio` came from the wrong-tool turns, not from the flagged list |
| **R4.** Keep `## Decision`, `## Known limitations` and the "Fixes to the measuring tool" notes consistent with run 3 | **Accepted, with the cheaper option** | A run-3 generated block above unlabelled run-2 numbers would contradict itself. Label, do not rewrite: `## Decision` keeps its run-2 numbers with a "(run 2; re-applied to run 3 in "Run 3")" label, and the run-3 decision table lives in the new Run 3 section. Run-2 counts and dates in `## Known limitations` get a "run 2" label. The "Fixes to the measuring tool" bullets are kept, in a short "Run 2 notes" subsection |
| **O1.** A `"..."` check in a new test | **Accepted** | The dot is the new character in the regex. One parametrized case in a **new** test pins the empty-token guard against it, and the existing tests stay untouched |
| **O2.** `evals/results/run-2/README.md` in English | **Accepted** | `CLAUDE.md`, "Language". `run-1/README.md` stays in Spanish, as written |
| Q1: yes, with R3 and R4 | **Accepted** | See section 3 |
| Q2: open both issues; README optional | **Accepted, and also listed in the READMEs** | See section 3 |
| Q3: remove stale #15 | **Accepted** | See section 3 |

## 3. Answers to the developer's questions

1. **Hand-written parts of `docs/EVALS.md`: yes**, with R3 (same manual-review scope as run 2) and R4 (labels, not rewrites). "Examples where they differ" and "Spanish quality" keep their run-2 label. Redoing them would be an evaluation exercise outside the phase, about answers that the fix does not touch (verified: 0 of 24 calls change).
2. **Issues: open both.** Use `enhancement` for the spelling variants ("CX5", "Mazda 3") and `bug` for kagglex data quality (split two-word makes, wrong-make rows). Link both from the PR under "Known issues", without `Fixes`. **Also add one line for each to "Known issues" in both READMEs.** That section lists every open issue today (#7, #16), and both problems are visible to a user: "Land Rover" or "CX5" gets 0 matches. The README is the honesty contract of the project, so a known way to get 0 matches belongs there. The fix itself stays out of scope (no change to `data/` or `docs/DATOS.md`).
3. **Stale #15: yes**, remove it in the same README commit, one line per README.

## 4. Instructions for the developer

Branch `fase-9-listing-matching` from `main`. Follow the plan, with these changes:

1. **Regex (R1).** In `src/autoprice_copilot/tools/listings.py`: `_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)+|[a-z0-9]+")`. Update the `_tokens` docstring to explain **why**: a decimal number such as "2.5" is one token, so its "5" cannot complete "CX-5"; a dot after a letter ("ID.4") still splits. Nothing else in `src/` changes.
2. **Regression tests** in `tests/test_tools_listings.py`, through `search_similar_listings`, arrange-act-assert. Do not modify any existing test.
   - `test_engine_displacement_digits_do_not_match_the_model_name` (parametrized): "CX-5" does not find "CX-30 2.5 S Select Package" or "CX-50 2.5 Turbo Premium Package"; "RS 4" does not find "RS 5 4.2".
   - `test_displaced_models_stay_out_of_the_median`: CX-5 and CX-30 2.5 listings with different prices; `total_matches` and `median_price` count only the CX-5 listings.
   - `test_decimal_numbers_still_match_when_both_sides_have_them` (parametrized): "A4 2.0T" finds "A4 2.0T Premium"; "CX-5" finds "CX-5 Grand Touring"; **"Outback 2.5" finds "Outback 2.5i Limited"**. The last case pins one of the intended gains of R2.
   - **New:** "ID 4" and "ID-4" find "ID.4 Pro S" (R1).
   - **New:** a model of only dots (`"..."`) matches nothing (O1). Put it in a new test, not in `test_input_without_letters_or_digits_matches_nothing`.
   - Commit the tests first. Paste the output of the run on the old code in `04-implementacion.md`: the CX-5 / RS 4 / median cases fail, the ID.4 case passes.
3. **Strategy comparison (R2).** Run the formal comparison script over `data/listings` (first word and first two words of every model). Paste the script and its output in `04-implementacion.md`. For each strategy, report **lost** (`old - new`) and **gained** (`new - old`) separately, and list every changed request with examples. Expected for the chosen regex: 2 lost, 12 gained. State the dataset revision.
4. **Wording.** In `04-implementacion.md`, `docs/explicaciones/fase-9.md`, `docs/EVALS.md` and the PR body, describe the effect as "2 requests stop matching the wrong models (the bug); 12 requests that name a displacement without its letter now also match it ("A3 2.0" → "A3 2.0T")". Never write "only the bug changes".
5. **Evaluation run 3.** Steps 1–4 of plan decision 4 stay as written: archive run 2 with `git mv`, check that the tool schemas are identical to `5b0119b` (stop if not), run the same command, then run `--report`. Adjustments:
   - `evals/results/run-2/README.md` is in English (O2).
   - The manual review uses run 2's full scope (R3): every turn under "Turnos para revisión manual", every turn with the wrong tool or a missing citation, and all 6 answers of `moneda-huracan-pesos`.
   - Criterion (a) uses R1's regex for "new" and `main` for "old". It replays run 2 (expected 0 of 24 changed) and run 3. Every changed call of run 3 is listed with its old and new `total_matches` and `median_price`.
   - Criteria (b), (c) and (d) and every stop-and-ask gate (schema drift, model IDs gone, decision rule flips) stay as written.
6. **`docs/EVALS.md` (R4).**
   - The header says the generated block is run 3.
   - `## Manual corrections` is redone for run 3. The "Fixes to the measuring tool" bullets of run 2 are kept, under a short "Run 2 notes" subsection.
   - `## Decision` keeps its text and run-2 numbers, labelled "(run 2; re-applied to run 3 in "Run 3")".
   - The new section "Run 3 (phase 9, after the #6 fix)" holds criteria (a)–(d), including the run-3 decision table.
   - In `## Known limitations`, the run-2 counts and dates are labelled "run 2".
   - "Run 1", "Examples where they differ (run 2)" and "Spanish quality (run 2)" are not changed.
7. **Issues.** Run `gh issue create` twice: `--label enhancement` for spelling variants ("CX5" vs. "CX-5", "Mazda 3" vs. "Mazda3"), and `--label bug` for kagglex data quality (split two-word makes, wrong-make rows, "Land Rover" → 0 matches), with the evidence. Neither one is implemented.
8. **READMEs (`README.md` and `README.es.md`, kept in sync).** In "Known issues and limitations":
   - remove #6 and #15;
   - add one line for each of the two new issues.

   In "Evaluation": one sentence on run 3, with numbers updated only where run 3 changes them. In "Tested live vs. with mocks": the two provider rows say three evaluation runs, with dates. Nothing else.
9. **Live check.** Ask "¿Cuánto vale un Mazda CX-5 2020 automático con 50,000 km?" through `scripts/ask.py` or `POST /chat` with Gemini, and paste the `search_similar_listings` call and its result in `04-implementacion.md`. Expected: 25 matches and a median of 34,955 USD if the LLM sends those arguments. If the LLM only calls `estimate_price`, say so; that is not a failure.
10. **Scope check before the PR.** Paste `git diff --stat main...HEAD`. It touches only:
    - `src/autoprice_copilot/tools/listings.py`
    - `tests/test_tools_listings.py`
    - `evals/results/` (run 3 and `run-2/`)
    - `docs/EVALS.md`, `README.md`, `README.es.md`
    - `docs/explicaciones/fase-9.md`, `docs/flujo/fase-9/*`

    State explicitly that `tools/models.py`, `agent/`, `config.py`, `data/`, `docs/DATOS.md`, `evals/preguntas.yaml` and `scripts/run_evals.py` did not change.
11. **Checks.** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` pass, and the contract count stays at 34. Paste their summaries.
12. **`docs/explicaciones/fase-9.md`** (plain Spanish), as in plan decision 5, plus:
    - why "ID.4" pushed the regex to "digits on both sides of the dot";
    - what "lost" and "gained" matches are;
    - why a deterministic replay is stronger evidence than a live re-run.

    Include "Arquitectura y principios en esta fase".
13. **PR** to `main` with `Fixes #6`. The body states the cause and the lost/gained numbers. Under "Known issues": the two new issues, #7 and #16, all without `Fixes`.

## 5. Out of scope

- Any other change to the matching rule: contiguous runs, prefixes, spelling variants ("CX5", "Mazda 3"), synonyms, fuzzy matching or LLM-chosen listings.
- Fixing the dataset's split makes or wrong-make rows, splitting `model` into `model` + `version`, or editing `docs/DATOS.md` (new `bug` issue).
- `tools/models.py`, the system prompt, `agent/`, `config.py` defaults and `DEFAULT_PROVIDER`.
- `evals/preguntas.yaml` (including its stale Huracán note), a case filter or a results-directory option in `run_evals.py`, the `nvidia_nim-thinking` variant, and redoing "Examples where they differ" or "Spanish quality".
- Issue #16 and issue #7 (phase 10).
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
