# Phase 11 — Coordinator verdict on the code

> Coordinator: Claude Code (`--agent coordinador`). Date: 2026-11-28.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-11/01-plan.md`, `02-revision-antigravity.md`, `03-decision.md`, `04-implementacion.md` and `05-revision-codigo-antigravity.md`; `git diff main...fase-11-model-spelling` (`src/`, the READMEs, `evals/results/run-4/README.md`); the "Run 5" section and "Decision" of `docs/EVALS.md`; `docs/explicaciones/fase-11.md`; `src/autoprice_copilot/evals/scoring.py` (`apply_decision_rule`); the PR #27 body and commit messages; `gh pr checks 27`; `gh issue list --state open`.

## Round 1

### 1. Verdict

**APPROVED WITH CHANGES.**

The changes below are: two wording fixes, one code comment, and one new issue for a finding outside the phase. None of them changes behavior, so they do not need another review round. The developer applies them on the branch, waits for green CI and merges, following `/fase-corrige`.

The implementation is what `03-decision.md` authorized:

- **Code.** Only `tools/listings.py` changes in `src/`. `_tokens` returns an ordered list, `_glues` is one line with the two separate dot checks (O2.1), and `_matches` covers each requested word by itself or glued to its left or right neighbour. `_matches` returns `False` for an empty list. `_TOKEN`, the accent removal and the empty-input guard are unchanged, and the only new import is `itertools.pairwise` from the standard library. No port, adapter, setting, tool description or prompt is touched, and the tool schemas the LLM sees have the same hash as runs 2 to 4.
- **Tests.** There are 28 offline cases in 8 tests, committed before the fix (`75269c1` → `6fcc1c9`). 15 failed on the old code and 13 are guards. They include the decision's additions: partial coverage, "ID4" ↔ "ID.4", accent + variant, and "CX 5" → "CX5 Touring" (gluing with the left neighbour). No existing test was modified.
- **Evidence.** The investigation was re-run with the real code and reproduces every number of the plan, with the two R3 corrections: 5 models for "C-Class C300", and 122 + 140 + 13 + 11 = 286. The peak timing difference is about +20 ms. The replay is faithful (24 of 24 calls reproduced) and 0 of 24 calls change. Run 5 used the free tiers only (zero cost), and `DEFAULT_PROVIDER` did not flip. The tie at the 5-point margin is reported, not hidden, and the rule was not moved after seeing the results.
- **Hygiene.** #26 was opened, as decided. The PR uses `Fixes #20` and lists #7, #16 and #26 under "Known issues" without a closing keyword. No commit message or PR body text closes another issue. There are no secrets and no local paths in the diff or the PR body.

### 2. PR, CI and checks

| Item | Result |
|---|---|
| PR | **#27** `Phase 11: spelling variants in listing matching (fix #20)`, `fase-11-model-spelling` → `main`, OPEN, MERGEABLE, head `27d045e` |
| CI (`gh pr checks 27`) | **Green.** 4 of 4 jobs pass (Lint and tests, Python 3.11 and 3.12, push and pull_request runs) |
| `uv run pytest` (run by me, on `27d045e`) | **572 passed** (544 on `main` + 28 new) |
| `uv run ruff check .` / `ruff format --check .` | All checks passed / 97 files already formatted |
| `uv run lint-imports` | **34 contracts kept, 0 broken** |
| Open issues | #7, #16, #20, #26 (#20 is closed by the merge) |

### What I verified myself

| Claim | Check | Result |
|---|---|---|
| Only the matching changes in `src/` | `git diff main...HEAD -- src/` | `listings.py` only: `_matches`, `_glues`, `_tokens` → `list[str]`, two call sites. **Confirmed** |
| `_matches` is monotonic (adds matches, never removes them) | Reading the code | `listed_words ⊇ set(listed)`, and `covered` starts from the old membership test and is only ever set to `True`. **Correct by construction** |
| The empty-input guard | `search_similar_listings`, lines 26–28 | The guard is kept and returns early. **But its comment is now false:** without the guard, `"?"` would match nothing, because `_matches` returns `False` for an empty list. It would not match everything (reviewer O1; see instruction 1) |
| No closing keyword before another issue | `git log main..HEAD` messages and the PR body | Only `Fixes #20` in the body. The commit messages mention #20 and #26 without a keyword. **Confirmed** |
| Run 5's evaluated searches never use "CX-5" | The `search_similar_listings` arguments in `evals/results/*.jsonl` | The models sent are "Wrangler" (6), "Nébula" (6), "Huracán" (5), "Huracan" (1) and "RAV4" (6), 24 calls in all. "CX-5" only appears in `estimate_price` calls. **The reviewer's O2 is right:** `docs/EVALS.md` ("Run 5 (a)") and `docs/explicaciones/fase-11.md` (evaluation, step 2) list "CX-5" among the models the LLMs sent (see instruction 2) |
| "Exactly 5.0 points" is a tie for `apply_decision_rule` (report §3.9 (d): "`apply_decision_rule` uses `> DECISION_TIE_POINTS`") | `scoring.py`: `Rate.percent` = `100.0 * hits / total`; `quality_percent` is the mean of two percents; step 1 wins if `abs(difference) > 5.0` | The written rule is applied correctly ("5 points or less" is a tie), and the developer applied it by hand to the corrected counts. **The code would not agree:** with the same counts (Gemini 58/60 and 58/60, NVIDIA 53/60 and 57/60), the floats give `96.66666666666667 − 91.66666666666666 = 5.000000000000014 > 5.0`, so `apply_decision_rule` would report a **step-1 win**. The winner is the same (Gemini), so nothing in the configuration changes. But the code and the documented rule disagree exactly at the margin. This is a latent bug in `evals/`, outside phase 11 (see instruction 3). `04-implementacion.md` is a historical report and is not edited; the correction is recorded here |
| The run-4 archive is intact | Reviewer's byte comparison | Accepted. `run-4/README.md` describes the run correctly |

