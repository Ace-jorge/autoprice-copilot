# AutoPrice Copilot — Project specification

> Source of truth for the three agents (developer, reviewer and coordinator). Only the user modifies it, except for the "Phases" table, which the coordinator may also change through the scope-change process in "Maintenance track"; the user approves every change by merging its PR.

## Project goal

Build an AI assistant that answers questions about used cars (fair price, comparison with similar cars, technical questions about models), designed for the Mexican market. It must cover, **in a minimal but working and defensible way**, this stack that AI Engineer job openings ask for:

Python · LLMs · Function Calling · RAG · Vector Database · AI Agents / Agentic AI · LangGraph · MCP (Model Context Protocol) · OpenAI · Anthropic Claude · Google Gemini · Amazon Bedrock · Google Vertex AI · Azure AI Foundry · NVIDIA NIM (Nemotron)

"Minimal" means: each technology is really used in a flow that works and has tests. It does not mean adding dead code so that the technology's name appears.

This project is the future **conversational layer of AutoPrice Radar**, a separate ML project for car valuation that does not yet have data or a model. For that reason everything that depends on the data or on the price model must be **interchangeable** (see "Data schema" and "Price model interface").

## Constraints (non-negotiable)

1. **Zero cost.**
   - **Two live LLMs that compete with each other: a model through NVIDIA NIM (today Nemotron) and Google Gemini (free tier).** Until Phase 4 the default provider is `nvidia_nim`. In Phase 4 it is decided which one stays as the default according to the evaluation results (see "Provider comparison").
   - **Model through NVIDIA NIM** (build.nvidia.com, free endpoint, OpenAI-compatible API at `https://integrate.api.nvidia.com/v1`, variable `NVIDIA_API_KEY`). Use `langchain-nvidia-ai-endpoints` (`ChatNVIDIA`) or `ChatOpenAI` with `base_url`. A model with a "Free Endpoint" and tool calling is used. Today (Nov 2026) it is Nemotron, because NVIDIA withdrew the free DeepSeek endpoint. The model ID goes in configuration, never hard-coded.
   - **Google Gemini (free tier)**: check in Google's official documentation which Gemini model with tool calling is in the free tier today and put it in configuration.
   - Embeddings are computed **locally** (`sentence-transformers`, a multilingual model because the questions are in Spanish).
   - The other providers (OpenAI, Anthropic, Bedrock, Vertex AI, Azure AI Foundry) are implemented as configurable adapters and tested with **mocks**.
   - The README states honestly what was tested live and what was not.
2. **Hugging Face data, downloaded by script.**
   - `scripts/download_data.py` downloads with the `datasets` library and transforms into the project's schema. **The data is not committed to git** (`data/` goes in `.gitignore`).
   - Search Hugging Face for the best tabular used-car dataset with these criteria, in order: (a) the license allows its use; (b) it is from Mexico or LatAm, if one exists; (c) it has make, model, year, mileage, transmission and price; (d) it has at least several thousand rows. Candidate if there is nothing better: `vumichien/kagglex-cohort4` (US, prices in USD; **check its license and origin on the dataset card** before using it).
   - If the dataset is not Mexican, **do not convert prices to pesos or invent Mexican cities**. It is used as a proxy with its real currency (`currency = "USD"`), and the README says so clearly: "US data as a proxy; schema ready for Mexican data from AutoPrice Radar".
   - For the RAG, also search Hugging Face for a dataset of car reviews or technical sheets with a compatible license. If there is no suitable one, write about 25 documents of our own in `data_docs/` (these are committed to git) and state in the README that they are self-authored.
   - Record in `docs/DATOS.md`: dataset used, URL, license, number of rows, original columns and how they were mapped to the schema.
3. **No secrets in git.** Keys go in `.env` (in `.gitignore`) and a `.env.example` is included.
4. **Tests run without internet or keys.** The LLM and the data download are mocked, with a mini test dataset in `tests/fixtures/`. The GitHub Actions CI runs them.
5. **One phase at a time.** You do not start a phase without a `03-decision.md` from the coordinator authorizing it.
6. **The project owner must be able to explain it in an interview.** Each phase ends with an explanation in Spanish, for someone who is just learning these topics.

## Data schema (shared with AutoPrice Radar)

