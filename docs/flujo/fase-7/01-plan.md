# Phase 7 — Plan: FastAPI, Streamlit, Docker and the final README

> Author: developer (Claude Code). Status: pending review.
> Sources: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-0/*` to `docs/flujo/fase-6/*` (especially `fase-5/03-decision.md` decision 6, `fase-5/06-veredicto.md` on startup time, `fase-6/03-decision.md` and `fase-6/06-veredicto.md` "Out of scope"), `docs/explicaciones/fase-4.md` to `fase-6.md`, the current code of `wiring.py`, `config.py`, `agent/copilot.py`, `agent/graph.py`, `mcp_server/__main__.py`, `scripts/ask.py`, `tests/fakes.py`, `pyproject.toml`, `.github/workflows/`, `.gitignore`, `README.md`, `README.es.md`, and the open GitHub issues (`gh issue list --state open`).
> Local paths written as `<path-to-repo>`.

## Objective

Deliver the project: the same agent that `scripts/ask.py` uses today becomes reachable through an **HTTP API**, a **web demo** and a **Docker image**, and the README becomes the final one.

| Deliverable | Technology from the job opening | What it is |
|---|---|---|
| `api/`: `POST /chat` (+ `GET /health`) | Python, LLMs, AI Agents (served) | FastAPI app over `CopilotAgent`, with per-session memory through `session_id` |
| `app/streamlit_app.py` | Delivery / demo | Minimal chat UI in Spanish over the same `CopilotAgent` |
| `Dockerfile` | Delivery | One image that runs the API by default and Streamlit on demand, with data, model and index built inside |
| Final `README.md` / `README.es.md` | All (portfolio) | Mermaid diagrams, "tested live / with mock" table, eval results, demo GIF, quickstart |
| `docs/explicaciones/fase-7.md` | — | Plain-Spanish explanation for the interview |

Nothing in `tools/`, `agent/`, `providers/`, `pricing/`, `rag/`, `data/`, `mcp_server/` or `wiring.py` changes: the new entry points only **use** `wiring.build_agent` and `CopilotAgent.ask`. That is the "each tool implemented once, used by agent, MCP and API" promise of the spec (DRY) and the evidence that the layers hold.

## Inherited items and open issues

| Item | Where it comes from | What this plan does |
|---|---|---|
| **#7** MCP server startup (24–27 s) close to Claude Code's 30 s connection timeout (`enhancement`) | `fase-5/06-veredicto.md`: "pending for phase 7" | **Included, mitigation only** (decision 8): test `MCP_TIMEOUT` live with Claude Code and document it in both READMEs. Lazy loading is proposed as **not done** (question 1). The PR uses `Fixes #7` only if the coordinator accepts the mitigation as the fix; otherwise it stays linked under "Known issues". |
| **#6** `search_similar_listings` matches CX-5 with CX-30 2.5 (`bug`) | Phase 2 matching logic, found in phase 5 | **Not included.** It is a tool bug, not delivery, and its "done when" requires re-running the live evaluation. It stays open and stays in the README's known issues (question 2). |
| Optional SDK extras / Docker image size | `fase-6/03-decision.md` "Out of scope": "phase 7, if needed" | Not done unless the measured image size makes it necessary (decision 6). The size is measured and reported. |
| Generated block of `docs/EVALS.md` still in Spanish | `docs/EVALS.md` header | Out of scope (it means changing `evals/report.py` and its tests; it is not delivery). |
| `docs/PROYECTO.md` still names `langchain_google_vertexai` among confined libraries | `fase-6/06-veredicto.md` | Not touched: only the user edits the spec. |

## Files

### Created

| File | What it is for |
|---|---|
| `src/autoprice_copilot/api/__init__.py` | Package docstring: the HTTP entry layer |
| `src/autoprice_copilot/api/app.py` | `create_app(agent_factory)`: the FastAPI app, `ChatRequest` / `ChatResponse`, `POST /chat`, `GET /health`. Does **not** import `wiring` (tested with a fake agent, like `mcp_server/server.py`) |
| `src/autoprice_copilot/api/main.py` | `build_app()`: the composition for `uvicorn --factory`, `create_app(lambda: build_agent(Settings()))`. The only API module that imports `wiring` |
| `app/streamlit_app.py` | Streamlit chat: builds the agent once (`st.cache_resource`), keeps a `session_id` per browser session, shows the answer, the provider and the tool calls |
| `.streamlit/config.toml` | `gatherUsageStats = false` (no telemetry from the demo) and `headless = true` |
| `Dockerfile` | One image: `uv sync --locked --no-dev`, downloads the data, trains the baseline, builds the index (embedding model cached in the image), runs as a non-root user, `CMD` = the API, `HEALTHCHECK` on `/health` |
| `.dockerignore` | Keeps `.env`, `.env.*`, `.venv/`, `data/`, `.git/` and caches out of the build context |
| `tests/test_api.py` | API tests with `TestClient` and a `CopilotAgent` over fake chat models and fake tool dependencies |
| `tests/test_api_main.py` | `build_app()` wires `Settings` → `build_agent` (monkeypatched), no real model or data |
| `tests/test_streamlit_app.py` | UI tests with Streamlit's `AppTest` (no browser), `build_agent` monkeypatched to return a fake agent |
| `tests/test_dockerignore.py` | Guard: `.dockerignore` excludes `.env`, `.env.*` and `data/` (so a key can never be baked into an image) |
| `docs/assets/demo.gif` | Demo GIF for the README (decision 9, question 3) |
| `docs/explicaciones/fase-7.md` | Spanish explanation, including "Arquitectura y principios en esta fase" |
| `docs/flujo/fase-7/04-implementacion.md` | Implementation report (in `/fase-implementa`) |

### Modified

| File | Change |
|---|---|
| `pyproject.toml` | Dependencies `fastapi`, `uvicorn`, `streamlit`; dev dependency `httpx` made explicit (needed by `TestClient`, today only transitive); new `import-linter` contracts (decision 7); `root_packages` if `app` becomes a checked package (decision 7) |
| `uv.lock` | Regenerated by `uv add` |
| `README.md`, `README.es.md` | Final version (decision 10) |
| `app/__init__.py` (new, empty docstring) | Only if decision 7 makes `app` a package checked by `import-linter` |

### Not modified (on purpose)

`src/autoprice_copilot/{tools,agent,providers,pricing,rag,data,mcp_server,evals}/`, `wiring.py`, `config.py`, `schema.py`, `.env.example`, `docs/EVALS.md`, `docs/DATOS.md`, `docs/PROVIDERS.md`, `.github/workflows/`, `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/`, `.agents/`.

## Technical decisions

### 1. API shape: `POST /chat` with an optional `session_id`

```text
POST /chat   {"question": "...", "session_id": "optional"}
→ 200        {"session_id", "answer", "status", "completed", "provider",
              "sources": [{document_id, title, section, chunk_index, text, score}],
              "tool_calls": [{name, arguments}]}
GET /health  → 200 {"status": "ok", "providers": ["gemini", "nvidia_nim"]}
```

- `question`: stripped, 1 to `MAX_QUESTION_CHARS` (2,000) characters, a named constant in `api/app.py`. Blank or too long → 422 (FastAPI's validation).
- `session_id`: optional. If missing, the server creates one (`uuid4().hex`) and returns it; the client sends it back to continue the chat. It is the `thread_id` of the agent's existing checkpointer, so **memory needs no new code**. Constrained to `^[A-Za-z0-9_-]{1,64}$` so arbitrary strings never become memory keys.
- `ChatResponse` is an **explicit public model built from `AgentAnswer`**, not `AgentAnswer` itself. It leaves out `attempts` (provider error messages can include internal details) and the raw tool `output` (large JSON already summarized in the answer). `answer` keeps the sources appended by code, and `sources` gives them structured.
- **A failed turn is still HTTP 200.** `status="providers_failed"` / `"incomplete"` with `completed=false` and the agent's own "No pude completar la respuesta". The turn ran, its text is meaningful and it is stored in the session. An unexpected exception is FastAPI's default 500 (no traceback to the client) and is logged.
- **Endpoints are plain `def`, not `async def`.** `CopilotAgent.ask` is synchronous (LangGraph `invoke`, blocking SDK calls); FastAPI runs `def` endpoints in its thread pool, so one slow LLM call does not block the server.

Discarded:
- **Return `AgentAnswer` as the response model** (DRY): couples the public contract to an internal model and exposes provider error messages and raw tool outputs.
- **503 for `providers_failed`**: more "REST-like", but the body is still a valid answer stored in memory; clients would have to treat a 503 as success-with-content. The `status` field is explicit.
- **Server-side sessions with cookies, `/sessions` endpoints, streaming (SSE), auth, CORS, rate limiting:** YAGNI for a portfolio demo with one local client. Listed in "Out of scope".
- **`GET /health`:** it is not in the spec's `api/: POST /chat`. I keep it because the Docker `HEALTHCHECK` needs something cheap to call that does not spend LLM quota, and the startup takes ~20–30 s. If the reviewer considers it scope creep, the `HEALTHCHECK` goes too.

### 2. The agent is built once, at startup, through a FastAPI lifespan with an injected factory

`create_app(agent_factory: Callable[[], CopilotAgent]) -> FastAPI` builds the agent inside the `lifespan` and keeps it in `app.state`; the endpoints receive it with a `Depends`. `api/main.py` passes `lambda: build_agent(Settings())`.

- **Same startup rule as the MCP server (phase 5, decision 6):** a missing key, dataset, model or index fails at startup with the project's message naming the command to run. The server never accepts requests in a half-built state.
- Tests pass a factory that returns a `CopilotAgent` over fake chat models (`tests/fakes.build_test_agent`). This is the dependency inversion of the spec: the API depends on `CopilotAgent`, `wiring` picks the concrete pieces.
- Run with `uvicorn --factory autoprice_copilot.api.main:build_app`. Host and port are uvicorn CLI flags, not new `Settings` fields (KISS, no new environment variables).
- **One worker.** Memory is the agent's in-process `InMemorySaver`: it is not shared across workers and is lost on restart. Documented as a limitation; a persistent checkpointer is out of scope.

Discarded:
- **A module-level `app = FastAPI()` that calls `wiring` on import:** importing the module would load PyTorch, the data and the index, and tests could not inject a fake agent.
- **Building the agent per request:** ~20 s per request and the memory would be lost between turns.

### 3. Streamlit builds the agent in its own process, it does not call the API

`app/streamlit_app.py` calls `wiring.build_agent(Settings())` inside an `@st.cache_resource` function (one agent per process, shared by all browser tabs; each tab has its own `session_id` in `st.session_state`, so memories do not mix). It renders `st.chat_message` history, a "Nueva conversación" button (new `session_id`) and, per answer, a small "Detalles" expander with provider, status and the tool calls with their arguments. UI strings are in Spanish (the product is for the Mexican market); code and comments in English.

- This follows the spec's diagram and dependency table: `app/` is an entry point at the same level as `api/`, may import `agent`, `wiring`, `config`, and does not depend on `api/`.
- Startup errors are **not caught**: Streamlit shows the exception with its message, which already names the command to run. Catching them would mean importing the adapters' exception classes into `app/` (forbidden by the dependency rules) or adding a shared base exception to every adapter (changes outside the phase).

Discarded:
- **Streamlit as an HTTP client of the API:** two processes to start, a second container or `docker compose` (the spec asks for one `Dockerfile`), an HTTP client and its error handling. More moving parts for the same demo.
- **Provider picker in the sidebar:** YAGNI; `DEFAULT_PROVIDER` + fallback is what the evaluation decided. The sidebar only shows the providers in order.

### 4. Docker: one image, data and index built at `docker build` time

```text
FROM python:3.12-slim            (the version in .python-version; CI also tests 3.11)
COPY --from=ghcr.io/astral-sh/uv:<pinned version> /uv /bin/uv
COPY pyproject.toml uv.lock README.md  → uv sync --locked --no-dev --no-install-project   (cached layer)
COPY src/ scripts/ data_docs/ app/ .streamlit/  → uv sync --locked --no-dev
RUN download_data.py && train_price_model.py && build_index.py   (HF_HOME inside the image)
ENV HF_HUB_OFFLINE=1  PATH=/app/.venv/bin:$PATH
USER non-root
EXPOSE 8000 8501
HEALTHCHECK  python -c "urllib.request.urlopen('http://localhost:8000/health')"  (start period ~90 s)
CMD uvicorn --factory autoprice_copilot.api.main:build_app --host 0.0.0.0 --port 8000
```

Use:

```bash
docker build -t autoprice-copilot .
docker run --rm -p 8000:8000 --env-file .env autoprice-copilot                       # API
docker run --rm -p 8501:8501 --env-file .env autoprice-copilot \
  streamlit run app/streamlit_app.py --server.address 0.0.0.0                         # demo
```

- **Why bake the data in:** `docker build` + `docker run` is a complete demo for someone who clones the repo, with no `uv` on the host. The data still never enters git (constraint 2): it is downloaded by `scripts/download_data.py` during the build. The dataset's `apache-2.0` license allows redistribution; the image is not published anywhere in this phase anyway.
- **Keys only at run time** (`--env-file .env`), never `ENV`/`ARG` with secrets. `.dockerignore` keeps `.env` out of the build context, and a test locks that.
- `HF_HUB_OFFLINE=1` at run time: the embedding model is already in the image, so the container never reaches the Hugging Face Hub after the build.
- The torch CPU index from `pyproject.toml` applies inside the Linux image too (no CUDA wheels).

Discarded:
- **Mount `./data` and the Hugging Face cache as volumes:** smaller image and faster build, but the host must have `uv`, run three scripts first and know the HF cache path on each OS. It defeats the point of the image.
- **Entrypoint script that downloads/trains on first start:** slow first run, needs internet at run time, more shell code.
- **`docker compose` with two services:** the spec asks for one `Dockerfile`; one image with two commands is enough.
- **Multi-stage build:** the runtime needs the full venv (torch, chromadb) anyway; the saving would be only `uv` itself (~40 MB). KISS.

### 5. No Docker build in CI

The image build downloads the dataset and the ~470 MB embedding model from Hugging Face and installs ~1.5 GB of dependencies: several minutes and network on every push, for a check that no test needs. The `Dockerfile` is verified locally (build, run, `/health`, one live `/chat` per provider, image size, `.env` absent from the image) and the outputs are pasted in `04-implementacion.md`. The `.dockerignore` guard is a normal test that runs in CI. Risk: the `Dockerfile` can rot unnoticed after this phase (see Risks).

### 6. Dependencies

- Runtime: `fastapi`, `uvicorn` (plain, not `uvicorn[standard]`: no need for `uvloop`/`httptools` in a demo), `streamlit`. `uvicorn` and `starlette` are already installed transitively (by `chromadb` and `mcp`); they are declared explicitly because the project now uses them directly.
- Dev: `httpx` explicit (FastAPI's `TestClient` needs it; today it is only transitive through the provider SDKs).
- Exact versions, the size added to `.venv` and the final image size go in `04-implementacion.md`.
- **Optional extras for the five mock-only SDKs: not done** unless the image size turns out to be a real problem (the coordinator decides with the measured number). Making `openai`, `anthropic`, `bedrock`, `vertex` and `azure_foundry` optional would change `pyproject.toml`, the lazy imports and the phase 6 tests: a lot of change for a demo image.

### 7. `import-linter` contracts

New contracts in `pyproject.toml`, following the phase 5 pattern for `mcp_server`:

1. **`api` is an entry layer:** no `data`, `pricing`, `rag`, `providers`, `evals` (direct imports; `allow_indirect_imports = true`).
2. **`api.app` does not import `wiring`** (strict), so `create_app` stays testable with doubles; only `api.main` composes.
3. **`api` and `mcp_server` are independent** (`independence` contract): the "entry points do not import each other" rule.
4. **Nothing else in the package imports `api`.**
5. **`fastapi` is imported directly only by `api`.**
6. The existing "nothing else imports `mcp_server`" and "nothing else imports `evals`" contracts get `autoprice_copilot.api` added to their sources.

**`app/streamlit_app.py` is outside the package**, so `import-linter` (with `root_package = "autoprice_copilot"`) cannot see it. I will make `app` a second root package (`app/__init__.py`, `root_packages = ["autoprice_copilot", "app"]`) and add two contracts: "`app` does not import `api`, `mcp_server`, `data`, `pricing`, `rag`, `providers`, `evals`" and "`streamlit` is imported directly only by `app`". If `lint-imports` cannot load `app` as a package from the repo root, the fallback is a ~15-line test in `tests/test_streamlit_app.py` that parses the script's imports with `ast` and checks them against the same allowed list. Which one was used is reported in `04-implementacion.md`. Each new contract is broken on purpose once and the `lint-imports` output is pasted.

### 8. Issue #7: mitigate with `MCP_TIMEOUT`, do not change the startup

- **Test live:** run Claude Code with `MCP_TIMEOUT=60000` (milliseconds) and the `claude mcp add` configuration from the README, 6 one-shot runs (`claude -p`, the same questions as phase 5), and record from Claude Code's MCP log whether each run connected and how long it took. Paste the evidence in `04-implementacion.md`.
- **Document** in both READMEs (MCP section) how to start Claude Code with `MCP_TIMEOUT` on bash and on PowerShell, only after the live test confirms it works. If it does not work, document what happened and leave #7 open.
- **Lazy loading is not done** (question 1). It contradicts phase 5 decision 6 (fail at startup when data or index are missing), and it would mean a lazy `Toolbox` proxy or deferred imports in `mcp_server/` or `wiring.py`, outside this phase's "delivery" scope. The 30 s limit is a client setting, and the client has a documented knob for it.

Discarded: **announce the tools first and load in a background thread** (concurrency inside the MCP server, and tool calls that arrive before the load finishes must wait or fail: new failure modes to test), and **import `sentence_transformers` lazily inside `rag/embeddings.py`** (saves ~10 s but moves the cost to the first `search_docs` call, which then may hit the client's per-call timeout instead).

### 9. Demo GIF: scripted capture of the live Streamlit demo

- **What it shows** (~20–30 s, under 5 MB, `docs/assets/demo.gif`): one price question, one comparison question, one document question with its sources, and one "no sé" question, answered live by Gemini (free tier, zero cost) in the Streamlit app.
- **How (proposal, question 3):** a throw-away script in the developer's scratch directory, run with `uv run --with playwright` (not added to `pyproject.toml`), drives the local Streamlit app in headless Chromium, takes screenshots at each step and stitches them with Pillow (already installed as a Streamlit dependency) into a GIF. The script is pasted in `04-implementacion.md` so it can be reproduced. Playwright's Chromium (~150 MB) is installed in the user's cache, outside the repo.
- Discarded: **adding Playwright as a dev dependency and a `scripts/record_demo.py`** (YAGNI: the GIF is made once); **a hand-recorded GIF by the user** (works, but the phase could not be completed by the developer; kept as the fallback if the coordinator prefers it).

### 10. Final README

Both `README.md` and `README.es.md` (same content, each in its language):

- Remove the "Work in progress" banner; rewrite "What exists today" as "What it does".
- **Mermaid diagrams** (GitHub renders them): (a) the architecture, entry points → `tools/` → ports → adapters, as in the spec; (b) the LangGraph agent graph, generated once from `build_agent_graph(...).get_graph().draw_mermaid()` so it shows the real nodes and edges, not a drawing from memory.
- **Quickstart with Docker** first, then the existing `uv` setup.
- **API** section with `curl` examples (and PowerShell `Invoke-RestMethod`), the request/response shape and the `/docs` (OpenAPI) link; **Streamlit** section.
- **"Tested live vs. with mocks"** table: the existing rows plus FastAPI (automated `TestClient` tests + live `curl` against the container), Streamlit (`AppTest` + live demo/GIF) and Docker (built and run locally, not in CI).
- **Evaluation results**: the existing summary table and decision stay (no new evaluation).
- **Demo GIF** at the top.
- Known issues: #6 (open), #7 (with the `MCP_TIMEOUT` mitigation, or still open), memory lost on restart, single worker.

### 11. Branch, commits and PR

Branch `fase-7-delivery` from `main`. Conventional Commits, small: `docs: phase 7 plan, review and decision` → `feat(api): ...` → `test(api): ...` → `feat(app): streamlit demo` → `build: dockerfile` → `docs(readme): ...` → `docs: phase 7 implementation report and explanation`. One PR to `main` with `Fixes #7` only if decision 8 is accepted as the fix.

### Rules of "Architecture and design principles" that this plan strains

- **YAGNI vs `GET /health`:** not in the spec; kept only because the Docker `HEALTHCHECK` needs it (decision 1).
- **Dependency rules vs `app/` outside the package:** the spec puts `app/streamlit_app.py` outside `src/`, where `import-linter` does not look by default. Decision 7 makes it checkable instead of leaving the rule unverified.
- **"Configuration over code" vs `MAX_QUESTION_CHARS`, host and port:** a named constant and uvicorn/Streamlit CLI flags instead of new `Settings` fields. Nobody needs to change them per environment today (KISS).

## Test plan

All tests run without internet or keys (constraint 4): no real LLM, no data download, no embedding model, no Docker. The doubles are the existing ones in `tests/fakes.py` (`FakeToolCallingModel`, `build_test_agent`, `FakePriceModel`, `FakeRetriever`, the real LangChain tools over a `Toolbox` of fakes), placed on the ports, as in the agent tests.

### `tests/test_api.py` (`fastapi.testclient.TestClient`, used as a context manager so the lifespan runs)

- `test_chat_returns_answer_sources_and_a_new_session_id`: a fake model calls `search_docs`, then answers; the response has the answer with sources appended, structured `sources`, `status="answered"`, `completed=true`, the provider name and a generated `session_id`.
- `test_chat_with_the_same_session_id_continues_the_conversation`: two requests with the returned `session_id`; the fake model's second call receives the first turn's messages.
- `test_chat_with_a_new_session_id_does_not_see_other_sessions`.
- `test_chat_rejects_blank_or_too_long_questions` (parametrized: `""`, `"   "`, `MAX_QUESTION_CHARS + 1`) → 422, the agent is never called.
- `test_chat_rejects_malformed_session_ids` (spaces, 65 characters, `../x`) → 422.
- `test_chat_reports_failed_providers_as_an_incomplete_answer`: a fake model that always raises a fatal error → 200, `status="providers_failed"`, `completed=false`, no `sources`.
- `test_chat_response_hides_provider_errors_and_raw_tool_outputs`: the provider's error message and the tool's raw JSON are not anywhere in the response body.
- `test_tool_calls_list_names_and_arguments`.
- `test_agent_is_built_once_at_startup`: the factory is called once for several requests.
- `test_startup_error_stops_the_app`: a factory that raises → entering `TestClient` raises the same error with its message.
- `test_health_lists_the_providers_without_calling_the_llm`: the fake model records zero calls.
- `test_openapi_documents_the_chat_endpoint`: `/openapi.json` has `/chat` with the request and response schemas.

### `tests/test_api_main.py`

- `test_build_app_builds_the_agent_from_settings`: `build_agent` monkeypatched to record the `Settings` it gets and return a fake agent; environment cleaned with the existing `SETTINGS_ENV_VARS` list so the shell cannot leak in.

### `tests/test_streamlit_app.py` (`streamlit.testing.v1.AppTest`, no browser, no server)

- A fixture monkeypatches `autoprice_copilot.wiring.build_agent` to return a fake agent and clears `st.cache_resource` between tests.
- `test_question_shows_the_answer_and_its_details`: `chat_input` → the chat shows the answer and the "Detalles" expander lists the tool called.
- `test_follow_up_question_uses_the_same_session`: two inputs; the fake model's second call sees the first turn.
- `test_new_conversation_button_starts_a_new_session`.
- `test_startup_error_is_shown_with_its_message`: `build_agent` raises a `RuntimeError("Run scripts/build_index.py")` → `AppTest.exception` contains that message.
- If decision 7's fallback is used: `test_streamlit_app_imports_only_allowed_modules` (AST).

### `tests/test_dockerignore.py`

- `test_dockerignore_keeps_secrets_and_data_out_of_the_image`: `.env`, `.env.*` and `data/` are excluded patterns.

### Manual / live checks (outputs pasted in `04-implementacion.md`)

- `docker build` (time and final image size), `docker run` of the API: `/health`, one `/chat` answered by Gemini and one with `DEFAULT_PROVIDER=nvidia_nim`, a follow-up with the same `session_id`; `docker run ... ls -a /app` shows no `.env`.
- `docker run` of Streamlit: the page opens and answers one question.
- `uvicorn` locally (outside Docker) with the same `curl` calls.
- `MCP_TIMEOUT` live test with Claude Code (decision 8).
- The demo GIF (decision 9).
- `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports`. The agent, tool, provider, MCP and eval tests are **not changed**; the report says so explicitly.

## Risks and open questions

### Risks

1. **Image size.** Torch CPU (~0.8 GB), the seven provider SDKs, chromadb, streamlit and the embedding model (~470 MB) may give a 3–4 GB image. It works, but it is heavy. Measured and reported; decision 6 explains why extras are not done by default.
2. **Build depends on Hugging Face.** If the dataset or the model is unavailable when building, `docker build` fails. The error comes from the scripts with a clear message; nothing to mitigate in code.
3. **The `Dockerfile` is not built in CI** (decision 5), so a later change to the scripts or dependencies could break it unnoticed. There are no later phases in the spec, so the risk is small; a CI job can be added later.
4. **`AppTest` and monkeypatching.** `AppTest` runs the script in the test process, so patching `autoprice_copilot.wiring.build_agent` should be seen by the script's `from ... import`. If the installed Streamlit version behaves differently, the fallback is to read the agent factory from a small function in the script that the test can patch; reported if needed.
5. **Concurrency in the API.** FastAPI's thread pool can run two requests of the **same** `session_id` at the same time; with `InMemorySaver` their turns could interleave. Acceptable for a single-user demo; documented, not fixed (a lock per session is YAGNI here).
6. **Free-tier limits during the live checks and the GIF.** Gemini's free tier has 15 RPM; the live checks use pauses, and if a 429 appears the fallback (NVIDIA NIM) answers, which is also real behavior worth showing.
7. **`MCP_TIMEOUT` behavior** depends on the installed Claude Code version; if it is ignored, #7 stays open with the evidence.
8. **Windows host.** Docker Desktop 29.8.1 is available locally (checked). Line endings in the `Dockerfile` and scripts copied into a Linux image must stay LF; checked during the build.

### Questions for the coordinator

1. **#7:** is the `MCP_TIMEOUT` mitigation (tested live and documented) enough to close the issue in this phase, keeping phase 5's "fail at startup" decision? Or should lazy loading be done here (a change to `mcp_server/` and possibly `wiring.py`, with its own design)? My proposal: mitigation only.
2. **#6:** it stays open and visible in the final README as a known issue, because it is a tool bug and its fix needs a new live evaluation. Should it instead be fixed in a separate small PR before or after this phase? My proposal: leave it out of phase 7.
3. **Demo GIF:** scripted capture with Playwright run from scratch (decision 9), or recorded by the user? My proposal: scripted, with the user's recording as fallback.
4. **`GET /health`:** keep it for the Docker `HEALTHCHECK` (decision 1), or drop both?

## Out of scope

- Fixing #6, re-running `scripts/run_evals.py`, changing `docs/EVALS.md` (including translating its generated block) or `DEFAULT_PROVIDER` / `FALLBACK_PROVIDER`.
- Lazy loading in the MCP server (unless question 1 is answered otherwise).
- Changes to `tools/`, `agent/`, `providers/`, `pricing/`, `rag/`, `data/`, `mcp_server/`, `wiring.py`, `config.py` or the system prompt.
- Authentication, CORS, rate limiting, streaming responses (SSE/WebSocket), a persistent or shared checkpointer, several uvicorn workers, `/sessions` or history endpoints.
- `docker compose`, publishing the image to a registry, a Docker build in CI, cloud deployment.
- Optional extras for the provider SDKs (unless the measured image size makes the coordinator ask for them).
- A provider picker in the UI, chat export, styling beyond Streamlit's defaults.
- Editing `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` or `.agents/`.
