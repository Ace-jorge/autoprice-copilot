# Phase 7 — Coordinator verdict on the code

## Round 1

> Author: coordinator (Claude Code). Date: 2026-11-27.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-7/01-plan.md` to `05-revision-codigo-antigravity.md`.
> Reviewed: PR #12 (`fase-7-delivery` → `main`, 8 commits, 23 files, +2,646 / −65): the full diff of `src/autoprice_copilot/api/`, `app/`, `Dockerfile`, `.dockerignore`, `.gitattributes`, `.streamlit/config.toml`, `pyproject.toml` (dependencies and the 34 `import-linter` contracts), the four new test files, `README.md`, `README.es.md` and `docs/explicaciones/fase-7.md`; the PR description; `gh issue list --state all`.

### 1. Verdict

**APPROVED WITH CHANGES**

- **PR:** #12, *Phase 7: FastAPI, Streamlit, Docker and the final README*.
- **CI (`gh pr checks 12`):** green, 4/4 (`Lint and tests` on Python 3.11 and 3.12, two runs).
- **Run by me on `fase-7-delivery`:**
  - `uv run pytest` → **503 passed** in 53.7 s (475 before + 28 new)
  - `uv run ruff check .` → All checks passed!
  - `uv run ruff format --check .` → 97 files already formatted
  - `uv run lint-imports` → **Contracts: 34 kept, 0 broken.**

The implementation follows the plan and the 15 instructions of `03-decision.md`. What I checked myself in the diff:

- **No core module changed.** The diff touches no file under `tools/`, `agent/`, `providers/`, `pricing/`, `rag/`, `data/`, `mcp_server/` or `evals/`, nor `wiring.py`, `config.py`, `schema.py`, CI or any existing test. Four entry points now run on the same code, which is the DRY promise of the spec, with evidence.
- **B1 (plan review) is fixed for real.** `api` and `app` are in all 13 library-confinement contracts. There are contracts for "nothing imports `api`/`app`", for `fastapi` only in `api` and `streamlit` only in `app`, and one `independence` contract over the three entry points. Every new contract was broken on purpose (`04-implementacion.md` §4.3).
- **Composition.** `api/app.py` does not import `wiring` (a contract checks it). `api/main.py` is 23 lines and only composes. The agent is built once in the lifespan, and a startup error stops the server.
- **Public contract.** `ChatResponse` / `ToolCallSummary` are explicit. No `attempts`, raw `output`, `raw_arguments` or `parse_error`, and `None` is accepted where `ToolCallRecord` allows it. `extra="forbid"` on the request is a good addition.
- **Dockerfile.** Every B2/R2/R4 point is applied:
  - the non-root user runs the scripts and owns only `data/` and `.cache/`;
  - `HF_HUB_OFFLINE=1` is set after the downloads;
  - the raw dataset cache is removed in the same `RUN`;
  - `README.md` is copied in the second `COPY`;
  - the `HEALTHCHECK` imports `urllib.request` and passes a timeout;
  - `uv` is pinned;
  - no secrets.

  The BuildKit cache mount (6.62 → 4.15 GB) is a justified, measured deviation and adds no file.
- **Zero cost and secrets.** The live checks used only Gemini (free tier) and NVIDIA NIM. The 7 Claude Code runs used the subscription (`apiKeySource: "none"`). `.env` is absent from the image (checked live), and a test locks the `.dockerignore`. The diff and the PR body contain no keys, emails or local paths: they use `<path-to-repo>`.
- **Tests offline.** The doubles sit on the ports. `SETTINGS_ENV_VARS` is cleared in the API-main and Streamlit tests. `no_docs`, `providers_failed`, the recovered invalid tool call and the 500 without details are all locked.
- **README honesty.** "Tested live vs. with mocks" is accurate:
  - Docker is "local only, not in CI";
  - the five providers are "mocks only, never live";
  - the data is "US data as a proxy";
  - the documents are self-authored.
- **#6 and #7** stay open and are linked under "Known issues" without `Fixes`, as decided.

What is missing is small and listed below. Instruction 3 is about the issue rule in `CLAUDE.md`.

### 2. Table of the reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| R1. Literal `\n` in the Dockerfile snippet of `docs/explicaciones/fase-7.md` (line 117) | **Accepted** | Verified. The explanation is what the user studies for the interview, and the snippet must match the real `Dockerfile`. |
| R2. "unos un minuto" in `README.es.md` (line 107); `MCP_TIMEOUT` test dated 2026-11-27 (line 247) and 2026-11-26 (line 280) in both READMEs | **Accepted** | Both verified. The final README is the portfolio's front page. The date must be the **real** one: take it from the timestamps of Claude Code's MCP log files, not from memory. |
| O1. Test that `ChatRequest` rejects unknown fields (`extra="forbid"`) | **Accepted** | The developer added `extra="forbid"` on purpose (a typo in `session_id` would silently start a new conversation). A deliberate behavior without a test can be lost unnoticed. It is three lines. |
| O2. Confirm the Mermaid diagrams on GitHub's rendered view | **Accepted, as a condition to merge** | Instruction 12 of `03-decision.md` asked for it, and it was not done: the repo is private and the developer has no logged-in browser. The mermaid.js 11.4.1 check is good evidence but not the same renderer. The **user** opens it once (instruction 4). |

### 3. Instructions for the developer

1. **R1.** In `docs/explicaciones/fase-7.md`, replace the literal `\n` with a real line break after the `\` continuation, so the snippet matches lines 26–27 of the `Dockerfile`.
2. **R2.**
   - In `README.es.md` line 107, change "unos un minuto" to "alrededor de un minuto".
   - In both READMEs, make the `MCP_TIMEOUT` test date the same in the MCP section and in the "Tested live" table. Use the real date from the timestamps of the `mcp-logs-autoprice` files, and fix `04-implementacion.md` §6.5 too if it differs.
3. **Issue for the index divergence (rule of `CLAUDE.md`).** `04-implementacion.md` §6.2 reports a finding outside the phase: the same REPUVE question returned a different set of fragments above the threshold from the index built inside the image and from the local index (same 27 documents, same pinned embedding model). It was left uninvestigated, which is correct because RAG is out of scope.
   - Record it with `gh issue create --label bug`. Include the two source lists, the observation that both cited `repuve-consulta` first, and the likely causes to check: a stale local index, or CPU numeric differences between Windows and Linux near the 0.85 threshold.
   - Link it in the PR description under "Known issues" (no `Fixes`).
   - Add it to the known issues of both READMEs in one line.
4. **O2.** Ask the user to open PR #12 → "Files changed" → `README.md` and `README.es.md` → rich diff, and confirm that both diagrams render in light and dark themes. Record the answer in `04-implementacion.md` §6.7. If a diagram fails, fix it in this PR. **Do not merge before this confirmation.**
5. **O1.** Add `test_chat_rejects_unknown_fields` to `tests/test_api.py`: post `{"question": "Hola", "sesion_id": "chat-1"}`, assert 422 and `model.calls == []`.
6. Add a "Round 1 corrections" section to `04-implementacion.md` listing items 1–5 with their evidence (the new issue number, the user's Mermaid confirmation, the date source).
7. Push to the same branch. Before merging: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` green, `gh pr checks 12` green. Then merge with a merge commit and `--delete-branch`, as `CLAUDE.md` says. No second code review round is needed for these changes.

### 4. Out of scope

- Fixing #6, #7 or the new index-divergence issue (no lazy loading, no change to `rag/` or the threshold, no new evaluation).
- A `max_chars` limit on the Streamlit `chat_input` that mirrors `MAX_QUESTION_CHARS`. The demo is local and single-user, `app` may not import `api` (independence contract), and moving the constant to `config.py` changes a file this phase does not touch.
- Reducing the 4.15 GB image (optional SDK extras, multi-stage), a Docker job in CI, `docker compose`, publishing the image.
- Authentication, CORS, rate limiting, streaming, persistent memory, several workers, per-session locks.
- Changes to `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
