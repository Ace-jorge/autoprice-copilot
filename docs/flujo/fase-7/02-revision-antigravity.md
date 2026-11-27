# Phase 7 — Technical review of the plan

> Reviewer: Antigravity.
> Reviewed: `docs/flujo/fase-7/01-plan.md` against `docs/PROYECTO.md`, `CLAUDE.md`, `pyproject.toml`, `src/autoprice_copilot/wiring.py`, `src/autoprice_copilot/config.py`, `src/autoprice_copilot/agent/copilot.py`, `src/autoprice_copilot/rag/chroma_store.py`, `tests/fakes.py`, and `docs/flujo/fase-5/06-veredicto.md` / `docs/flujo/fase-6/06-veredicto.md`.

Overall, the plan is well scoped, adheres to KISS/YAGNI, keeps `tools/`, `agent/`, `providers/`, `pricing/`, `rag/`, `data/`, `mcp_server/`, and `wiring.py` untouched, and respects the zero-cost and offline-test constraints. There are two blocking issues (one in the `import-linter` contracts and one in the Docker non-root setup) and four recommended improvements to address before implementation.

## Blocking

### B1. `autoprice_copilot.api` (and `app`) omitted from the 13 existing library-confinement `import-linter` contracts

- **Where:** `docs/flujo/fase-7/01-plan.md` (Decision 7, lines 163–170) and `pyproject.toml` (lines 167–441, 503–519).
- **What is wrong:** Decision 7 item 6 only adds `autoprice_copilot.api` to two existing contracts (`"nothing else in the package imports mcp_server"` and `"nothing else in the package imports evals"`). It does **not** add `autoprice_copilot.api` (nor `app`, if `app` becomes a second root package) to the `source_modules` of the 13 external-library confinement contracts in `pyproject.toml`:
  - `sklearn` / `joblib` (lines 167–185)
  - `datasets` (lines 187–204)
  - `langchain_nvidia_ai_endpoints` (lines 206–230)
  - `langchain_google_genai` (lines 232–256)
  - `langchain_openai` / `openai` (lines 258–282)
  - `langchain_anthropic` / `anthropic` (lines 284–308)
  - `langchain_aws` / `boto3` / `botocore` (lines 310–334)
  - `langchain_azure_ai` / `azure` (lines 336–360)
  - `chromadb` (lines 362–381)
  - `sentence_transformers` / `torch` (lines 383–402)
  - `langgraph` (lines 404–420)
  - `yaml` (lines 422–441)
  - `mcp` / `mcp_types` (lines 503–519)
  In addition, if `app` is added to `root_packages = ["autoprice_copilot", "app"]`, Decision 7 does not list a contract forbidding `autoprice_copilot` modules (in particular `wiring`, `api`, and `mcp_server`) from importing `app`, which is required by the dependency table in `docs/PROYECTO.md` (lines 169–170).
- **Why it matters:** Because `import-linter` confines an external library by listing every other module in `source_modules` (as noted in `pyproject.toml`, lines 72–73), leaving `autoprice_copilot.api` (and `app`) out creates an unenforced hole in the mandatory dependency rules of `docs/PROYECTO.md` (lines 161–180): `api/` or `app/` could directly import `chromadb`, `sklearn`, `langgraph`, `mcp`, or any provider SDK while `lint-imports` still reports 0 broken.
- **Proposal:** Add `autoprice_copilot.api` to `source_modules` in all 13 library-confinement contracts in `pyproject.toml`. If `app` is configured in `root_packages`, also add `app` to `source_modules` of those 13 contracts plus the new `fastapi` contract, and add a contract forbidding `autoprice_copilot` modules from importing `app`. (If the AST allowlist fallback in `tests/test_streamlit_app.py` is used for `app/`, the allowlist already blocks those external libraries in `app/`, so only `autoprice_copilot.api` needs to be added to the 13 contracts.)

### B2. Docker non-root user lacks ownership/access to `data/chroma` and `HF_HOME` at runtime

