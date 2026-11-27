# Phase 8 — Coordinator verdict on the code

## Round 1

> Coordinator: Claude Code (`--agent coordinador`). Date: 2026-11-27.
> Read: `03-decision.md` (including Addendum 1), `04-implementacion.md` (§0–8 and "After addendum 1" §9), `05-revision-codigo-antigravity.md` (round 1), PR #17 (body, diff, checks), issues #13, #15 and #16, and `docs/explicaciones/fase-8.md`.

### 1. Verdict

**APPROVED WITH CHANGES.**

The phase fixes the real cause of #13 and proves it. The investigation changed one variable at a time, stopped at the gate when the evidence contradicted the plan, and the fix follows Addendum 1 exactly:

- **A:** a fail-fast validator for the two prefixes;
- **B:** `.env.example` no longer sets them;
- **C:** a regression test over `.env.example`, written first and shown to fail on the old file (§9.3).

The post-fix verification closes the loop. A quoted prefix fails at startup with an actionable message. The index-mode and deployment-mode diffs differ only in the `Platform` and `Python` lines. The two queries that occurred in both environments get the same sources, and question 14 is back at 0.821. No blocking issue. Three wording fixes (instructions 1–4) are needed because the texts must be accurate. None of them changes behavior, so they are applied in `/fase-corrige` and **no new 05/06 round is required**.

### 2. PR, CI and local checks

