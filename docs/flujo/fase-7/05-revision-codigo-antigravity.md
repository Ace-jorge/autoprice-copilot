# Phase 7 — Technical review of the code

## Round 1

> Reviewer: Antigravity.
> Reviewed: PR #12 (`fase-7-delivery` vs `main`, 23 files), `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-7/03-decision.md`, `docs/flujo/fase-7/04-implementacion.md`, `src/autoprice_copilot/api/`, `app/`, `Dockerfile`, `.dockerignore`, `.gitattributes`, `.streamlit/config.toml`, `pyproject.toml`, `uv.lock`, `tests/test_{api,api_main,streamlit_app,dockerignore}.py`, `README.md`, `README.es.md`, `docs/assets/demo.gif`, and `docs/explicaciones/fase-7.md`.
> Verification run by reviewer:
> - `uv run ruff check .` → `All checks passed!`
> - `uv run ruff format --check .` → `97 files already formatted`
> - `uv run lint-imports` → `Contracts: 34 kept, 0 broken.` (93 files, 226 dependencies)
> - `gh pr checks 12` → 4/4 pass (`Lint and tests` on Python 3.11 and 3.12)
> - Diff scan across all changed text files and PR #12 body → no secrets, API keys, emails, or local host paths; `Dockerfile` and `.dockerignore` verified LF; `uv.lock` only adds the new packages without altering existing versions; `docs/assets/demo.gif` verified 339 KB, 760×547, 10 keyframes.
> - Core modules (`tools/`, `agent/`, `providers/`, `pricing/`, `rag/`, `data/`, `mcp_server/`, `evals/`, `wiring.py`, `config.py`, `schema.py`, `.env.example`, CI, and existing tests) are untouched.

## Blocking

None.

All 15 instructions in `docs/flujo/fase-7/03-decision.md`—including both blocking findings from the plan review (`B1` 34 `import-linter` contracts covering `api` and `app`, and `B2` Docker non-root ownership of `/app/data` and `HF_HOME` with `HF_HUB_OFFLINE=1` after build)—are implemented cleanly and verified:

- `src/autoprice_copilot/api/app.py` (137 lines) and `api/main.py` (23 lines) keep composition strictly in `api/main.py`, validate inputs tightly, use plain `def` endpoints, expose an explicit `ChatResponse` that hides `attempts`, raw tool outputs, `raw_arguments`, and `parse_error`, and handle `None` in `ToolCallSummary`.
- `app/streamlit_app.py` (95 lines) uses `@st.cache_resource` for the agent and per-tab `st.session_state` for `session_id` / history, escapes `$` before Markdown rendering, and safely renders `provider=None` and invalid tool calls in "Detalles".
- `Dockerfile` (62 lines) uses a pinned `uv` image (`0.13.9`), BuildKit cache mount (4.15 GB vs 6.62 GB), non-root `appuser` before running the three data/index scripts, cleans `/tmp/hf_datasets` and `$HF_HOME/hub/datasets--*` in the same `RUN`, and keeps secrets strictly out of the build context (locked by `.dockerignore` and `tests/test_dockerignore.py`).
- All 28 new tests mock the ports (`tests/fakes.py`) with no network or keys, cover main paths and error paths (validation, `providers_failed`, invalid tool call recovery, `no_docs`, unexpected 500, startup errors), and isolate `SETTINGS_ENV_VARS`.
- Out-of-scope issues `#6` and `#7` remain open and are linked under "Known issues" in PR #12 without `Fixes`.

## Recommended

### R1. Literal `\n` in the Dockerfile snippet of `docs/explicaciones/fase-7.md`

- **Where:** `docs/explicaciones/fase-7.md`, line 117.
- **What is wrong:** The Dockerfile snippet reads:
  `RUN --mount=type=cache,target=/root/.cache/uv \n    uv sync --locked --no-dev --no-install-project   # dependencias (capa pesada, se reutiliza)`
  with a literal `\n` instead of a line continuation and newline.
- **Why it matters:** The code block renders broken syntax that does not match the actual `Dockerfile` (lines 26–27) in the interview-prep explanation.
- **Proposal:** Replace `\n` on line 117 with a `\` line continuation followed by an actual newline.

### R2. Typo in `README.es.md` and `MCP_TIMEOUT` test date mismatch in both READMEs

- **Where:** `README.es.md` line 107; `README.md` lines 247 and 280; `README.es.md` lines 247 and 280.
- **What is wrong:**
  1. `README.es.md` line 107 says `"La API tarda unos un minuto en arrancar"` (duplicated determiner `"unos un"`).
  2. Both `README.md` and `README.es.md` state that the `MCP_TIMEOUT` workaround was tested live on `2026-11-27` (line 247), while the "Tested live vs. with mocks" table (line 280) dates those same 7 runs as `2026-11-26`.
- **Why it matters:** These are the final portfolio-facing READMEs; fixing a grammar typo and a conflicting date keeps the documentation consistent and polished.
- **Proposal:** Change `"unos un minuto"` to `"alrededor de un minuto"` in `README.es.md` line 107, and align the `MCP_TIMEOUT` live-test date across lines 247 and 280 in both `README.md` and `README.es.md`.

## Optional

### O1. Add a unit test for `ChatRequest` rejecting unknown fields (`extra="forbid"`)

- **Where:** `src/autoprice_copilot/api/app.py` (line 38) and `tests/test_api.py`.
- **What is wrong:** `ChatRequest` sets `model_config = ConfigDict(extra="forbid")` specifically so typos like `sesion_id` return 422 instead of silently starting a new session (`04-implementacion.md`, section 2, item 3), but `tests/test_api.py` does not have a test covering unknown request fields.
- **Why it matters:** Without a test, accidentally removing `extra="forbid"` would go unnoticed.
- **Proposal:** Add a short test in `tests/test_api.py` posting `{"question": "Hola", "sesion_id": "chat-1"}` and asserting HTTP 422 and `model.calls == []`.

### O2. Confirm Mermaid rendering in GitHub's rich diff before merging

- **Where:** `README.md` (lines 27–82), `README.es.md` (lines 27–82), and `docs/flujo/fase-7/04-implementacion.md` (section 6.7).
- **What is wrong:** All four Mermaid blocks have valid syntax and were verified locally with `mermaid.js 11.4.1`, but GitHub's own rendered view was not checked because the repository is private.
- **Why it matters:** Instruction 12 of `03-decision.md` asked to confirm the diagrams render cleanly on GitHub before closing the project's final README.
- **Proposal:** Open PR #12 → "Files changed" → rich diff on `README.md` and `README.es.md` once before merging.