`src/autoprice_copilot/schema.py` defines two Pydantic models: the car's features (the price model's input, without price) and the full listing (features + price, for training and for finding similar cars).

**`CarFeatures`**: what is known about a car **without knowing its price**.

| field | type | required | note |
| --- | --- | --- | --- |
| `make` | str | yes | |
| `model` | str | yes | |
| `version` | str | no | |
| `year` | int | yes | |
| `mileage_km` | int | yes | if the source comes in miles, convert and document the conversion |
| `transmission` | str | yes | normalized: `manual` / `automatic` / `other` |
| `fuel_type` | str | no | |
| `city` | str | no | not invented |
| `cosmetic_condition` | str | no | reserved for Radar; may stay empty |

**`CarListing(CarFeatures)`**: a real listing, which **inherits** all the fields of `CarFeatures` and adds:

| field | type | required | note |
| --- | --- | --- | --- |
| `price` | float | yes | > 0 |
| `currency` | str | yes | `"USD"` or `"MXN"`, whichever the source has |
| `source` | str | yes | id of the source dataset |

How each one is used:

- The **dataset** is mapped to `CarListing`: it is used to train the price model and to find similar cars.
- `estimate_price` and `PriceModel` receive **`CarFeatures`**, because they are used precisely when the price is not known.
- A `CarListing` is also a `CarFeatures` (inheritance), so the price of a real listing can be estimated to compare the estimate against the asking price.

The whole app works only with these two models, never with raw dataset columns. Changing the data source = writing a new mapping, nothing else.

## Price model interface (interchangeable)

In `src/autoprice_copilot/pricing/`:

- A `Protocol` called `PriceModel` with the method `estimate(features: CarFeatures) -> PriceEstimate`. `PriceEstimate` includes the estimated price, range (minimum and maximum), currency and `model_name`.
- `BaselinePriceModel`: scikit-learn regression **trained with `CarListing`** from the HF dataset (X = `CarFeatures` fields, y = `price`). It saves metrics (MAE, R²) in `docs/DATOS.md`. The currency of `PriceEstimate` is that of the data it was trained with.
- `AutoPriceRadarModel`: a documented stub that raises `NotImplementedError` with a clear message. It is the point where Radar's real model is plugged in later.
- It is chosen through configuration (`PRICE_MODEL=baseline`). The tools and the agent depend only on the `Protocol`.

## Answer quality (enterprise approach)

- **Mandatory citations in RAG:** every answer that uses documents includes the sources (document and fragment). The retriever returns metadata and the agent shows it.
- **"I don't know" before making things up:** if the retriever finds nothing relevant (configurable similarity threshold) or the tools fail, the agent says so. It does not invent prices or specifications. This is tested with automated tests.
- **Evaluation:** `evals/preguntas.yaml` holds 15 to 20 questions with what is expected: which tool should be used, whether it should cite a source and whether it should answer "I don't know". `scripts/run_evals.py` runs them against the real LLM and generates `docs/EVALS.md` with hits per category. It does not run in CI because it needs keys.

## Provider comparison (NVIDIA NIM vs Gemini)

- `scripts/run_evals.py --providers nvidia_nim,gemini` runs **the same questions, with the same system prompt and the same temperature (0)** against both providers. Each question is repeated 3 times to measure consistency.
- Metrics per provider:
  - % of correct tool chosen
  - % of tool calls with valid arguments (that pass schema validation)
  - % of answers with a citation when one was due
  - % of correct "I don't know" (neither made things up nor refused for no reason)
  - Consistency across the 3 repetitions
  - Latency p50 and p95
  - Rate-limit errors and other API errors
  - Spanish quality (manual review of 5 answers, documented)
- Result in `docs/EVALS.md`: a comparison table, 2 or 3 concrete examples where they differ and a **justified decision** on which one stays as the default (`DEFAULT_PROVIDER` in configuration). The other remains as an automatic fallback if the first one fails or reaches its limit.
- If a provider fails because of a rate limit, the script retries with a wait and records the error. It does not count as an incorrect answer, but it is reported.

## Technical stack