| Item | Result |
|---|---|
| PR | **#17**, `fase-8-rag-index-reproducibility` → `main`, OPEN, MERGEABLE, head `12763be` |
| CI (`gh pr checks 17`) | **Green**: `Lint and tests` on Python 3.11 and 3.12, for both the `push` and `pull_request` runs of `12763be` (4/4 pass) |
| `uv run pytest` (run by me) | **508 passed** (504 + 4 new in `tests/test_config.py`) |
| `uv run ruff check .` / `ruff format --check .` | All checks passed / 97 files already formatted |
| `uv run lint-imports` | **Contracts: 34 kept, 0 broken** |
| Scope (`git diff --name-only main...HEAD`) | 12 files, all in the A5 list. `rag/`, `wiring.py`, `tools/`, `agent/`, `Dockerfile`, `.gitattributes`, `data_docs/`, `evals/` and `docs/EVALS.md` are untouched |
| PR body | Complete: true cause, "How to upgrade", how to test, flow docs, tests, "Known issues" (#16, #15, #6, #7) and `Fixes #13` (the only `Fixes`). No local paths and no secrets (scanned the PR diff and body) |
| Out-of-scope issues (`CLAUDE.md` rule) | #15 (CRLF) and #16 (LLM query variability), both `enhancement`, both linked under "Known issues" in the PR and in both READMEs. No local paths in their bodies |
| Secrets | `.env` was never opened. Inside containers only non-secret fields were printed (the two prefixes, which are public defaults) |

### What I verified in the code

- **`config.py`:**
  - The validator rejects only values that start with `"` or `'`, on the two prefix fields.
  - The message names the variable, shows the value with `repr`, mentions `docker run --env-file` and says what to do.
  - `QUOTE_CHARACTERS` is a named constant, reused by the test (DRY).
  - `config.py` still imports nothing from the project.
- **`tests/test_config.py`:**
  - Arrange-act-assert, with names that describe the behavior.
  - The `.env.example` test reads the real file offline and names the offending variables.
  - The rule it checks (no quotes, no surrounding whitespace, no ` #`) is the simplified C of the addendum.
- **`scripts/check_retrieval.py`:**
  - One search per question, shared by both sections.
  - One kind of field per header line, with both prefixes printed with `repr`.
  - Catches `PackageNotFoundError` specifically, not `Exception`.
  - Uses `.3f` for the calibration table and `.4f` for the top-k.
  - It imports only `Settings`, the port module `rag/base.py` and `wiring`.
- **`docs/DATOS.md`:** credits `uv run --env-file` (not pydantic-settings) for removing the quotes, and never calls host vs. image "bit-identical". It also documents the two modes.
- **`docs/explicaciones/fase-8.md`:** plain Spanish, tells the real story (including the stop at the gate), and has "Arquitectura y principios en esta fase". It states the corrected argument against option E (consistency, not correctness).

### 3. Reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| Blocking: none; the five A6 checks pass | **Accepted** | I reached the same result independently (section 2) |
| **O1.** The `.env.example` test's failure message mentions only quotes, but the test checks four rules | **Accepted** | A failure message that blames the wrong rule sends the next contributor in the wrong direction. One-line change |
| **O2.** `docs/DATOS.md`: in index mode, run the host side without `--env-file .env` | **Accepted** | Index mode compares the indexes under the code defaults, so both sides must use defaults. Otherwise a non-default `RAG_TOP_K` or `RAG_MIN_SCORE` in `.env` produces a difference that has nothing to do with the index. The `top_k` header line would show it, but the procedure should not create the noise in the first place |
| **O3.** The validator comment says a quoted prefix would "only lower" the scores; it also **raised** the uncovered ones (0.821 → 0.853) | **Accepted** | A comment that explains *why* must be true. And the raise is the dangerous half: it is what broke "I don't know". The explanation quotes the same comment, so it changes too |

### Finding of my own

- **The README upgrade note overstates where the app refuses to start.** `README.md` says "...so the app now refuses to start with them", and `README.es.md` says "...así que ahora la app no arranca con ellos". With `uv run --env-file`, the quotes are removed before `Settings` sees them, so on the host the app starts normally. It refuses to start **in Docker**. The PR body already says "inside Docker" correctly. A6 point (4) asked for this note to be correct, so it is fixed here (instruction 4).

### 4. Instructions for the developer (`/fase-corrige 8`)

1. **O3, `src/autoprice_copilot/config.py`.** In `_prefix_is_not_quoted`, change the comment to say that a quoted prefix shifts the scores silently, lowering covered questions and raising uncovered ones. Example: `# Fail at startup: a quoted prefix silently shifts the scores (covered ones down, uncovered ones up).` Make the same change in the snippet quoted in `docs/explicaciones/fase-8.md` (section 4, "A").
2. **O1, `tests/test_config.py`.** Reword the assertion message of `test_env_example_values_read_the_same_with_uv_and_docker` so it covers all four rules. Example: `"These .env.example entries would read differently in uv and Docker (use plain NAME=value: no quotes, no surrounding spaces, no ' #' comment): {problems}"`. Update the snippet in `docs/explicaciones/fase-8.md` (section 4, "C") to match.
3. **O2, `docs/DATOS.md`, "How to compare two environments".** Give the host command per mode:
   - index mode: host `uv run python scripts/check_retrieval.py > host.txt` (no `--env-file`, code defaults on both sides);
   - deployment mode: host `uv run --env-file .env python scripts/check_retrieval.py > host.txt` (the same `.env` on both sides).

   Either add a "Host command" column to the modes table or write two lines, whichever is shorter. Apply the same split to §9.6 of `04-implementacion.md`, where `host.txt` (built with `--env-file`) is compared with `image-index.txt`. The PR body needs no change: its "How to test it" block compares the host with `--env-file` against `image-deploy.txt`, which is already a correct deployment-mode pair.
4. **README upgrade note (own finding).** In `README.md`, change "so the app now refuses to start with them" to "so the app now refuses to start with them inside Docker". In `README.es.md`, change "así que ahora la app no arranca con ellos" to "así que ahora la app no arranca con ellos dentro de Docker".
5. **Report.** Add a "Round 1 corrections" section at the end of `04-implementacion.md`: one row per instruction (1–4) with the file and the change. Below it, the four check summaries (`pytest`, `ruff check`, `ruff format --check`, `lint-imports`).
6. **Push and merge.** Push the corrections to the same branch. Wait for `gh pr checks 17` to be green on the new head commit, then merge with a merge commit and `--delete-branch`, as `/fase-corrige` does. Do not merge with red or pending CI. #13 closes through `Fixes #13`; #15 and #16 stay open.

### 5. Out of scope

- Any further change to `config.py` beyond the comment of instruction 1, and any change to `rag/`, `wiring.py`, `tools/`, `agent/`, the `Dockerfile` or `data_docs/`.
- Issue #16 (making the `search_docs` query deterministic) and issue #15 (renormalizing line endings).
- Re-running `scripts/run_evals.py` or editing `docs/EVALS.md`.
- Issues #6 (phase 9) and #7 (phase 10).
- Editing the user's `.env`, `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
