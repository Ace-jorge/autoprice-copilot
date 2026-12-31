# AutoPrice Copilot

An AI assistant for used cars, aimed at the Mexican market. It answers three kinds of questions: what a car is worth, which listings are similar, and what to check before buying one. It is the conversational layer of AutoPrice Radar, a separate ML project for car valuation, and a portfolio project for AI Engineer roles.

![Demo: the Streamlit chat answering a price question, a comparison, a document question with sources and an "I don't know"](docs/assets/demo.gif)

[Leer en español](README.es.md)

**Stack:** Python · LLMs · Function Calling · RAG · Vector database (ChromaDB) · AI agents with LangGraph · MCP · NVIDIA NIM (Nemotron) and Google Gemini live · OpenAI with mocks and a manual live check · Anthropic Claude, Amazon Bedrock, Google Vertex AI and Azure AI Foundry with mocks · FastAPI · Streamlit · Docker.

## What it does

- **Three tools, implemented once** (`tools/`): `estimate_price` (a scikit-learn baseline behind a `PriceModel` interface), `search_similar_listings` (real listings from a Hugging Face dataset) and `search_docs` (RAG over 27 Spanish documents with local embeddings and ChromaDB). Below a calibrated similarity threshold, `search_docs` says "not found" instead of returning weak matches.
- **A LangGraph agent** (`agent/`) chooses the tools through function calling. It keeps memory per session, retries with exponential backoff and falls back automatically to the other LLM provider. Citations are appended by code, and when the documents do not cover a question, the code itself answers "I don't know".
- **Seven LLM providers behind one factory** (`providers/`): NVIDIA NIM and Gemini tested live and compared with an evaluation; OpenAI tested with mocks and one manual live check; four more tested only with mocks.
- **Four entry points over the same code:** an HTTP API (FastAPI), a web demo (Streamlit), an MCP server for clients like Claude Code, and a command-line script. None of them repeats any logic.
- **One Docker image** with the data, the price model and the document index built inside, so `docker build` and `docker run` are the whole demo.

