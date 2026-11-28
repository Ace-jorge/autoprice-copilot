# Phase 11 — Coordinator decision on the plan

> Coordinator: Claude Code (`--agent coordinador`). Date: 2026-11-27.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-11/01-plan.md`, `docs/flujo/fase-11/02-revision-antigravity.md`, `docs/flujo/fase-10/03-decision.md` (format and precedent), `src/autoprice_copilot/tools/listings.py`, `src/autoprice_copilot/tools/models.py`, `tests/test_tools_listings.py`, `README.md` ("Known issues").

## 1. Verdict

**APPROVED WITH CHANGES.**

The fix stays where matching lives (`tools/listings.py`, the single implementation that the agent, MCP and the API share), so no dependency rule, port, adapter, setting or tool contract is touched. The rule fits in one sentence ("a letter group and the number next to it are one word however they are separated"), and it only **adds** matches: a request that matches today still matches, because every one of its words is still covered by itself. The plan measures four strategies on the real dataset and discards the simplest one (A, one regex) for a measured reason: it brings back the #6 kind of false match ("S3" finds "Q3 45 S line"). That is the right use of KISS: the simplest solution **that meets the spec**, not the simplest one at all costs. The evaluation follows the phase 9 and 10 procedure (deterministic replay first, criteria written before running, stop if the default provider flips). Zero cost, offline tests, no new dependency or contract.

The changes are: the make-prefix limitation goes to a GitHub issue unconditionally (R1); four more test cases (R2); exact counts from the scripts (R3); one sentence on pairwise gluing (O1); and two small notes (O2).

### What I verified myself (read-only, throw-away script over `data/listings`, strategy D as described in decision 1)

| Claim | Result |
|---|---|
| 53,628 listings, 1,882 make/model pairs | **Confirmed** |
| 1,922 realistic requests: 12 gain models, 0 lose | **Confirmed** |
| "CX5" and "CX 5" find only the CX-5 listings, not CX-30 2.5 / CX-50 2.5 | **Confirmed** (2 models: "CX-5 Grand Touring", "CX-5 Touring") |
| "Mazda 3" finds the "Mazda3 ..." listings | **Confirmed** (9 models) |
| "S3" / "S5" do not find "Q3 45 S line" / "A5 45 S line" | **Confirmed** (only "S3 2.0T ..." and "S5 3.0 ..." models) |
| "RX350" finds "RX 350 ..."; "335i" finds "335 i ..."; "ID4" finds "ID.4 Pro S" | **Confirmed** |
| "C-Class C300" gains 3 models (plan, line 58) | **Wrong: it gains 5** (R3 is right) |
| 286 listings "Mazda3", "Mazda6", "MazdaSpeed3" (plan, line 208) | **Imprecise:** 122 + 140 + 13 = 275; the other 11 are "MazdaSpeed Miata MX-5 Base" (R3 is right) |
| `make="Mazda", model="3"` finds nothing over the real dataset | **Confirmed: 0 models.** The miss of question 1 is deterministic, not a property of one LLM sample (R1) |
| Baseline on `main` (`0439786`) | `uv run pytest`: 544 passed · `ruff check .`: all checks passed · `ruff format --check .`: 97 files formatted · `lint-imports`: 34 contracts kept, 0 broken |

## 2. Reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| **R1.** Open the make-prefix issue ("Mazda3" requested as `model="3"`) unconditionally | **Accepted, and it also goes to both READMEs unconditionally** | `CLAUDE.md` says a bug or improvement found outside the phase becomes an issue. This one is already found: I reproduced it on the real data (0 models). The tool is called by NIM, Gemini, MCP clients and the API, so one Gemini sample cannot decide whether the issue exists. The reviewer's README condition ("only if it reproduces live") brings the same chance back in. It is a user-visible miss that is open, so it is listed next to #7 and #16. One rule, no branches |
| **R2.1.** Partial coverage: "Mazda 3 Turbo" ✗ "Mazda3 i Touring", "CX-5 Turbo" ✗ "CX5 Touring" | **Accepted** | It is the only guard against an `any(...)` or early-return bug in `_matches`, the new code path. Two parametrized cases |
| **R2.2.** "ID4" ↔ "ID.4", both directions | **Accepted** | Question 3 is approved (section 3). A behavior the plan defends on purpose must be locked by a test |
| **R2.3.** Accent + variant: "Coupé 335i" finds "Coupe 335 i" | **Accepted, as one more case of test 2, not a new test** | Accents are removed before tokenising, so they compose by construction. One parametrized case is enough to keep it that way |
| **R3.** Exact counts (5 models for "C-Class C300"; 275 + 11 = 286) | **Accepted** | Verified (section 1). The report, the issue of R1 and `docs/explicaciones/fase-11.md` paste the script output, they do not copy numbers from the plan |
| **O1.** One sentence on pairwise gluing (a 3-part split such as "X5 xDrive 35 i" does not find "xDrive35i") | **Accepted** | One sentence, no code. It is the kind of edge an interviewer asks about, and the answer is a KISS decision that can be defended |
| **O2.1.** `"." not in left and "." not in right` instead of `left + right` | **Accepted, for readability, not speed** | It states the two conditions as two conditions. The performance argument is not a reason: the reviewer measured ~26 ms in total on the worst year |
| **O2.2.** Gemini may write "CX5" as "CX-5" by itself in the live check | **Accepted** | The report says that the tests and the dataset script prove the tool, and the live check only shows what the LLM sends. A live "CX-5" is neither a pass nor a failure of the fix |
| Q1, Q2, Q3 | **Accepted** | See section 3 |

## 3. Answers to the developer's questions

1. **Make-prefixed models ("Mazda3" requested as `model="3"`): do not fix them in this phase; open the issue in any case** (the plan's alternative, R1). `docs/PROYECTO.md` asks for separators between letters and digits; removing the make from the model is a different rule, and the spec does not ask for it. Open it with `gh issue create --label enhancement` during the implementation, with the deterministic evidence (`model="3"` → 0 models, `model="Mazda 3"` → the "Mazda3 ..." models, with the counts from the script) and the result of the live check. Link it under "Known issues" in the PR and both READMEs, never with `Fixes`.
2. **Run 5: yes.** Issue #20 asks for it, it is zero cost, and it keeps the record of phases 9 and 10 consistent. Criterion (a), the deterministic replay, is the main evidence; the live run confirms it.
3. **Gluing across any separator ("ID4" finds "ID.4"): yes, with the test of R2.2.** It is consistent with phase 9 ("ID.4" = "ID 4" = "ID-4"), the measured counts are identical with and without it, and checking the separator would add code for nothing (KISS).

### My own notes (no reviewer comment, but binding)

- **A requested word can glue with the word on its left or on its right.** "CX 5" against "CX5 Touring" only works if "5" can glue with the "cx" before it. Test 1 already contains that case; it must stay.
- **The empty-input guard stays.** With lists instead of sets, `if not make_tokens or not model_tokens` still works. `_matches` must not return `True` for an empty list of requested words (`test_input_without_letters_or_digits_matches_nothing` covers it, unchanged).
- **The timing check uses a peak call,** for example Ford "F-150", year 2018 (the reviewer's worst case: ~21,000 listings in the ±2-year window), before and after, not an easy call.

## 4. Instructions for the developer

1. Branch `fase-11-model-spelling` from `main`. The first commit includes `01-plan.md`, `02-revision-antigravity.md` and this `03-decision.md`.
2. In `tools/listings.py`, implement strategy D as in decision 1: `_tokens` returns a `list[str]`; `_glues` uses `"." not in left and "." not in right` (O2.1); `_matches` lets a requested word be covered by itself or glued to its left **or** right neighbour, and returns `False` for an empty list. `_TOKEN`, the NFKD accent removal and the empty-input guard do not change. Each function stays at about 30 lines or fewer, and its docstring explains the *why* (#6 for decimals, "S3" / "Q3 45 S line" for neighbours only).
3. Tests in `tests/test_tools_listings.py`: cases 1–6 of decision 3, plus (R2): "Mazda 3 Turbo" does not find "Mazda3 i Touring" and "CX-5 Turbo" does not find "CX5 Touring"; "ID4" finds "ID.4 Pro S" and "ID.4" finds "ID4 Pro S"; "Coupé 335i" finds "Coupe 335 i" as one more case of test 2. No existing test is modified; the report says so.
4. The new tests are committed before the fix. `04-implementacion.md` pastes their output on the old code and lists which cases fail (the bug) and which pass (guards).
5. `04-implementacion.md` pastes the investigation scripts and their output: the strategy table, the 12 gains (with the 5 models for "C-Class C300"), the 44 variants that do not recover exactly (with the 11 that find fewer), the issue's two examples, and the Mazda-prefixed counts (122 + 140 + 13 = 275, plus 11 "MazdaSpeed Miata MX-5 Base" = 286) (R3).
6. Time one real `search_similar_listings` call over the dataset before and after, on a peak case (Ford "F-150", 2018). If the difference is above 100 ms, report it under "Risks and open questions".
7. Open the make-prefix `enhancement` issue (section 3, question 1) with the deterministic evidence and the live-check result. Paste the command and the issue number in `04-implementacion.md`.
8. Run 5 exactly as in decision 4: archive run 4 with `git mv`; check that the tool schemas and the system prompt are byte-identical to `0439786` (stop if not); run; report criteria (a)–(d). If the default provider flips, stop and ask.
9. The two live questions with Gemini paste the `search_similar_listings` call and its result. The report states that they show what the LLM sends, while the tests and the dataset script prove the tool (O2.2).
10. `docs/EVALS.md`: label, do not rewrite, as described in decision 4.
11. READMEs (both, in sync): remove #20 from "Known issues"; add the new make-prefix issue in one line next to #7 and #16; update "Evaluation" and "Tested live vs. with mocks" as in decision 5.
12. `docs/explicaciones/fase-11.md` in plain Spanish, with "Arquitectura y principios en esta fase". It explains the rule, why A was discarded ("S3" / "Q3 45 S line"), the 11 accepted misses, that the rule glues pairs and not 3-part chains (O1), and the make-prefix limitation with a link to its issue. Counts come from the script outputs (R3).
13. The PR to `main` contains `Fixes #20`. Under "Known issues": #7, #16 and the new issue, without `Fixes`. The PR body contains no "fix", "fixes", "close" or "resolve" followed by any other issue number.
14. Before pushing: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` (34 contracts) all pass, with their output in the report.

## 5. Out of scope

- Removing the make from the model ("3" finding "Mazda3"): it is an issue, not phase 11 work.
- Gluing 3-part chains ("X5 xDrive 35 i" ↔ "xDrive35i") and the 11 accepted misses where the letters and the number are not neighbours ("428i" / "428 Gran Coupe i xDrive").
- Synonyms ("Clase C" / "C-Class"), fuzzy matching, edit distance, or matching by the LLM.
- Any change to `data/`, `docs/DATOS.md`, the price model, `tools/models.py` (tool descriptions), the system prompt, `agent/`, `config.py`, `wiring.py` or `DEFAULT_PROVIDER`.
- Editing `evals/preguntas.yaml` or `scripts/run_evals.py`, re-running `nvidia_nim-thinking`, or redoing "Examples where they differ" and "Spanish quality".
- Issues #7 and #16 (they stay open as documented known issues; phase 11 is the last phase).
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