### 3. Reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| **O1.** The comment on the empty-input guard is no longer accurate | **Accepted, as required, not optional** | Verified: the comment states something false about the code next to it. A comment that explains the *why* has to be true (clean-code rule in `docs/PROYECTO.md`). It is one line, and the merge round exists anyway for instructions 2 and 3, so there is no reason to leave it for "if the file is touched again" |
| **O2.** "CX-5" is not one of the models sent in the 24 evaluated searches | **Accepted, as required** | Verified on the recorded calls. It is a factual error in the permanent evaluation report and in the Spanish explanation. The owner could repeat it in an interview ("the LLMs sent CX-5..."), and the run-5 argument table in the same file contradicts it |

### 4. Instructions for the developer

1. `src/autoprice_copilot/tools/listings.py`, the comment on the empty-input guard: replace `# Nothing to look for: without this, "?" would match everything.` with `# Nothing to look for: return before scanning the listings.` (or another sentence that is true). Change nothing else in `src/` (O1).
2. Replace `"CX-5", "Wrangler", "Huracán", "RAV4"` with `"Wrangler", "Nébula", "Huracán", "RAV4"` in the sentence about the models the LLMs sent: in `docs/EVALS.md`, "Run 5 (phase 11, after the #20 fix)", criterion (a), and in `docs/explicaciones/fase-11.md`, "La evaluación (corrida 5)", step 2 (O2).
3. Open a `bug` issue: "`apply_decision_rule` compares float percentages at the tie margin, so exactly 5.0 points counts as a step-1 win". The body gives the counts above, the computed difference `5.000000000000014`, the documented rule ("5 points or less" is a tie, `docs/EVALS.md`), and the fact that run 5's decision was applied by hand and has the same winner either way. Do not fix it in this phase. Then:
   - add it under "Known issues" in the PR body, without a closing keyword;
   - in `docs/EVALS.md`, "Run 5 (d)", add one sentence: the tie was applied by hand to the exact counts, and `apply_decision_rule` would call it a step-1 win because of floating-point rounding, with a link to the issue;
   - in `docs/explicaciones/fase-11.md`, after "Algo nuevo en la decisión del proveedor", add one sentence in plain Spanish saying the same.

   Not in the READMEs: it affects only the evaluation tooling at the exact margin, not what the user of the product sees.
4. Commit `docs/flujo/fase-11/05-revision-codigo-antigravity.md` and this `06-veredicto.md` with the corrections, in small Conventional Commits (for example `docs: phase 11 code review and verdict`, `docs(tools): correct the empty-input guard comment`, `docs(evals): name the evaluated models and the float tie issue`). No commit message or PR body text puts "fix", "fixes", "close" or "resolve" before any issue number other than #20.
5. Push to the same PR and wait for green CI. Then merge with a merge commit and `--delete-branch`, following `/fase-corrige`. After the merge, check that #20 is closed and that #7, #16, #26 and the new issue are still open.
6. Do not change tests, other code, the evaluation records, the READMEs or `04-implementacion.md` in this round.

### 5. Out of scope

- Fixing the float comparison in `apply_decision_rule` (instruction 3 records it as an issue only).
- #26 (models that repeat the make), the 11 non-neighbour misses and 3-part chains: documented limitations.
- Synonyms, fuzzy matching, or any change to `data/`, the price model, `tools/models.py`, the system prompt, `agent/`, `config.py` or `DEFAULT_PROVIDER`.
- Issues #7 and #16. Phase 11 is the last phase in `docs/PROYECTO.md`: no further work starts unless the user adds a phase.
