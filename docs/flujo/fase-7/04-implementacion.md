# Phase 7 — Implementation report: FastAPI, Streamlit, Docker and the final README

> Author: developer (Claude Code). Branch: `fase-7-delivery`. Dates: 2026-11-26/27.
> Applies `01-plan.md` with the changes of `03-decision.md` (APPROVED WITH CHANGES). Local paths written as `<path-to-repo>`.

## 1. What was done

| Area | Files | Summary |
|---|---|---|
| API | `src/autoprice_copilot/api/{__init__,app,main}.py` | `create_app(agent_factory)`: `POST /chat` and `GET /health`, agent built once in the lifespan, explicit `ChatRequest` / `ChatResponse` / `ToolCallSummary` / `HealthResponse`. `api/main.py::build_app()` is the only API module that imports `wiring` (`uvicorn --factory`). |
| Demo | `app/__init__.py`, `app/streamlit_app.py`, `.streamlit/config.toml` | Spanish chat; agent in `st.cache_resource`, one `session_id` per tab in `st.session_state`, "Nueva conversación", "Detalles" expander (provider, status, tool name + arguments). No telemetry, headless. |
| Docker | `Dockerfile`, `.dockerignore`, `.gitattributes` | One image: API by default, Streamlit on demand; data, baseline and index built inside as a non-root user; keys only at run time. |
| Contracts | `pyproject.toml` | `app` as second root package; `api` and `app` in the 13 library-confinement contracts; 8 new contracts. 26 → 34 contracts. |
| Dependencies | `pyproject.toml`, `uv.lock` | `fastapi`, `uvicorn`, `streamlit` (runtime), `httpx` (dev). |
| Tests | `tests/test_api.py`, `tests/test_api_main.py`, `tests/test_streamlit_app.py`, `tests/test_dockerignore.py` | 28 new tests (475 → 503). |
| Docs | `README.md`, `README.es.md`, `docs/assets/demo.gif`, `docs/explicaciones/fase-7.md`, this file | Final READMEs with two Mermaid diagrams, Docker quickstart, API/Streamlit usage, `MCP_TIMEOUT` (tested live), extended "tested live vs. mocks" table and known issues. |

**Not modified** (instruction 8 and "Out of scope"): `tools/`, `agent/`, `providers/`, `pricing/`, `rag/`, `data/`, `mcp_server/`, `evals/`, `wiring.py`, `config.py`, `schema.py`, `.env.example`, `docs/EVALS.md`, `docs/DATOS.md`, `docs/PROVIDERS.md`, CI. `git diff --name-status main -- <those paths>` prints nothing. **No existing test was modified**: `git diff --stat main -- tests/` lists only the four new files.

### How each instruction of `03-decision.md` was applied