**About the data:** US data used as a proxy; the schema is ready for Mexican data from AutoPrice Radar. Prices are in USD and are never converted to pesos. The dataset is [`vumichien/kagglex-cohort4`](https://huggingface.co/datasets/vumichien/kagglex-cohort4); its license (`apache-2.0`) is the one declared on the dataset card, and the card does not document where the data comes from. Split two-word makes ("Land" + "Rover ...") are rejoined and 645 inconsistent rows (1.2 %) are discarded ([data quality](docs/DATOS.md#data-quality-phase-10-issue-21)). Details, assumptions and metrics: [`docs/DATOS.md`](docs/DATOS.md).

**About the documents:** the 27 Spanish documents in `data_docs/` (buying paperwork in Mexico, inspection, maintenance, technical concepts) are **written by the project** for demonstration: no Hugging Face dataset of car reviews or specs had a license we could trust. They contain no model spec sheets and no figures, so questions like "how many horsepower does model X have?" are answered with "I don't know".

## Architecture

Light hexagonal: the tools depend only on interfaces (ports), and `wiring.py` is the only place that picks the concrete implementations (adapters). The arrows are imports, and `import-linter` checks them in CI (34 contracts).

```mermaid
flowchart TD
    subgraph entry["Entry points"]
        api["api/ (FastAPI)<br/>POST /chat"]
        app["app/streamlit_app.py<br/>(Streamlit)"]
        mcp["mcp_server/<br/>(MCP, stdio)"]
        cli["scripts/ask.py<br/>scripts/run_evals.py"]
    end
    wiring["wiring.py<br/>(composition root)"]
    agent["agent/<br/>LangGraph: memory, retries, fallback, citations"]
    tools["tools/<br/>estimate_price · search_similar_listings · search_docs"]
    subgraph ports["Ports"]
        pm["PriceModel"]
        ret["Retriever"]
        chat["get_chat_model()"]
    end
    subgraph adapters["Adapters"]
        baseline["BaselinePriceModel (scikit-learn)<br/>AutoPriceRadarModel (stub)"]
        chroma["ChromaRetriever<br/>(ChromaDB + local embeddings)"]
        llms["NVIDIA NIM · Gemini (live)<br/>OpenAI (mocks + manual live check)<br/>Anthropic · Bedrock · Vertex AI · Azure AI Foundry (mocks)"]
    end
    api --> agent
    app --> agent
    cli --> agent
    mcp --> tools
    api -. builds with .-> wiring
    app -. builds with .-> wiring
    mcp -. builds with .-> wiring
    agent --> tools
    agent --> chat
    tools --> pm
    tools --> ret
    pm --- baseline
    ret --- chroma
    chat --- llms
```

The agent's graph, drawn from the real compiled graph (`build_agent_graph(...).get_graph().draw_mermaid()`); dotted arrows are conditional edges:

```mermaid
graph TD;
	__start__([__start__])
	call_llm(call_llm)
	run_tools(run_tools)
	answer_no_docs(answer_no_docs)
	give_up(give_up)
	__end__([__end__])
	__start__ --> call_llm;
	call_llm -.-> __end__;
	call_llm -.-> give_up;
	call_llm -.-> run_tools;
	run_tools -.-> answer_no_docs;
	run_tools -.-> call_llm;
	answer_no_docs --> __end__;
	give_up --> __end__;
```

- `call_llm`: calls the providers in order (default, then fallback), with retries.
- `run_tools`: runs the tools the LLM asked for and gives their results (or structured errors) back to it.
- `answer_no_docs`: the turn only searched the documents and found nothing, so the code answers "I don't know" without calling the LLM again.
- `give_up`: an unusable LLM response (for example a tool call without an id). It is removed from memory so the session can continue.

## Quickstart with Docker

Requires Docker. The build downloads the dataset and the embedding model from Hugging Face (internet needed, no keys), trains the baseline and builds the index: it took about 20 minutes on a Windows laptop with Docker Desktop (mostly installing ~2.5 GB of Python dependencies and exporting the image) the first time and the image is 4.15 GB.

1. Copy `.env.example` to `.env` (save it as UTF-8 **without BOM**) and fill in `NVIDIA_API_KEY` (build.nvidia.com) and `GOOGLE_API_KEY` (Google AI Studio). Use free accounts: no payment method on NVIDIA and a Google project **without billing**, so a mistake can never cost money.
2. Build and run:

```bash
docker build -t autoprice-copilot .

# API on http://localhost:8000 (OpenAPI docs at /docs)
docker run --rm -p 8000:8000 --env-file .env autoprice-copilot

# or the Streamlit demo on http://localhost:8501
docker run --rm -p 8501:8501 --env-file .env --no-healthcheck autoprice-copilot \
  streamlit run app/streamlit_app.py --server.address 0.0.0.0
```

The keys enter the container only at run time (`--env-file`); `.dockerignore` keeps `.env` out of the image. The container runs as a non-root user and never reaches Hugging Face after the build (`HF_HUB_OFFLINE=1`). The API takes about a minute to start (it loads PyTorch, the embedding model, the listings and the index); `docker ps` shows it `healthy` once `/health` answers. The Streamlit container is started with `--no-healthcheck` because the image's health check calls the API port. `docker run --env-file` passes values literally, quotes included, so `.env` values must not be quoted, and the e5 prefixes (`EMBEDDING_QUERY_PREFIX`, `EMBEDDING_DOCUMENT_PREFIX`) must not be set at all.

## Setup without Docker

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
```

No keys are needed to run the tests. Then download the data, train the baseline and build the document index (internet needed, no keys; the first run downloads the embedding model, about 470 MB, to the Hugging Face cache outside the repo):

```bash
uv run python scripts/download_data.py
uv run python scripts/train_price_model.py
uv run python scripts/build_index.py
uv run python scripts/check_retrieval.py   # optional: calibrate RAG_MIN_SCORE and compare two indexes (docs/DATOS.md)
```

Settings are read only from environment variables (see `.env.example`). To use a local `.env` file: `uv run --env-file .env <command>`. If your `.env` was copied before phase 4, it may still say `DEFAULT_PROVIDER=nvidia_nim`: your `.env` wins over the code defaults. If it was copied before phase 8, delete its `EMBEDDING_QUERY_PREFIX` and `EMBEDDING_DOCUMENT_PREFIX` lines: the code defaults are correct, and the quoted values break retrieval in Docker (#13), so the app now refuses to start with them inside Docker.

## Ask the agent

Without a provider option, `DEFAULT_PROVIDER` answers (Gemini, chosen by the evaluation) and `FALLBACK_PROVIDER` (NVIDIA NIM) takes over if it fails.

### HTTP API (FastAPI)

```bash
uv run --env-file .env uvicorn --factory autoprice_copilot.api.main:build_app --port 8000
```

`POST /chat` takes a question and an optional `session_id`. Without one, the server starts a new conversation and returns its id; send it back to continue the same conversation (the agent remembers it).

bash on Linux, macOS or WSL (Git Bash on Windows does not send the accents as UTF-8; use the PowerShell example there):

```bash
curl -s http://localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"question": "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"}'
```

PowerShell:

```powershell
$body = @{ question = "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?" } | ConvertTo-Json
$first = Invoke-RestMethod -Method Post -Uri http://localhost:8000/chat -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
$first.answer
$body = @{ question = "¿Y si tuviera 120,000 km?"; session_id = $first.session_id } | ConvertTo-Json
(Invoke-RestMethod -Method Post -Uri http://localhost:8000/chat -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))).answer
```

The response:

```json
{
  "session_id": "3f2c...",
  "answer": "... (with the sources appended when documents were used)",
  "status": "answered",
  "completed": true,
  "provider": "gemini",
  "sources": [{"document_id": "...", "title": "...", "section": "...", "chunk_index": 0, "text": "...", "score": 0.89}],
  "tool_calls": [{"name": "estimate_price", "arguments": {"make": "Toyota", "model": "Camry", "...": "..."}}]
}
```

- `status` is `answered`, `no_docs` (the "I don't know" written by code), `incomplete` or `providers_failed`. A turn that could not be answered is still HTTP 200, with `completed: false` and a message for the user: the request worked, the LLM did not.
- Questions are 1 to 2,000 characters and `session_id` is 1 to 64 letters, digits, `_` or `-`; anything else is a 422.
- The response never includes provider error messages or the tools' raw output.
- `GET /health` answers `{"status": "ok", "providers": [...]}` without calling the LLM.

### Web demo (Streamlit)

```bash
uv run --env-file .env streamlit run app/streamlit_app.py
```

A chat in Spanish. Each browser tab is its own conversation, "Nueva conversación" starts a new one, and "Detalles" under each answer shows the provider, the status and the tools called with their arguments.

#### Deploying the demo on Streamlit Community Cloud

The demo can run for free on [Streamlit Community Cloud](https://streamlit.io/cloud). This repository is prepared for it, but the app has not been deployed yet, so there is no public link.

1. Create an app from this repository with the main file `app/streamlit_app.py`. In "Advanced settings" choose **Python 3.12**. Dependencies come from `uv.lock`: keep it as the only dependency file (do not add a `requirements.txt`).
2. Use API keys from accounts **without billing enabled** (the NVIDIA NIM free endpoint and the Gemini free tier). With billing on, use above the free tier can be charged, and the question limit below does not prevent that.
3. Paste the secrets in "Advanced settings" → "Secrets", at the root level (no `[section]`). Replace every `"..."`:

   ```toml
   GOOGLE_API_KEY = "..."
   GEMINI_MODEL_ID = "..."
   NVIDIA_API_KEY = "..."
   NVIDIA_MODEL_ID = "..."
   DEMO_BUILD_MISSING_DATA = true
   DEMO_QUESTION_LIMIT = 10
   ```

   Every root-level secret becomes an environment variable that overwrites one with the same name, as Streamlit does. To try this locally, the same content goes in `.streamlit/secrets.toml`, which git and `.dockerignore` already ignore; never commit it.
4. The first start downloads the listings, trains the price model and builds the document index with the same scripts as the Dockerfile (about 2 minutes on a laptop; more on the free host). The host does not guarantee that files persist, so this can happen again after a restart or after the app sleeps (12 hours without visits). If a script fails, the page names it and the details are in the app's log.

**What the question limit does and does not do:** `DEMO_QUESTION_LIMIT` counts the questions of one browser session, and "Nueva conversación" does not reset it. Reloading the page or opening another browser starts a new count, so it only slows casual use down; it is not a security control. The real limit on the quota is each provider's free tier, with the fallback to the other provider. Without `DEMO_QUESTION_LIMIT` (local runs, Docker) there is no limit.

**Memory:** the app process peaked at about 1.5 GB locally (Windows, after the data was built). Community Cloud gives an app between 690 MB and 2.7 GB and may change it; if the app goes over, the host stops it and shows its own "resource limits" page.

### Command line

```bash
uv run --env-file .env python scripts/ask.py --provider nvidia_nim
uv run --env-file .env python scripts/ask.py --provider gemini --pause 10 "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
uv run --env-file .env python scripts/ask.py --chat
```

Without a question it runs a fixed question set and checks which tools the LLM chose; `--provider X` uses only X, without fallback.

## LLM providers

The agent works with any of seven providers, chosen with `DEFAULT_PROVIDER` / `FALLBACK_PROVIDER` or `scripts/ask.py --provider <name>`. Adding one was a new adapter module and one line in the factory, without touching the tools or the agent.

| Provider | `<name>` | How it was tested |
|---|---|---|
| NVIDIA NIM | `nvidia_nim` | **Live** |
| Google Gemini | `gemini` | **Live** |
| OpenAI | `openai` | Mocks, with wire tests, plus a manual live check with `gpt-6-luna` |
| Anthropic Claude | `anthropic` | Mocks, with wire tests |
| Amazon Bedrock | `bedrock` | Mocks, with wire tests |
| Azure AI Foundry | `azure_foundry` | Mocks, with wire tests |
| Google Vertex AI | `vertex` | Mocks, adapter tests only (no wire test) |

The last four were **never called live**. OpenAI was called live only by hand, with one model (`gpt-6-luna`, 2026-12-31). None of these five has a free tier without a payment method. Their variables, credentials, example models and known restrictions are in [`docs/PROVIDERS.md`](docs/PROVIDERS.md).

## MCP server

The same three tools are also exposed as an **MCP (Model Context Protocol) server**, so any MCP client (Claude Code, an IDE) can use them. It is built with `MCPServer` (formerly FastMCP) from the official `mcp` Python SDK, speaks **stdio** (the client launches it as a subprocess) and runs the same tool code as the agent: only the wrapper changes. It needs **no LLM keys**: the client brings its own LLM.

| Tool | What it returns |
|---|---|
| `estimate_price` | Estimated price, min-max range, currency and a data note |
| `search_similar_listings` | Closest listings, number of matches and their median price |
| `search_docs` | Document fragments with `title`, `document_id` and `section` to cite, or `found: false` |

Results come as structured JSON with a published output schema; tool failures come back with `isError: true` and the project's `error_code`. All three tools are annotated read-only.

**Through MCP, citations and "I don't know" depend on the client.** In the agent, the code appends the sources and answers "I don't know" itself. Over MCP, the client's LLM writes the answer: the server sends it the data to do so (sources, `found: false` with a note) and short instructions when it connects.

After downloading the data, training the baseline and building the index (see "Setup without Docker"):

```bash
uv run python scripts/check_mcp_server.py   # starts the real server over stdio and calls each tool, no LLM
claude mcp add --scope local autoprice -e HF_HUB_OFFLINE=1 -- uv --directory <path-to-repo> run python -m autoprice_copilot.mcp_server
```

Then open Claude Code, check `/mcp` and ask, for example, "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?". `--scope local` keeps the configuration in your user settings, not in the repository.

**Start Claude Code with a longer MCP connection timeout.** The server loads PyTorch, the embedding model, the listings and the Chroma index before it answers, which took 22 to 58 s in the live tests, and Claude Code waits only 30 s by default. Its `MCP_TIMEOUT` variable (in milliseconds) raises that limit:

```bash
MCP_TIMEOUT=120000 claude              # bash
```

```powershell
$env:MCP_TIMEOUT = "120000"; claude    # PowerShell
```

Tested live on 2026-11-27: with `MCP_TIMEOUT=60000`, 6 of 6 one-shot runs (`claude -p`) connected, in 21.8 to 58.0 s (4 of them above the default 30 s). They used the tools, cited the documents, said "I don't know" when the documents had nothing and kept prices in USD. One more run with `120000` connected in 26.6 s; that is the recommended value, because 58 s was close to 60. Without the variable, in phase 5, 2 of 6 runs hit the 30 s limit and Claude answered from its own knowledge, without listings. (#7)

## Evaluation: NVIDIA NIM vs Gemini

```bash
uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
uv run python scripts/run_evals.py --report
```

Same 20 cases, same prompt, temperature set to 0 and 3 repetitions per provider, each provider alone (no fallback). The decision rule was written before running it. Summary (full tables, manual review and examples in [`docs/EVALS.md`](docs/EVALS.md)):

| Metric | Gemini `gemini-3.5-flash-lite` | NVIDIA NIM Nemotron |
|---|---|---|
| Right tool | 97 % | 88 % |
| Valid tool arguments | 100 % | 95 % |
| Cited when required | 100 % | 80 % |
| Right "I don't know" (after manual review) | 97 % | 95 % |
| Consistency over 3 repetitions | 95 % | 90 % |
| Latency p50 / p95 | 1.5 s / 2.4 s | 3.5 s / 7.3 s |
| Rate-limit errors | 0 | 0 |

**Decision:** Gemini is the default and NVIDIA NIM the fallback. In runs 2 to 4 Gemini won on quality by more than 5 points; in run 5, after the manual review, the gap is exactly 5 points (96.7 % vs 91.7 %), the rule's tie margin, so p95 latency decides it (2.4 s vs 7.3 s), still for Gemini. What the numbers hide: in one case Nemotron invented a year and a mileage ("the newest one" → 2024, 10 km; in all 3 repetitions of runs 2 and 3, in 2 of 3 in run 4, in 1 of 3 in run 5), and it declined some car questions as "off topic". Gemini 3.5 Flash-Lite ignores the temperature, so its consistency was not measured under the same conditions. The first run found two code bugs (tools whose name came with a leading space, sent by Gemini, were not run; accented names like "Huracán" found no listings). Both were fixed and the evaluation was repeated; run 1 is archived in `evals/results/run-1/`. Run 3 (phase 9) repeated it after the fix of #6 ("CX-5" matched "CX-30 2.5" listings). Run 4 (phase 10) repeated it after the data fix of #21 (split two-word makes, wrong-make rows): every price estimate changed with the retrained model (median 5.8 %) and the decision was the same. The table is run 5 (phase 11, 2026-11-28), repeated under the same conditions after the fix of #20 (spelling variants such as "CX5" / "CX-5"): none of its 24 `search_similar_listings` calls changes with the new matching rule, and the default provider is the same. Runs 2 to 4 are archived in `evals/results/run-2/` to `run-4/`.

### Tested live vs. with mocks

| Component | How it was tested |
|---|---|
| NVIDIA NIM, `nvidia/nemotron-3.5-lightning-30b-a3b` | **Live**: 11 fixed questions, a 3-turn chat and five evaluation runs (60 scored turns each), 2026-11-25/26/27/28 |
| Google Gemini, `gemini-3.5-flash-lite` | **Live**: 11 fixed questions, a 3-turn chat and five evaluation runs (60 scored turns each), 2026-11-25/26/27/28 |
| Automatic fallback between providers | **Live** in one forced test: an NVIDIA model ID that does not exist gave a 404 and Gemini answered. Every retry and fallback path is also tested with mocks |
| Embeddings `intfloat/multilingual-e5-small` + ChromaDB | **Live** (local): index of the real documents and threshold calibration with 20 questions; the same top-k checked on the host and inside the Docker image |
| Tools, citations, LangGraph agent, memory, retries and fallback, provider factory, evaluation metrics | Automated tests with fake chat models (that can also fail on purpose), a fake `sleep` and fake SDK classes (no network, no keys) |
| Chroma adapter in tests | Real ChromaDB in a temporary folder with fake embeddings (no model download) |
| MCP server | **Live with Claude Code as client** (5 questions, 2026-11-26; the `MCP_TIMEOUT` workaround in 7 more runs, 2026-11-27) and with `scripts/check_mcp_server.py` over stdio on the real data. Automated tests use the real MCP client, in memory and over a stdio subprocess, with test doubles behind the tools. The evaluation metrics above are the agent's, not MCP's |
| FastAPI (`POST /chat`, `GET /health`) | **Live**, locally with `uvicorn` and inside the Docker container, with Gemini and NVIDIA NIM, including a follow-up turn in the same session (2026-11-26/27). Automated tests with `TestClient` over the real agent with fake chat models: sessions, validation, failed providers, "I don't know", hidden error details, startup errors |
| Streamlit demo | **Live**, locally and inside the Docker container (the GIF above). Automated tests with Streamlit's `AppTest` (no browser) over a fake agent |
| Streamlit Community Cloud | Prepared and tested with mocks; not deployed yet. `AppTest` covers secrets, the data build (scripts replaced by a fake), its error message and the question limit. The real scripts and the live LLMs were run once locally through a temporary secrets file |
| Docker image | **Built and run locally** (Docker Desktop on Windows, 2026-11-26/27): health check, API and Streamlit. **Not built in CI** (it downloads the data and the model on every build) |
| OpenAI | Mocks: the same adapter and wire tests as the row below, plus a wire test of the Responses API. **One manual live check** by the project owner, only with `gpt-6-luna` (2026-12-31 UTC, reasoning effort `none`, temperature 0), with a temporary change equivalent to the current code, not the merged code |
| Anthropic, Amazon Bedrock, Azure AI Foundry | **Mocks only, never live.** Adapter tests, plus wire tests: one agent turn through the real SDK against a fake HTTP server (botocore's `Stubber` for Bedrock), checking the tool schemas sent, the tool call parsed, the tool result sent back and a 429 retried |
| Google Vertex AI | **Mocks only, never live.** Adapter tests only, no wire test: same SDK as Gemini (tested live) on its Vertex AI backend |

- **Why Nemotron and not DeepSeek:** NVIDIA removed the free DeepSeek endpoint. The model is just `NVIDIA_MODEL_ID`, so switching back needs no code change.
- **Why Gemini 3.5 Flash-Lite:** `gemini-3.8-flash` was returning 503 "high demand" on the test day. Flash-Lite is free, stable and supports function calling. Google's pricing page lists `gemini-3.8-flash` paid prices "through December 31, 2026"; check the free tier again after that date.
- **Gemini free tier and your data:** on the free tier Google may use prompts to improve its products. Do not send personal data.

## Known issues and limitations

- **#7:** the MCP server takes 22 to 58 s to start, close to Claude Code's default 30 s connection limit. The workaround is above (`MCP_TIMEOUT`); the real fix (announcing the tools first and loading the heavy parts later) was deferred because it changes the "fail at startup if something is missing" rule.
- **#16:** the LLM rewrites the question into the `search_docs` query, and that rewrite varies between runs even at temperature 0, so the cited fragments of the same question can vary (13 of 17 question groups in the evaluation). The cited fragments were relevant; the effect is on reproducibility.
- **#26:** `search_similar_listings` does not find a model that repeats the make in its name when the request leaves the make out: `model="3"` (make Mazda) finds none of the dataset's "Mazda3 ..." listings, while "Mazda 3" and "Mazda3" do (286 Mazda listings are written this way). Spelling variants such as "CX5" / "CX-5" / "CX 5" are matched since phase 11 (#20).
- **Memory lives in the process.** The API and the Streamlit demo keep each session's memory in memory: it is lost on restart and is not shared between processes, so the API runs with a single uvicorn worker. Two requests of the **same** session at the same time could interleave; the demo is meant for one user.
- **The baseline returns a price even for a make or model it never saw** (it treats them as missing), so `estimate_price` cannot tell the LLM that a car is unknown. `search_similar_listings` does say so (`total_matches = 0`).
- **RAG:** when the agent searched the documents and found nothing, the code answers "I don't know" itself. But the code cannot force the LLM to search: in the evaluation Nemotron declined two car questions as "off topic" without searching (see `docs/EVALS.md`).

## Project documents

- [`docs/PROYECTO.md`](docs/PROYECTO.md): the specification (constraints, schema, architecture rules, phases).
- [`docs/DATOS.md`](docs/DATOS.md), [`docs/EVALS.md`](docs/EVALS.md), [`docs/PROVIDERS.md`](docs/PROVIDERS.md): data, evaluation and provider setup.
- `docs/flujo/fase-N/`: how each phase was planned, reviewed, decided and implemented by three agents (developer, reviewer and coordinator).
- `docs/explicaciones/fase-N.md`: a plain-Spanish explanation of each phase, written for the project owner.

## License

MIT, see [`LICENSE`](LICENSE). The dataset (`vumichien/kagglex-cohort4`, `apache-2.0` as declared on its card) and the embedding model (`intfloat/multilingual-e5-small`, MIT) keep their own licenses; see [`docs/DATOS.md`](docs/DATOS.md). The documents in `data_docs/` are self-authored.