- Python 3.11+, `uv` for dependencies, `ruff` for lint, `pytest` for tests and `import-linter` to verify the dependency rules
- LangChain (chat models and utilities) + **LangGraph** for the agent
- **ChromaDB** locally as the vector database
- `scikit-learn` for the baseline price model
- `datasets` (Hugging Face) to download data
- **MCP**: the official Python SDK (`mcp`, with FastMCP)
- FastAPI for the API and Streamlit for a minimal demo
- Docker (one `Dockerfile`)
- Language: see the "Language" section of `CLAUDE.md`. In short: code, names, comments, commits, PRs, `README.md` and the flow docs are in **English**; `docs/explicaciones/` and `README.es.md` are in **Spanish**.

## Target architecture

```
src/autoprice_copilot/
  schema.py       # CarFeatures and CarListing (schema shared with Radar)
  config.py       # Settings (pydantic-settings) read from environment variables
  wiring.py       # composition root: builds the concrete implementations according to config and injects them
  data/           # HF dataset -> CarListing mappings
  pricing/        # PriceModel (Protocol), BaselinePriceModel, AutoPriceRadarModel (stub)
  providers/      # factory get_chat_model(provider): nvidia_nim (live), gemini (live), openai, anthropic, bedrock, vertex, azure_foundry; DEFAULT_PROVIDER + fallback
  rag/            # ingestion (chunking + local embeddings), retriever over Chroma with metadata for citations
  tools/          # estimate_price, search_similar_listings, search_docs (function calling)
  agent/          # LangGraph graph: choose tool -> run -> answer (with citations or "I don't know"), per-session memory
  mcp_server/     # MCP server that exposes the same tools
  api/            # FastAPI: POST /chat
app/streamlit_app.py
scripts/download_data.py
scripts/run_evals.py
evals/preguntas.yaml
tests/
docs/PROYECTO.md  docs/DATOS.md  docs/EVALS.md
docs/flujo/       # communication between agents
docs/explicaciones/
```

## Architecture and design principles

### Style: layers with ports and adapters ("light hexagonal")

The core (the tools) depends on nothing external. The LLM, the dataset, Chroma and the price model are connected through interfaces (ports) with interchangeable implementations (adapters).

```
 Entry points:  agent/   mcp_server/   api/   app/streamlit_app.py
                   \          |         |          /
                    +---------+----+----+---------+
                                   v
 Core:                          tools/          (a single implementation of each tool)
                                   |  depends only on ports
                 +-----------------+-----------------+
                 v                 v                 v
 Ports:     PriceModel      get_chat_model()    Retriever
 Adapters:  Baseline,       NVIDIA NIM, Gemini,   Chroma
            Radar (stub)    OpenAI, Claude...
```

- **Ports:** `PriceModel` (Protocol in `pricing/`), `Retriever` (Protocol in `rag/`) and the factory `get_chat_model()` (in `providers/`, returns a `BaseChatModel` from `langchain_core`).
- **Adapters:** `BaselinePriceModel`, `AutoPriceRadarModel`, each LLM provider and the Chroma-based retriever.
- **Composition root:** `wiring.py` is the only place that decides which concrete implementation is used (according to `config.py`) and injects it. The tools receive their dependencies as a parameter or in the constructor; they do not create them or import the concrete ones. This is what makes testing with mocks possible.
- **Full Clean Architecture is not used** (entities, use cases, repositories, presenters): at this size they would be empty layers that only pass data along. It violates KISS.

### Dependency rules (mandatory)

| Module | May import from the project | May not import |
| --- | --- | --- |
| `schema.py`, `config.py` | nothing from the project | — |
| `data/`, `pricing/`, `rag/`, `providers/` | `schema`, `config` | each other, or anything from the layers above |
| `tools/` | `schema`, `config` and the **ports** of `pricing/` and `rag/` | concrete adapters, `agent/`, `api/`, `mcp_server/`, `wiring` |
| `agent/` | `tools/`, `providers/`, `schema`, `config` | `api/`, `mcp_server/` |
| `wiring.py` | any module in `src/` | `api/`, `mcp_server/`, `app/` |
| `api/`, `mcp_server/`, `app/` | `agent/`, `tools/`, `wiring`, `schema`, `config` | each other |

External libraries confined to their adapter:

