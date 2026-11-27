# Phase 7 — Coordinator decision on the plan

> Author: coordinator (Claude Code). Date: 2026-11-26.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-7/01-plan.md`, `docs/flujo/fase-7/02-revision-antigravity.md`.
> Checked against the code on `main` (`0c25b06`): the 26 `import-linter` contracts in `pyproject.toml` (every library-confinement contract lists `autoprice_copilot.mcp_server` and `autoprice_copilot.evals` as sources, so the pattern for a new entry layer is clear), `agent/copilot.py` (`ToolCallRecord.name: str | None`, `arguments: dict | None`), `rag/chroma_store.py` (`chromadb.PersistentClient`, read-write), `config.py` (relative paths `data/...`, `data_docs`), `wiring.py`, `tests/fakes.py` (`SETTINGS_ENV_VARS`, `build_test_agent`), `.gitignore`, `.python-version` (3.12), the build backend (`uv_build`, `readme = "README.md"`) and the open issues (#6, #7).
> Baseline on `main`: `uv run pytest` 475 passed; `uv run ruff check .` all checks passed; `uv run lint-imports` 26 kept, 0 broken.

## 1. Verdict

**APPROVED WITH CHANGES**

The plan is what phase 7 asks for and nothing more: two new entry points (`api/`, `app/`) that only **use** `wiring.build_agent` and `CopilotAgent.ask`, one `Dockerfile`, the final READMEs and the GIF. No change to `tools/`, `agent/`, `providers/`, `pricing/`, `rag/`, `data/`, `mcp_server/` or `wiring.py` — that is the proof that the layers hold. Zero cost (Gemini free tier and NVIDIA NIM for the live checks, nothing published), keys only at run time, tests offline with the existing fakes.

The two blocking comments of the reviewer are correct and I verified both. With them fixed, the plan can be implemented.

### Answers to the developer's questions

1. **Issue #7: mitigation only, no lazy loading. And #7 stays open.** Lazy loading would reverse phase 5 decision 6 (fail at startup, never half-built) and change `mcp_server/` or `wiring.py`, which this phase does not touch. `MCP_TIMEOUT` tested live and documented is the right move for a delivery phase. But the issue describes the 24–27 s startup itself, and that does not change; a client-side setting is a workaround, not a fix. So: **no `Fixes #7`**. The PR links #7 under "Known issues", and the README lists it as a known limitation with the verified workaround. Being able to say "I know the limitation, here is the workaround and here is why the real fix (lazy loading) was deferred" is stronger in an interview than closing it.
2. **Issue #6: out of phase 7.** Agreed. It is a tool bug and its fix needs a new live evaluation. It stays open and visible in both READMEs under known issues.
3. **Demo GIF: scripted capture (Playwright from the scratch directory, `uv run --with playwright`, nothing added to `pyproject.toml` or `uv.lock`), with the user's own recording as fallback.** Zero cost, reproducible, and the script goes in `04-implementacion.md`. Size limit: see instruction 13.
4. **`GET /health`: keep it, and keep the `HEALTHCHECK`.** It is ~5 lines, it never spends LLM quota, it is what any operator expects from an HTTP service, and it gives the Docker `HEALTHCHECK` (and the README's "is it up?" step) something cheap to call. It is not scope creep: it serves the phase's Docker deliverable. Fix the Streamlit side per R2.

## 2. Table of the reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| B1. `api` (and `app`) missing from the 13 library-confinement contracts; no contract forbids the package from importing `app` | **Accepted (blocking)** | Verified: every confinement contract (`sklearn`, `datasets`, the six provider SDKs, `chromadb`, `sentence_transformers`/`torch`, `langgraph`, `yaml`, `mcp`) lists every module that may **not** import the library, including `mcp_server` and `evals`. A new module that is not listed is unchecked: `api/` could import `chromadb` and `lint-imports` would stay green. A hole in the dependency rules is blocking by definition. |
| B2. Non-root user cannot read `HF_HOME` under `/root` nor write `data/chroma` | **Accepted (blocking)** | Verified: `ChromaRetriever` opens `chromadb.PersistentClient` (read-write SQLite, needs to create journal/lock files in the directory) and `/root` is `700` in Debian images. With `HF_HUB_OFFLINE=1` the embedder would fail at startup. Running the three scripts **as the non-root user** is the simplest fix and avoids a `chown -R` layer that duplicates ~500 MB. I add two details the review missed (instruction 6). |
| R1. Public tool-call model must accept `name`/`arguments` = `None` | **Accepted** | Verified in `ToolCallRecord`. An invalid tool call that the agent recovered from would otherwise turn a good answer into an HTTP 500 and crash the "Detalles" expander. |
| R2. `HEALTHCHECK` marks the Streamlit container `unhealthy`; snippet needs `import` and `timeout` | **Accepted** | Real bug in the plan's command. `--no-healthcheck` on the Streamlit `docker run` in both READMEs is one flag; the snippet as written would not even run. |
| R3. Clear `SETTINGS_ENV_VARS` in the Streamlit tests; cover `provider=None` | **Accepted** | Same class of bug as phase 6 R1 (tests depending on the developer's shell). The `providers_failed` render path is the one most likely to break (`None` provider). |
| R4. `README.md` out of the dependency layer; drop the raw HF datasets cache from the image | **Accepted** | Verified: the first `uv sync` uses `--no-install-project`, so `README.md` is not needed there; it is needed by `uv_build` in the second sync (`readme = "README.md"`), so it moves to the second `COPY`. Removing the raw dataset cache in the same `RUN` is one line and removes a duplicate copy of the data from a heavy image. |
| O1. `no_docs` test and unexpected-500 test in `tests/test_api.py` | **Accepted (both)** | "I don't know" is a core requirement of the spec and must be locked at every entry point. The 500 test checks a claim the plan makes (no traceback to the client), which is a security property, and it is a few lines with `raise_server_exceptions=False`. |
| O2. #7 closure hygiene | **Accepted** | See answer 1: #7 stays open, no `Fixes #7`. |
| O3. Compact GIF; check Mermaid rendering on GitHub | **Accepted** | Repo size matters for a portfolio, and a broken diagram on the README is the first thing a recruiter sees. Verified on the PR's rendered files, not only locally. |

## 3. Instructions for the developer

1. **Branch.** `fase-7-delivery` from the current `main` (`0c25b06`). The files in `docs/flujo/fase-7/` (01, 02, 03) are the first commit of that branch.
2. **API contract.** Implement decision 1 as written (`POST /chat`, `GET /health`, `session_id` regex `^[A-Za-z0-9_-]{1,64}$`, `MAX_QUESTION_CHARS = 2000` as a named constant, plain `def` endpoints, failed turns as HTTP 200 with `status` and `completed=false`). `ChatResponse` is an explicit model: it **never** contains `attempts`, raw tool `output`, `raw_arguments` or `parse_error`. Its tool-call item types `name: str | None` and `arguments: dict[str, Any] | None` (R1).
3. **Composition.** `api/app.py` exposes `create_app(agent_factory)` and does not import `wiring`; `api/main.py` exposes `build_app()` and is the only API module that imports `wiring`. The agent is built once in the lifespan; a factory error stops startup. Logging with `logging`, no `print`.
4. **`import-linter` (B1).** Make `app` a second root package (`app/__init__.py` with a docstring, `root_packages = ["autoprice_copilot", "app"]`). Then:
   - add `autoprice_copilot.api` **and** `app` to the `source_modules` of all 13 library-confinement contracts;
   - add the plan's new contracts: `api` entry layer (no `data`, `pricing`, `rag`, `providers`, `evals`), `api.app` does not import `wiring`, nothing else in the package imports `api`, `fastapi` only by `api` (with `app` among the sources), `streamlit` only by `app`;
   - one `independence` contract with the three entry points `autoprice_copilot.api`, `autoprice_copilot.mcp_server` and `app` (replaces the plan's two-module one);
   - `app` does not import `data`, `pricing`, `rag`, `providers`, `evals` directly;
   - nothing in `autoprice_copilot` imports `app`;
   - add `autoprice_copilot.api` to "nothing else imports `mcp_server`" and "nothing else imports `evals`".
   
   Break each **new** contract once on purpose and paste the `lint-imports` output in `04-implementacion.md`, plus one break of an extended confinement contract from `api` (for example a `import chromadb` in `api/app.py`). Use the AST fallback only if `lint-imports` cannot load `app` from the repo root; in that case paste the error and the allowlist must block the same libraries.
5. **Streamlit.** As decision 3. The "Detalles" expander handles `provider=None`, `name=None` and `arguments=None` without crashing (R1, R3). It shows only provider, status and tool name + arguments, never attempts or raw outputs (same rule as the API).
6. **Dockerfile (B2, R2, R4).**
   - Create the non-root user **with a home directory** (Streamlit writes under `~`).
   - `ENV HF_HOME=/app/.cache/huggingface` and `HF_DATASETS_CACHE=/tmp/hf_datasets` before the data step.
   - Give the user ownership of only the directories it must write (`/app/data`, `/app/.cache`), created empty, then `USER` **before** running `download_data.py`, `train_price_model.py` and `build_index.py`.
   - Run the scripts with the venv's Python (`/app/.venv/bin/python scripts/...` or `PATH`), **not** `uv run`: `uv run` may try to sync the root-owned `.venv` and fail.
   - Remove `/tmp/hf_datasets` and any `$HF_HOME/hub/datasets--*` at the end of the **same** `RUN`.
   - `HF_HUB_OFFLINE=1` is set **after** that `RUN` (setting it before would break the downloads).
   - First `COPY` = `pyproject.toml` + `uv.lock` only; `README.md` goes with the second `COPY`.
   - `HEALTHCHECK` uses `python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)"` with a start period that covers the measured startup.
   - No `ENV`/`ARG` with secrets. `uv` image pinned to an exact version. Line endings LF.
7. **`.dockerignore`** keeps out `.env`, `.env.*`, `.venv/`, `data/`, `.git/` and caches; `tests/test_dockerignore.py` locks `.env`, `.env.*` and `data/`.
8. **Tests.** Everything in the plan's test plan, plus:
   - `tests/test_api.py`: an invalid tool call (agent recovers and answers) returns 200 with `name`/`arguments` possibly `None` (R1); a `no_docs` turn returns `status="no_docs"`, `completed=true`, `sources=[]` and the agent's "no sé" text (O1); an unexpected exception returns 500 and the body contains no traceback nor the exception message (O1);
   - `tests/test_streamlit_app.py`: the fixture clears `SETTINGS_ENV_VARS` (R3); a `providers_failed` turn (`provider=None`) renders the message and the expander without an exception (R3).
   - Doubles on the ports only (`tests/fakes.py`). No test touches the network, Docker or a real model. The existing tests are not modified; say so in `04-implementacion.md`.
9. **Dependencies.** `fastapi`, `uvicorn` (plain), `streamlit` as runtime; `httpx` as dev. Nothing else. Report the versions, the `.venv` growth and the final image size. Optional SDK extras are **not** done in this phase whatever the size is (see "Out of scope"); the number is reported for the record.
10. **Live checks** (outputs in `04-implementacion.md`, with `<path-to-repo>` and no keys): `docker build` time and size; API container `/health`, one `/chat` with Gemini, one with `DEFAULT_PROVIDER=nvidia_nim`, one follow-up with the same `session_id`; `docker ps` shows `healthy` for the API container; Streamlit container started with `--no-healthcheck` answers one question; `docker run --rm autoprice-copilot ls -a /app` shows no `.env`; `uvicorn --factory` locally with the same calls. Pause between calls (Gemini 15 RPM).
11. **Issue #7.** Test `MCP_TIMEOUT` live as decision 8 says (6 runs, log evidence). Document it in both READMEs only if it works. The PR does **not** use `Fixes #7`; it links #6 and #7 under "Known issues".
12. **READMEs.** Decision 10 as written, in both languages, with: the Streamlit `docker run` including `--no-healthcheck`; the agent graph generated from `draw_mermaid()` (if it emits `classDef`/frontmatter that renders badly on GitHub, remove the styling lines and keep nodes and edges); known issues #6, #7, single worker, memory lost on restart, no concurrent turns per session. The "tested live / with mocks" table adds FastAPI, Streamlit and Docker honestly (Docker: local only, not in CI). Check both Mermaid diagrams on the PR's rendered view and say so in `04-implementacion.md`.
13. **GIF.** `docs/assets/demo.gif`, **≤ 3 MB** (aim for 1–2 MB: keyframes, `optimize=True`, per-frame durations). It must show no key, no local path and no personal data. Capture script pasted in `04-implementacion.md`.
14. **Explanation.** `docs/explicaciones/fase-7.md` in plain Spanish, with "Arquitectura y principios en esta fase", and at least: why the API builds the agent once (lifespan + factory), why `/chat` returns 200 on a failed turn, why the data is baked into the image and the keys are not, and why #7 stays open.
15. **Before pushing:** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports` all green, outputs pasted. One PR to `main`, small Conventional Commits as in decision 11.

## 4. Out of scope

- Fixing #6; lazy loading or any change to the MCP server startup (#7 stays open).
- Changes to `tools/`, `agent/`, `providers/`, `pricing/`, `rag/`, `data/`, `mcp_server/`, `evals/`, `wiring.py`, `config.py`, `schema.py`, the system prompt, `docs/EVALS.md` (including its Spanish generated block), `DEFAULT_PROVIDER` / `FALLBACK_PROVIDER`.
- A new evaluation run.
- Optional extras for the provider SDKs, multi-stage builds, `docker compose`, a Docker build job in CI, publishing the image, cloud deployment.
- Authentication, CORS, rate limiting, streaming (SSE/WebSocket), persistent or shared checkpointer, several workers, per-session locks, `/sessions` or history endpoints.
- New `Settings` fields (host, port, question length) — CLI flags and named constants are enough.
- A provider picker in the UI, chat export, custom styling.
- Playwright (or any GIF tool) as a project dependency or a script in `scripts/`.
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