- **Where:** `docs/flujo/fase-7/01-plan.md` (Decision 4, lines 115–126) and `src/autoprice_copilot/rag/chroma_store.py` (`_client`, lines 113–116).
- **What is wrong:** The planned `Dockerfile` runs `download_data.py`, `train_price_model.py`, and `build_index.py` as `root` and only switches to `USER non-root` afterward, without setting an explicit user-readable/writable `HF_HOME` or fixing ownership on `/app/data`.
- **Why it matters:** The container will fail at startup under `USER non-root` for two reasons:
  1. Unless `HF_HOME` is explicitly set to a non-root path before `build_index.py`, the embedding model is cached under `/root/.cache/huggingface`, which the non-root user cannot read; combined with `HF_HUB_OFFLINE=1`, loading `SentenceTransformerEmbedder` will fail immediately.
  2. `ChromaRetriever` opens `data/chroma` through `chromadb.PersistentClient`, which opens `chroma.sqlite3` in read-write mode (SQLite WAL/journal/lock files). If `data/chroma` is owned by `root`, ChromaDB fails at startup with a read-only database error.
- **Proposal:** Create the non-root user, set `ENV HF_HOME=/app/.cache/huggingface`, give that user ownership of `/app`, and switch to `USER <non-root>` **before** running `download_data.py && train_price_model.py && build_index.py`. Running those scripts as the non-root user naturally gives it ownership of `data/` and `$HF_HOME` without needing a separate `chown -R` layer (which would duplicate ~500 MB in the image).

## Recommended

### R1. `ChatResponse.tool_calls` must handle invalid tool calls (`name` or `arguments` can be `None`)

- **Where:** `docs/flujo/fase-7/01-plan.md` (Decision 1, lines 71–73; Decision 3, line 104; Test plan, line 222) and `src/autoprice_copilot/agent/copilot.py` (`ToolCallRecord`, lines 32–47).
- **What is wrong:** The plan defines `"tool_calls": [{name, arguments}]` without addressing invalid tool calls. In `AgentAnswer.tool_calls`, `ToolCallRecord` has `name: str | None` and `arguments: dict[str, Any] | None`, where `arguments` is `None` whenever a provider emits unparseable tool-call arguments.
- **Why it matters:** If the public response model types `name: str` and `arguments: dict[str, Any]` as non-optional, any turn that contained an invalid tool call (even if the agent recovered on a subsequent round and answered) will raise a Pydantic `ValidationError` and return HTTP 500. Similarly, `app/streamlit_app.py` could fail when rendering the "Detalles" expander if it assumes `arguments` is always a `dict`.
- **Proposal:** Type the public tool-call model fields as `name: str | None` and `arguments: dict[str, Any] | None` (matching `ToolCallRecord` while still omitting `output`, `raw_arguments`, and `parse_error`), handle `None` gracefully in Streamlit's "Detalles" expander, and add a test case in `tests/test_api.py` covering an invalid tool call.

### R2. Docker `HEALTHCHECK` will mark the Streamlit container `unhealthy`

- **Where:** `docs/flujo/fase-7/01-plan.md` (Decision 4, lines 124 and 133–134).
- **What is wrong:** The image bakes in `HEALTHCHECK` probing `http://localhost:8000/health`, while the Streamlit `docker run` example starts Streamlit on port 8501 without disabling the healthcheck.
- **Why it matters:** When running Streamlit from the same image, port 8000 is not listening, so Docker will repeatedly fail the healthcheck and mark the running demo container as `unhealthy`. (Also ensure the inline Python snippet imports `urllib.request` and passes a `timeout`.)
- **Proposal:** If the coordinator keeps `GET /health` and `HEALTHCHECK` (Question 4), add `--no-healthcheck` to the Streamlit `docker run` command in both the plan and the READMEs, and use `python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)"` in the `HEALTHCHECK`.

### R3. Isolate `SETTINGS_ENV_VARS` in `tests/test_streamlit_app.py` and cover `provider=None`

- **Where:** `docs/flujo/fase-7/01-plan.md` (Test plan, lines 232–239).
- **What is wrong:** `tests/test_api_main.py` clears `SETTINGS_ENV_VARS`, but the `tests/test_streamlit_app.py` fixture only mentions monkeypatching `autoprice_copilot.wiring.build_agent` and clearing `st.cache_resource`.
- **Why it matters:** `app/streamlit_app.py` calls `Settings()` before `build_agent(Settings())`. As caught in Phase 6 (`docs/flujo/fase-6/06-veredicto.md`, R1), an invalid or conflicting environment variable in the developer's shell (e.g., `LLM_TEMPERATURE=99` or `DEFAULT_PROVIDER=gemini` with `FALLBACK_PROVIDER=gemini`) will fail `Settings()` before the monkeypatched `build_agent` runs. In addition, the Streamlit test list covers startup errors but not a `providers_failed` turn where `answer.provider` is `None`.
- **Proposal:** Clear `SETTINGS_ENV_VARS` (from `tests/fakes.py`) in the `tests/test_streamlit_app.py` fixture, and add a test case with a `providers_failed` response (`provider=None`) to ensure the chat view and "Detalles" expander render cleanly.