- Provider SDKs (`langchain_nvidia_ai_endpoints`, `langchain_google_genai`, `langchain_openai`, `langchain_anthropic`, `langchain_aws`, `langchain_azure_ai`): only in `providers/`. Vertex AI uses `langchain_google_genai` with `vertexai=True`, because `langchain-google-vertexai` requires an incompatible version of `google-genai` and `ChatVertexAI` is deprecated (decided in phase 6).
- `chromadb` and `sentence_transformers`: only in `rag/`.
- `sklearn`: only in `pricing/`.
- `datasets` (Hugging Face): only in `data/` and `scripts/`.
- Raw dataset columns: only in `data/`.

These rules are **verified automatically** with `import-linter` (contracts in `pyproject.toml`), which runs in CI together with `ruff` and `pytest`.

### Principles

| Principle | How it is applied here |
| --- | --- |
| **KISS** | The simplest solution that meets the phase. No layers, patterns or abstractions that are not used today. If a rule of this section complicates the code, KISS wins and the exception is documented under "Technical decisions" in the plan |
| **DRY** | Each tool is implemented once and used by the agent, MCP and the API. The schema is defined only once in `schema.py`. System prompts live in a single file. But DRY is not forced with premature abstractions: duplicating 3 lines is better than a confusing abstraction |
| **YAGNI** | Nothing "just in case": the Radar stub is not implemented until the model exists; no providers, endpoints or options outside the phase are added |
| **SOLID: S** | One module, one responsibility: `rag/` retrieves, `pricing/` estimates, `providers/` creates models, `tools/` orchestrates, `agent/` decides |
| **SOLID: O** | Adding a provider or a price model = a new adapter, without modifying `tools/` or `agent/` |
| **SOLID: L** | Any implementation of `PriceModel` or `Retriever` must be able to replace another without the tools noticing (same contract, same errors) |
| **SOLID: I** | Small interfaces: `PriceModel` has one method (`estimate`), `Retriever` has one (`search`) |
| **SOLID: D** | The tools depend on the ports, not on the implementations. `wiring.py` injects the concrete ones |
| **Separation of concerns** | Data mapping in `data/`, logic in `tools/`, decisions in `agent/`, delivery in `api/`/`mcp_server/`/`app/` |
| **Configuration over code** | Provider, model IDs, thresholds and paths in `config.py` (from environment variables), never hard-coded |

### Clean code (concrete rules)

- Type hints in all `src/` code. The data models are Pydantic.
- Descriptive names in English. No cryptic abbreviations (`df2`, `tmp`, `x1`).
- Short, single-purpose functions. As a guide, ~30 lines: if it goes beyond that, it probably does two things.
- No magic numbers or strings: named constants or `config.py`.
- Explicit errors: project-specific exceptions (for example, `PriceModelNotAvailableError`), never `except Exception: pass`. When a tool fails, it returns a structured, understandable error to the LLM, not a traceback.
- `logging`, not `print`, in `src/`.
- Comments only to explain the **why**, not the what. Docstrings on public functions and classes.
- Readable tests, with an arrange-act-assert structure and names that describe the behavior (`test_estimate_price_returns_range_in_training_currency`). Mocks go on the ports, not inside the logic.

## Maintenance track (issues and dependency updates)

Work outside the phases does not need a new row in this file: it follows this track, defined once here. Phases are for product features and scope changes; this track is for fixing and updating what already exists. Every constraint of this file still applies.

**Triage.** The coordinator triages every open issue (`/coord-triage`) and every pull request opened by a dependency bot such as Dependabot or Renovate (`/coord-deps`). An item belongs to this track only if all four rules hold:

1. It adds no product feature.
2. It adds no new technology or dependency (upgrading an existing dependency is allowed).
3. It does not change the architecture or the dependency rules.
4. It does not change a contract in this file: the data schema, the `PriceModel` or `Retriever` interfaces, the public API or the constraints.

If any rule fails, the item is labeled `needs-phase` and follows the scope-change process below. Items in this track are labeled `maintenance`.

**Issues.** Work item `issue-N` (N = the GitHub issue number), folder `docs/flujo/issue-N/`, branch `fix/issue-N-<topic>`, one PR whose body has `Fixes #N`. The flow is the same as a phase, but lighter:

- `00-triage.md` (coordinator): track, evidence, priority and whether Antigravity must review the plan.
- `01-plan.md` is short: cause with evidence, fix, regression test, risks and out of scope.
- `02-revision-antigravity.md` only when the triage requires it.
- `03-decision.md`, `04-implementacion.md`, `05-revision-codigo-antigravity.md` and `06-veredicto.md` as in a phase. No file in `docs/explicaciones/` is required; mentor mode still explains the fix.
- A regression test that fails before the fix and passes after it is mandatory.

**Dependency bot PRs.** The bot wrote the change, so there is no plan or implementation. The coordinator reviews the release notes, the version jump, the diff and the CI, and posts a verdict as a PR comment:

- **APPROVED**: security fixes and patch updates with green CI; minor updates with green CI whose release notes do not affect the project.
- **ESCALATED**: every major update, any update that needs code changes, and red CI that is not a flaky test. The coordinator opens an issue for it, which then goes through triage.
- **REJECTED**: an update that adds a new dependency or that the project should not take.

The developer applies the verdict with `/fase-corrige deps-<PR>`: it merges only an APPROVED PR with green CI.

**Scope changes (`needs-phase`).** When the triage says an issue needs a phase:

1. The coordinator writes `docs/flujo/issue-N/00-triage.md` with the rule that fails and a **proposed change** to the "Phases" table.
2. Antigravity reviews it (`/revisa-triage issue-N`) and writes `00b-revision-triage-antigravity.md` with AGREE or DISAGREE. It checks that the issue really cannot be fixed in the maintenance track and that the proposal is the smallest change that solves it.
3. Only with AGREE, the coordinator edits this file (`/coord-fase issue-N`). With DISAGREE, the coordinator revises the triage and asks for a new review, or hands the disagreement to the user; it never edits on its own.
4. The developer opens a PR with only that change (`/spec-pr issue-N`). **The user approves the scope change by merging that PR**; no agent merges it.

The coordinator may only make these edits, and nothing else in this file:

- **Add** a phase at the end of the "Phases" table, in the same style as the other rows, citing the issue (`Fixes #N` in its text).
- **Reorder or renumber pending phases** to change their priority. A phase is pending if it has no folder in `docs/flujo/`, no branch and no PR.
- **Update the note under the table** so it names the last phase and the issues that stay open.

It never changes, removes or renumbers a phase that has started or finished, and never touches any other section (constraints, schema, interfaces, architecture, principles or this track).

## Phases