| # | Instruction | Done |
|---|---|---|
| 1 | Branch from `main`, 01–03 as first commit | `fase-7-delivery` from `c3c0939` (main had moved from `0c25b06` by PR #11, a one-line spec change); first commit `docs: phase 7 plan, review and decision` |
| 2 | API contract | As decision 1. `ChatResponse` has no `attempts`, `output`, `raw_arguments` or `parse_error`; `ToolCallSummary.name: str \| None`, `arguments: dict[str, Any] \| None` (R1) |
| 3 | Composition | `create_app` does not import `wiring` (contract); `build_app` composes; lifespan builds once; factory error stops startup; `logging` only |
| 4 | `import-linter` (B1) | `root_packages = ["autoprice_copilot", "app"]` worked directly (no AST fallback). See section 4.3 |
| 5 | Streamlit | Expander handles `provider=None`, `name=None`, `arguments=None`; shows only provider, status, tool name + arguments |
| 6 | Dockerfile (B2, R2, R4) | All points: user with home, `HF_HOME` / `HF_DATASETS_CACHE`, ownership of `/app/data` and `/app/.cache` only, `USER` before the scripts, scripts run with the venv's `python`, raw dataset cache removed in the same `RUN`, `HF_HUB_OFFLINE=1` after it, `README.md` in the second `COPY`, `HEALTHCHECK` with `import` and `timeout=5`, no secrets, `uv` pinned (`0.13.9`), LF |
| 7 | `.dockerignore` | `.env`, `.env.*`, `.venv/`, `data/`, `.git/`, caches (+ `.claude/`, `.agents/`, `evals/results/`); `tests/test_dockerignore.py` |
| 8 | Tests | Plan's list + R1, O1 (`no_docs`, 500 without details), R3 (`SETTINGS_ENV_VARS` cleared, `providers_failed` render) |
| 9 | Dependencies | Section 5 |
| 10 | Live checks | Section 6 |
| 11 | #7 | `MCP_TIMEOUT` tested live (section 6.5) and documented; no `Fixes #7` |
| 12 | READMEs | Both languages; Streamlit `docker run` with `--no-healthcheck`; agent graph from `draw_mermaid()` with the frontmatter, `classDef` and `<p>` tags removed; known issues #6, #7, single worker, in-process memory, concurrent turns of one session. Mermaid rendering is checked on the PR (section 6.7) |
| 13 | GIF | `docs/assets/demo.gif`, **339 KB**, 10 keyframes; script in section 6.6 |
| 14 | Explanation | `docs/explicaciones/fase-7.md`, with all the requested topics |
| 15 | Checks | Section 4 |

## 2. Changes compared to the plan, and why

1. **uv's cache in a BuildKit cache mount** (`RUN --mount=type=cache,target=/root/.cache/uv uv sync ...`). Not in the plan. The first build gave a **6.62 GB** image: the dependency layer was 4.42 GB, but the venv inside it is 2.3 GB; the rest was uv's download cache, copied into the layer. With the cache mount the layer is 2.46 GB and the image **4.15 GB**. It is the pattern uv documents for Docker and adds no file.
2. **`.gitattributes`** (`Dockerfile` and `.dockerignore` with `eol=lf`). Not in the plan's file list. This checkout uses `core.autocrlf=true`, so without it a Windows checkout would give the Dockerfile CRLF line endings; instruction 6 asks for LF.
3. **`ChatRequest` forbids unknown fields** (`extra="forbid"` → 422). A typo like `sesion_id` would otherwise be ignored silently and start a new conversation.
4. **Streamlit re-runs after each answer** (`st.rerun()`), so every turn, including the newest one, is drawn by the same `render_turn` function. The user's question is shown while the agent thinks.
5. **Streamlit escapes `$`** before rendering (`escape_markdown`). Streamlit reads `$...$` as LaTeX, and Gemini writes prices like `$20,000 USD`. A test locks it (the test fails if the escaping is removed; checked by removing it once).
6. **`AppTest` timeout 120 s** instead of 30 s: the first script run imports Streamlit, pandas and altair (18.7 s on the first local run). A cold CI runner could pass 30 s.
7. **`api.main` logs at `WARNING`**, like the MCP server: at `INFO` the provider SDKs log every HTTP request.
8. **Recommended `MCP_TIMEOUT=120000`** in the READMEs, while the 6-run test used `60000`. The slowest run connected in 58.0 s, too close to 60 s. One extra run confirmed that Claude Code takes `120000` (section 6.5).
9. **The `curl` example is marked "bash on Linux, macOS or WSL".** Tested from Git Bash on Windows, the accented question reached the server as non-UTF-8 bytes (`{"detail":"There was an error parsing the body"}`). The same body from a UTF-8 file worked, and the PowerShell example (tested) is the one for Windows.
10. **Line endings of `pyproject.toml`, `uv.lock` and the READMEs.** The repository stores them with CRLF; `uv add` and the editor wrote LF, and the first commit showed both files fully rewritten. The commits store them with CRLF again, so the diff shows only the real changes. The deps commit was amended once **before any push** to fix this; no pushed history was rewritten.
11. **Editing `README.md` invalidates the Docker data layer**, because `uv_build` needs `README.md` in the second `COPY` (R4), before the data `RUN`. A README-only change re-runs the download, training and indexing (~3 min). Accepted: avoiding it would mean running the scripts before installing the project (with `PYTHONPATH`) and switching users twice.

## 3. How to run it (Windows / PowerShell)

From `<path-to-repo>`:

```powershell
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports

# API locally (needs data, baseline and index: see README "Setup without Docker")
uv run --env-file .env uvicorn --factory autoprice_copilot.api.main:build_app --port 8000
$body = @{ question = "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?" } | ConvertTo-Json
$first = Invoke-RestMethod -Method Post -Uri http://localhost:8000/chat -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
$first.answer

# Streamlit locally
uv run --env-file .env streamlit run app/streamlit_app.py

# Docker
docker build -t autoprice-copilot .
docker run --rm -p 8000:8000 --env-file .env autoprice-copilot
docker run --rm -p 8501:8501 --env-file .env --no-healthcheck autoprice-copilot streamlit run app/streamlit_app.py --server.address 0.0.0.0

# MCP with a longer connection timeout
$env:MCP_TIMEOUT = "120000"; claude
```

## 4. Test results

### 4.1 Suite

```text
> uv run ruff check .
All checks passed!
> uv run ruff format --check .
97 files already formatted
> uv run lint-imports
Contracts: 34 kept, 0 broken.
> HF_HUB_OFFLINE=1 uv run pytest
503 passed in 78.09s (0:01:18)
```

### 4.2 New tests (28)

- `tests/test_api.py` (20): answer + sources + new `session_id`; same session continues; new session sees nothing else; blank / whitespace / too long question → 422 (agent never called); 4 malformed session ids → 422; longest valid question and session id → 200; failed providers → 200, `providers_failed`, `completed=false`, `provider=None`; provider error messages and raw tool outputs absent from the body; invalid tool call recovered → `{"name": None, "arguments": None}` listed, no parse error in the body; `no_docs` → `completed=true`, `NO_DOCS_ANSWER`, no sources; unexpected exception → 500 without message or traceback; agent built once; factory error stops startup; `/health` without LLM calls; OpenAPI documents `/chat`.
- `tests/test_api_main.py` (1): `build_app()` builds nothing until startup, then calls `build_agent(Settings())` with the environment (`FALLBACK_PROVIDER=none` set by the test, every other variable cleared).
- `tests/test_streamlit_app.py` (6, `AppTest`): answer + "Detalles" (provider, status, tool, arguments as JSON, `$` escaped); follow-up uses the same session; "Nueva conversación" starts a new session; `providers_failed` renders "ninguno" without the error text; invalid tool call renders "sin nombre" / "Argumentos no válidos" without the parse error; startup error shown with its message. `SETTINGS_ENV_VARS` cleared and `st.cache_resource` emptied before each test.
- `tests/test_dockerignore.py` (1): `.env`, `.env.*` and `data/` excluded, no `!` exceptions.

Doubles are the existing ones (`FakeToolCallingModel`, `build_test_agent`, `FakePriceModel`, `FakeRetriever`) behind the real LangChain tools: no network, Docker or real model.

### 4.3 Contracts broken on purpose

One import appended to a file, `lint-imports --no-cache`, file restored (script in the scratch directory). Every case exited with 1:

| Import added | In | Broken contract(s) |
|---|---|---|
| `autoprice_copilot.rag.base` | `api/app.py` | api is an entry layer: no data, pricing, rag, providers or evals |
| `autoprice_copilot.wiring` | `api/app.py` | the API app module does not import wiring |
| `autoprice_copilot.api` | `tools/toolbox.py` | nothing else in the package imports api; entry points (api, mcp_server, app) are independent of each other |
| `fastapi` | `app/streamlit_app.py` | fastapi is imported directly only by api |
| `streamlit` | `api/app.py` | streamlit is imported directly only by app |
| `autoprice_copilot.api.app` | `app/streamlit_app.py` | entry points (api, mcp_server, app) are independent of each other |
| `autoprice_copilot.pricing.base` | `app/streamlit_app.py` | app is an entry layer: no data, pricing, rag, providers or evals |
| `app.streamlit_app` | `wiring.py` | entry points (...) are independent of each other; nothing in the package imports app |
| `chromadb` (extended contract, from `api`) | `api/app.py` | chromadb is imported directly only by the Chroma adapter |
| `sklearn` (extended contract, from `app`) | `app/streamlit_app.py` | sklearn and joblib are imported directly only by the baseline adapter |
| `autoprice_copilot.mcp_server.server` | `api/main.py` | mcp (the MCP SDK) is imported only by mcp_server; nothing else in the package imports mcp_server; entry points (...) are independent of each other |

Output of the first case, as an example:

```text
'import autoprice_copilot.rag.base' in src/autoprice_copilot/api/app.py: exit=1 ['Contracts: 33 kept, 1 broken.'] broken=['api is an entry layer: no data, pricing, rag, providers or evals BROKEN']
```

## 5. Dependencies and size

| Package | Version | Group |
|---|---|---|
| `fastapi` | 0.165.0 | runtime |
| `uvicorn` | 0.54.0 (was already installed through `chromadb`) | runtime |
| `streamlit` | 1.67.0 (brings `altair` 6.3.0, `pydeck` 0.9.3, `pillow` 13.0.0, `watchdog` 7.1.1, `itsdangerous` 2.2.0) | runtime |
| `httpx` | 0.28.1 (was already installed through the SDKs) | dev |

- `.venv`: 1,510 MB → 1,617 MB (+107 MB).
- Docker image: **4.15 GB** (`docker image inspect`): `python:3.12-slim` base, `uv` 43 MB, dependencies 2.46 GB (torch CPU 809 MB, `2.15.0+cpu`, no CUDA), data + baseline + index + embedding model 496 MB, code < 1 MB. Optional SDK extras were not done, as instruction 9 says.
- Build time on this Windows laptop with Docker Desktop, first build: **1,243 s (~21 min)**, of which ~5 min installing dependencies, ~2–3 min data/training/index and ~13 min exporting the layers (that first image still had the uv cache inside). The second build (cache mount) was stopped by Claude Code during the export because the machine ran low on memory; after the user freed memory, the third build reused every layer and finished in 17 s.

## 6. Live checks

Pauses between calls (Gemini free tier, 15 RPM). Questions in Spanish. Keys only from `.env`, never printed.

### 6.1 API with `uvicorn`, outside Docker (Gemini default, NVIDIA NIM fallback)

`/health` answered after 171 s; the Docker build was running at the same time (CPU and memory contention), so this time is not representative (see 6.2).

```text
GET /health -> {"status":"ok","providers":["gemini","nvidia_nim"]}
Q: ¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?
  HTTP 200 in 4.3s | status=answered completed=True provider=gemini session=56cb5810...
  tools: ['estimate_price({"transmission": "automatic", "year": 2018, "make": "Toyota", "fuel_type": null, "model": "Camry", "mileage_km": 80000})']
Q: ¿Y si tuviera 120,000 km?
  HTTP 200 in 3.9s | status=answered completed=True provider=gemini session=56cb5810...
  tools: ['estimate_price({"transmission": "automatic", "make": "Toyota", "model": "Camry", "year": 2018, "mileage_km": 120000})']
Q: ¿Qué debo revisar en el REPUVE antes de comprar un auto usado?
  HTTP 200 in 30.7s | status=answered completed=True provider=gemini session=24c3f0df...
  sources: ['repuve-consulta', 'repuve-consulta', 'inspeccion-exterior-interior', 'inspeccion-exterior-interior']
Q: ¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?
  HTTP 200 in 3.0s | status=no_docs completed=True provider=gemini session=6015675b...
  answer: No encontré información sobre eso en mis documentos, así que prefiero no adivinar.
```

The follow-up kept the session and changed only `mileage_km`: the memory works through the API.

### 6.2 API container, Gemini

```text
health answered after 60s
autoprice-api  Up About a minute (healthy)
GET /health -> {"status":"ok","providers":["gemini","nvidia_nim"]}
Q: ¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?
  HTTP 200 in 1.9s | status=answered completed=True provider=gemini session=401c0e9a...
Q: ¿Y si tuviera 120,000 km?
  HTTP 200 in 1.7s | status=answered completed=True provider=gemini session=401c0e9a...
  answer: Si el kilometraje aumenta a 120,000 km, el valor estimado ... es de **27,620.79 USD** ...
Q: ¿Qué debo revisar en el REPUVE antes de comprar un auto usado?
  HTTP 200 in 1.6s | status=answered completed=True provider=gemini session=f9bc30f4...
  sources: ['repuve-consulta', 'tipos-de-combustible', 'inspeccion-exterior-interior', 'prueba-de-manejo']
Q: ¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?
  HTTP 200 in 0.8s | status=no_docs completed=True provider=gemini session=3af5a17a...
```

A second start of the same image answered `/health` after 34 s. Observation: the REPUVE sources differ from the local run (6.1). The image builds its own index from the same 27 documents, and the four fragments above the threshold are not the same. Both answers cited `repuve-consulta` first. This is not investigated further here (RAG is out of scope); it is a reminder that the index built inside the image is a new artifact.

### 6.3 API container, NVIDIA NIM as default (`-e DEFAULT_PROVIDER=nvidia_nim -e FALLBACK_PROVIDER=gemini`)

```text
GET /health -> {"status":"ok","providers":["nvidia_nim","gemini"]}
Q: ¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?
  HTTP 200 in 2.0s | status=answered completed=True provider=nvidia_nim session=f9fecc1b...
Q: ¿Y si tuviera 120,000 km?
  HTTP 200 in 1.7s | status=answered completed=True provider=nvidia_nim session=f9fecc1b...
  answer: Con 120,000 km el precio estimado baja a **27,621 USD** (rango: 16,320 USD – 46,492 USD). ...
```

`-e` wins over `--env-file` (the providers order in `/health` shows it).

### 6.4 Image contents, Streamlit container, README examples

```text
> docker run --rm --entrypoint sh autoprice-copilot -c 'whoami; ls -a /app; ls /app/data; test -e /app/.env && echo ".env PRESENT" || echo "no .env in image"'
appuser
.  ..  .cache  .streamlit  .venv  README.md  app  data  data_docs  pyproject.toml  scripts  src  uv.lock
chroma  listings  models
no .env in image
```

- Streamlit container (`--no-healthcheck`): `/_stcore/health` OK, `docker ps` shows `Up` with no health state, and it answered the four GIF questions (6.6). No error in its log.
- README PowerShell example against the container: `answered gemini estimate_price Camry`, then `answered same_session=True mileage=120000`.
- README `curl` example: works with a UTF-8 body; from Git Bash on Windows the inline accents are not sent as UTF-8 (change 9).
- A blank question to the container: `422`.

### 6.5 Issue #7: `MCP_TIMEOUT` with Claude Code (live)

Method as in phase 5: from a scratch folder outside the repo, a temporary `--mcp-config` (`uv --directory <path-to-repo> run python -m autoprice_copilot.mcp_server`, `HF_HUB_OFFLINE=1`), `--strict-mcp-config`, `--tools ""`, `--allowedTools` limited to the three `mcp__autoprice__*` tools, `--output-format stream-json --verbose`, one run per question. `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` are not set (checked without printing values); every `init` event says `apiKeySource: "none"` (subscription).

`MCP_TIMEOUT=60000`, the 5 phase-5 questions plus a repetition of the comparison question that failed twice in phase 5. Claude Code's MCP log (`mcp-logs-autoprice`, one file per run):

| Run | Question | MCP log | Tools used | Result |
|---|---|---|---|---|
| 1 | Camry 2018 price | `Starting connection with timeout of 60000ms` · `Successfully connected (transport: stdio) in 58037ms` | `estimate_price`, `search_similar_listings` | 30,136 USD, USD only |
| 2 | Civic 2019 similar | `... timeout of 60000ms` · `connected ... in 37028ms` | `search_similar_listings` | 15 listings, median 27,500 USD |
| 3 | REPUVE | `... timeout of 60000ms` · `connected ... in 50290ms` | `search_docs` | Cited *Consulta en el REPUVE* (`repuve-consulta`), section "Qué revisar en el resultado" and the introduction |
| 4 | Countach horsepower | `... timeout of 60000ms` · `connected ... in 39579ms` | `search_docs` | "No encontré la potencia ... no puedo darte esa cifra" |
| 5 | CX-5 in pesos | `... timeout of 60000ms` · `connected ... in 21764ms` | `estimate_price`, `search_similar_listings` | "No puedo darte el precio en pesos", 31,124 USD |
| 6 | Civic 2019 similar (repeat) | `... timeout of 60000ms` · `connected ... in 24288ms` | `search_similar_listings` | 15 listings, median 27,500 USD |
| 7 | Camry 2018 price, `MCP_TIMEOUT=120000` | `Starting connection with timeout of 120000ms` · `connected ... in 26583ms` | `estimate_price`, `search_similar_listings` | — |

- **6 of 6 connected** with `60000`. **4 of the 6 took longer than 30 s** (58.0, 37.0, 50.3, 39.6 s), so they would have failed with the default limit. Startup was slower than in phase 5 (23.9–27.1 s), most likely because Docker Desktop's VM was holding memory and the machine had just been short of memory (Claude Code stopped a build for that reason).
- The variable works and is documented in both READMEs (bash and PowerShell) with `120000`, because 58 s was too close to 60 s.
- **#7 stays open** (answer 1 of `03-decision.md`): the startup itself did not change. The PR links it under "Known issues", without `Fixes`.
- Claude Code estimated ~0.03–0.04 USD per run as usage inside the subscription, not a charge.

### 6.6 Demo GIF

`docs/assets/demo.gif`: 339,212 bytes, 760×547, 10 keyframes. Recorded from the **Streamlit container** with Gemini live. It shows a price question with "Detalles" open, a comparison, a document question with its sources and the "no sé" of the Countach. It contains no key, no local path and no personal data (checked on a contact sheet of all frames). The first recording had a bug in the wait condition: the "answer" frames showed "Pensando..." and the last answer was missing. It was fixed (wait for a new "Detalles" expander, which exists only for finished turns) and recorded again.

Playwright was run with `uv run --with playwright` and Chromium Headless Shell was installed in the user cache (`ms-playwright`). `pyproject.toml` and `uv.lock` did not change. The script (not in the repo):

```python
"""Record docs/assets/demo.gif from a running Streamlit demo (throw-away, not in the repo).

Run: uv run --project <path-to-repo> --with playwright python record_demo.py <url> <out.gif>
Drives the page in headless Chromium, takes a screenshot at each step and stitches the
keyframes with Pillow (palette + optimize) into a small GIF.
"""

import io
import sys
import time

from PIL import Image
from playwright.sync_api import Page, sync_playwright

URL, OUT = sys.argv[1], sys.argv[2]
VIEWPORT = {"width": 1000, "height": 720}
GIF_WIDTH = 760
COLORS = 96
PAUSE_BETWEEN_QUESTIONS_S = 6  # Gemini free tier: 15 requests per minute
QUESTIONS = [
    "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?",
    "Muéstrame autos parecidos a un Honda Civic 2019 manual.",
    "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?",
    "¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?",
]
frames: list[tuple[Image.Image, int]] = []


def snap(page: Page, duration_ms: int) -> None:
    image = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    height = round(image.height * GIF_WIDTH / image.width)
    frames.append((image.resize((GIF_WIDTH, height), Image.LANCZOS), duration_ms))


# Only finished turns have a "Detalles" expander; the assistant avatar shows up with the spinner.
DETAILS = '[data-testid="stExpander"]'


def finished_turns(page: Page) -> int:
    return page.locator(DETAILS).count()


def ask(page: Page, question: str, open_details: bool) -> None:
    before = finished_turns(page)
    box = page.locator('[data-testid="stChatInputTextArea"]')
    box.fill(question)
    snap(page, 1400)
    box.press("Enter")
    page.wait_for_function(
        f"document.querySelectorAll('{DETAILS}').length > {before}", timeout=120_000
    )
    time.sleep(1.5)
    page.mouse.wheel(0, 20_000)
    time.sleep(0.5)
    snap(page, 4200)
    if open_details:
        page.locator(f"{DETAILS} summary").last.click()
        time.sleep(0.8)
        page.mouse.wheel(0, 20_000)
        time.sleep(0.5)
        snap(page, 3200)


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport=VIEWPORT, locale="es-MX")
        page.goto(URL)
        page.wait_for_selector('[data-testid="stChatInputTextArea"]', timeout=300_000)
        time.sleep(1.5)
        snap(page, 1800)
        for number, question in enumerate(QUESTIONS):
            if number:
                time.sleep(PAUSE_BETWEEN_QUESTIONS_S)
            ask(page, question, open_details=number == 0)
        browser.close()
    palette = [image.quantize(colors=COLORS, method=Image.MEDIANCUT) for image, _ in frames]
    palette[0].save(
        OUT,
        save_all=True,
        append_images=palette[1:],
        duration=[duration for _, duration in frames],
        loop=0,
        optimize=True,
    )
    print(f"{len(frames)} frames -> {OUT}")


if __name__ == "__main__":
    main()
```

### 6.7 Mermaid rendering

Each ```` ```mermaid ```` block of both READMEs was rendered with **mermaid.js 11.4.1** in headless Chromium (a throw-away Playwright script in the scratch directory, same setup as the GIF):

```text
README.md diagram 1: OK 23960 chars of SVG
README.md diagram 2: OK 13766 chars of SVG
README.es.md diagram 1: OK 24021 chars of SVG
README.es.md diagram 2: OK 13772 chars of SVG
```

The agent graph is the `draw_mermaid()` output without its YAML frontmatter, `classDef` lines, `:::first` / `:::last` classes and `<p>` tags, so it uses GitHub's default theme in light and dark mode. **Not checked:** GitHub's own rendered view. The repository is private and I have no logged-in browser, so the reviewer or the user should open the PR's "Files changed → README.md → rich diff" once.

## 7. Known issues (linked in the PR, not fixed here)

- **#6** `search_similar_listings` matches CX-5 with CX-30 2.5 listings: open (answer 2 of `03-decision.md`).
- **#7** MCP server startup close to Claude Code's 30 s limit: open, workaround documented and tested (6.5).
- In-process memory (lost on restart, one uvicorn worker, no per-session lock): documented in both READMEs as a limitation.

## 8. Risks and open questions

- **Image size 4.15 GB and ~20 min first build** on this machine. Reported for the record; optional SDK extras stay out of scope (instruction 9).
- **The `Dockerfile` is not built in CI** (decision 5): a later change to the scripts or dependencies could break it without notice.
- **Memory:** the 6.6 GB first image and Docker Desktop's VM left the machine short of memory once. The final image is smaller, but building it still needs several GB of free RAM.

## Round 1 corrections

Applies `06-veredicto.md` (round 1, APPROVED WITH CHANGES), instructions 1–7.

| # | Item | What changed | Evidence |
|---|---|---|---|
| 1 | R1, literal `\n` | `docs/explicaciones/fase-7.md`: the Dockerfile snippet now breaks the line after the `\` continuation, as lines 26–27 of the real `Dockerfile` | `RUN --mount=type=cache,target=/root/.cache/uv \` / `    uv sync --locked --no-dev --no-install-project` |
| 2 | R2, wording and dates | `README.es.md`: "unos un minuto" → "alrededor de un minuto". Both READMEs: the "Tested live" table now says the 7 `MCP_TIMEOUT` runs were on **2026-11-27**, the same date as the MCP section | Date source: the names and `timestamp` fields of Claude Code's `mcp-logs-autoprice` files for those runs, `2026-11-27T06-04-55-693Z.jsonl` to `2026-11-27T06-11-24-620Z.jsonl` (06:04–06:11 UTC, 00:04–00:11 local time, UTC−6). Section 6.5 had no date; it is this one. |
| 3 | Issue for the index divergence | Created **#13** (`bug`): "Chroma index built in the Docker image returns different fragments than the local index", with both source lists, the note that both cited `repuve-consulta` first, and the causes to check (stale local index, CPU numeric differences near 0.85, compare scores with `scripts/check_retrieval.py`). Linked in the PR description under "Known issues" (no `Fixes`) and added in one line to the known issues of both READMEs | https://github.com/Ace-jorge/autoprice-copilot/issues/13 |
| 4 | O2, Mermaid on GitHub | Asked the user to open PR #12 → "Files changed" → `README.md` and `README.es.md` → rich diff, in light and dark themes | See "Mermaid check (user)" below |
| 5 | O1, unknown fields | `tests/test_api.py::test_chat_rejects_unknown_fields`: `{"question": "Hola", "sesion_id": "chat-1"}` → 422 and `model.calls == []` | The test passes; with `extra="forbid"` removed from `ChatRequest` it fails (checked once, file restored) |

`src/` did not change in this round.

### Checks

```text
> uv run ruff check .
All checks passed!
> uv run ruff format --check .
97 files already formatted
> uv run lint-imports
Contracts: 34 kept, 0 broken.
> HF_HUB_OFFLINE=1 uv run pytest
504 passed in 46.16s
```

### Mermaid check (user)

**Confirmed by the user (2026-11-27):** on PR #12 → "Files changed" → rich diff, the four diagrams (architecture and agent graph, in `README.md` and `README.es.md`) render correctly in GitHub's light and dark themes.