### R4. Avoid invalidating the Docker dependency layer on `README.md` edits and drop the raw HF datasets cache

- **Where:** `docs/flujo/fase-7/01-plan.md` (Decision 4, lines 118–120).
- **What is wrong:** Two small Dockerfile details hurt image size (Risk 1) and build speed:
  1. `README.md` is included in the first `COPY` before `uv sync --locked --no-dev --no-install-project`. `--no-install-project` does not build the project package or read `README.md`, so copying it there needlessly invalidates the ~1.5 GB dependency cache layer whenever `README.md` is edited.
  2. `download_data.py` caches the raw Hugging Face dataset under `$HF_HOME` (`datasets/` and `hub/datasets--*`), which stays in the final image even though the runtime only reads `data/listings/*.parquet`.
- **Why it matters:** Moving `README.md` to the second `COPY` keeps rebuilds fast during README work, and cleaning the datasets cache in the same `RUN` step avoids baking a duplicate copy of the raw dataset into an already heavy image—with zero extra complexity.
- **Proposal:** Copy only `pyproject.toml` and `uv.lock` before `--no-install-project`, move `README.md` to the second `COPY`, and point `HF_DATASETS_CACHE=/tmp/hf_datasets` (removing `/tmp/hf_datasets` and any `$HF_HOME/hub/datasets--*` directory at the end of the same `RUN` step).

## Optional

### O1. Add a `status="no_docs"` test (and optionally an unexpected-500 test) in `tests/test_api.py`

- **Where:** `docs/flujo/fase-7/01-plan.md` (Test plan, lines 213–226).
- **What is wrong:** `tests/test_api.py` tests `"answered"` and `"providers_failed"`, but does not explicitly verify `"no_docs"` ("I don't know") or Decision 1's claim that an unexpected exception returns 500 without a traceback.
- **Why it matters:** Answering "I don't know" without inventing data is a core requirement in `docs/PROYECTO.md` (line 81); locking `status="no_docs"`, `completed=true`, and `sources=[]` at the HTTP layer takes only a few lines.
- **Proposal:** Add a short test for a `no_docs` turn (and optionally one using `TestClient(app, raise_server_exceptions=False)` for an unexpected exception returning 500 with no traceback).

### O2. Issue #7 closure hygiene (`Fixes #7` vs keeping #7 open)

- **Where:** `docs/flujo/fase-7/01-plan.md` (Inherited items, line 25; Decision 8, lines 172–178; Question 1, line 269).
- **What is wrong:** Decision 8's choice to test and document `MCP_TIMEOUT` rather than introduce lazy loading is the right KISS trade-off for Phase 7 and preserves Phase 5's fail-fast startup. However, issue #7 describes the 24–27 s startup time itself, whereas `MCP_TIMEOUT` is a client-side workaround.
- **Why it matters:** Closing #7 with `Fixes #7` while startup remains 24–27 s could look inconsistent to someone reading the issue history.
- **Proposal:** For Question 1, favor the `MCP_TIMEOUT` mitigation without lazy loading, and either keep #7 open under "Known issues" (commenting with the verified workaround) or explicitly note on #7 that the documented timeout resolves it before closing with `Fixes #7`.

### O3. Keep `docs/assets/demo.gif` compact and check GitHub Mermaid rendering

- **Where:** `docs/flujo/fase-7/01-plan.md` (Decision 9, line 182; Decision 10, line 191).
- **What is wrong:** A 5 MB GIF in git is fairly heavy for a chat UI that changes only a few frames per turn, and LangGraph's `draw_mermaid()` sometimes outputs styling directives (`classDef` / frontmatter) that render awkwardly in GitHub's light/dark themes.
- **Why it matters:** Smaller assets keep clone size down, and clean Mermaid rendering matters for a portfolio README.
- **Proposal:** Stitch keyframe screenshots with Pillow using `optimize=True` and per-frame display durations to target ~1–2 MB rather than 5 MB, and verify both Mermaid diagrams in GitHub's Markdown preview before merging.