| Phase | Deliverable | Technologies covered |
| --- | --- | --- |
| 0 | Skeleton, uv, ruff, pytest, CI, `.env.example`, the project's `CLAUDE.md`, `schema.py` | Python |
| 1 | Adjust `schema.py` to `CarFeatures` + `CarListing` (if phase 0 only created `CarListing`) + `config.py` and `wiring.py` if they do not exist + `import-linter` contracts in CI + `download_data.py` + mapping to `CarListing` + `docs/DATOS.md` + `PriceModel` (receives `CarFeatures`) and baseline with metrics | Data (Hugging Face), ML |
| 2 | Tools `estimate_price` and `search_similar_listings` with **function calling**, working with **both** providers live (NVIDIA NIM and Gemini) through the same factory | LLMs, Function Calling, NVIDIA NIM, Gemini |
| 3 | RAG: ingestion, local embeddings, Chroma, tool `search_docs` with citations and an "I don't know" threshold | RAG, Vector DB |
| 4 | LangGraph agent with memory and automatic fallback between providers + `evals/` + `run_evals.py` + **NVIDIA NIM vs Gemini comparison** + default provider decision in `docs/EVALS.md` | LangGraph, AI Agents, Agentic AI, LLM evaluation |
| 5 | MCP server with the tools, tested from Claude Desktop or Claude Code as a client | MCP |
| 6 | OpenAI, Anthropic, Bedrock, Vertex AI and Azure AI Foundry adapters + tests with mocks + a per-provider configuration guide | Multi-provider |
| 7 | FastAPI + Streamlit + Docker + final README with a diagram (Mermaid), a "tested live / with mock" table, eval results and a demo GIF | Delivery |
| 8 | Fix issue #13: the RAG index built inside the Docker image returns different chunks than the local index for the same question. Investigate the cause first (embedding model revision, library versions, document order, chunking) and document it; then make both indexes reproducible, or document why they differ. Add a test or check that would catch it again. The PR uses `Fixes #13` | Maintenance, RAG, Docker |
| 9 | Fix issue #6: `search_similar_listings` matches "CX-30 2.5" listings when searching for "CX-5", and they enter the price median. Add a regression test, fix the matching without breaking the accent fix from phase 4, and re-run the evals to confirm nothing else changed. The PR uses `Fixes #6` | Maintenance, tools |
| 10 | Fix issue #21: kagglex data quality. Two-word makes are split between make and model ("Land" + "Rover Range Rover ...", "Alfa" + "Romeo Stelvio ..."), so asking for a "Land Rover" finds 0 listings, and some rows carry a model of another make ("Mazda" + "Santa Fe SE"). Investigate first: list every affected make and how many rows each case touches. Fix it in the mapping in `data/` (rejoin known two-word makes; discard wrong-make rows only with a rule that can be explained and tested, counting and logging them, never adjusting a value so that it passes). Update `docs/DATOS.md`, retrain the baseline and update its metrics, and re-run the evals to report what changed. The PR uses `Fixes #21` | Maintenance, data |
| 11 | Fix issue #20: `search_similar_listings` does not recognize spelling variants of a model ("CX5" vs. "CX-5", "Mazda 3" vs. "Mazda3"). Make the matching tolerate hyphens and spaces between letters and digits without bringing back #6 ("CX-5" must not match "CX-30") or breaking the accent fix of phase 4. Add regression tests for both directions. Synonyms and fuzzy matching are out of scope. The PR uses `Fixes #20` | Maintenance, tools |
| 12 | Deploy to Microsoft Azure at zero cost, with a public HTTPS URL. First research and document the current free options (for example Azure for Students, the Azure Container Apps free monthly grant, scale to zero) and stop if the plan would cost money. Before creating any resource, the user sets a budget with alerts; use only free tiers and no paid SKUs. Run the existing Docker image on Azure Container Apps (or the free option the research picks), pulled from a free registry such as GitHub Container Registry, so no paid Azure Container Registry is needed. The LLM keys are Container Apps secrets, never in the image, git or logs. Protect the public endpoint so strangers cannot burn the free LLM quotas (for example a demo access key header and a per-client rate limit), with tests. Use `/health` as the health probe and document the cold start of scale to zero. Deploy with a GitHub Actions workflow that runs only on demand (`workflow_dispatch`) and signs in to Azure with OIDC federated credentials, so there are no long-lived cloud secrets; the regular CI keeps running without internet or keys. Document in both READMEs the public URL, how to deploy, the expected cost (zero) and how to tear everything down | Cloud deployment (Azure), CI/CD, security |
| 13 | n8n integration: a Telegram channel with human handoff. A `docker-compose.yml` runs the API and a self-hosted n8n (community edition, free) on one network for local work, so n8n calls `http://api:8000/chat`; Telegram's webhook uses the public HTTPS URL from phase 12 (or a tunnel for local testing). Workflow: trigger (first a Webhook node tested with curl, then a Telegram trigger) → HTTP Request to `POST /chat` with the Telegram chat id as `session_id` (it must match `SESSION_ID_PATTERN`) → IF on the response's `status`/`completed` → answered: reply in Telegram with the answer and its sources; not answered ("I don't know", every provider failed, incomplete): escalate to a human (record a ticket, for example a Google Sheets row or an email, and tell the user a person will follow up). The core does not change: n8n is another entry point that only uses the public API. Export the workflow as JSON to `integrations/n8n/` with no credentials or tokens in it (the Telegram bot token and any other key live only in n8n credentials or `.env`), and document setup and a manual test script in the README, with a screenshot of the workflow. CI keeps running without internet or keys: the workflow is checked by a test that the exported JSON parses and holds no secrets, not by running n8n | n8n, webhooks, messaging, human handoff |

Phases 8 to 11 are maintenance: they fix open issues in the order the user chose (#13, #6, #21, #20). None of them adds product features, and they follow the same flow as the other phases, with one PR per phase. Phase 12 deploys to Azure and phase 13 adds the n8n integration; phase 13 is the last phase. Issues #7 and #16 stay open as documented known issues, with no phase planned; do not start them unless the user adds a phase.
