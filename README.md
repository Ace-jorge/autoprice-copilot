# AutoPrice Copilot

> 🚧 **Work in progress.** This repository is being built phase by phase. Today it has the data schema, a dataset from Hugging Face, a baseline price model, three tools (including document search with citations), a LangGraph agent with memory and automatic fallback between two live LLM providers, compared with an evaluation, an MCP server that exposes the tools, and adapters for five more LLM providers tested offline with mocks.

AutoPrice Copilot will be an AI assistant that answers questions about used cars (fair price, comparison with similar listings, technical questions about models), aimed at the Mexican market. It is planned as the conversational layer of AutoPrice Radar, a separate ML project for car valuation.

[Leer en español](README.es.md)

## What exists today

- `schema.py`: `CarFeatures` (a car without its price) and `CarListing` (features + price), shared with AutoPrice Radar.
- `data/`: mapping of the Hugging Face dataset [`vumichien/kagglex-cohort4`](https://huggingface.co/datasets/vumichien/kagglex-cohort4) to `CarListing`.
- `pricing/`: the `PriceModel` interface, a scikit-learn baseline and a stub where the AutoPrice Radar model will plug in.
- `rag/`: document chunking, local embeddings (`sentence-transformers`, multilingual) and a ChromaDB index, behind a `Retriever` interface.
- `tools/`: `estimate_price`, `search_similar_listings` and `search_docs`, implemented once, with structured errors for the LLM. `search_docs` says "not found" below a calibrated similarity threshold instead of returning weak matches.
- `providers/`: `get_chat_model(provider)` returns a LangChain chat model for seven providers: **NVIDIA NIM** (Nemotron) and **Google Gemini**, tested live, and **OpenAI**, **Anthropic Claude**, **Amazon Bedrock**, **Google Vertex AI** and **Azure AI Foundry**, tested with mocks only. See [LLM providers](#llm-providers).
- `agent/`: a **LangGraph** agent (4 nodes, 2 conditional edges) with per-session memory, retries with exponential backoff and automatic fallback to the other provider. When the documents do not cover a question, the code itself answers "I don't know", without asking the LLM again. Citations are appended by code.
- `evals/` and `src/autoprice_copilot/evals/`: 20 evaluation cases (5 written by the project owner) and the metrics, tested offline. `scripts/run_evals.py` runs them against the live providers and writes [`docs/EVALS.md`](docs/EVALS.md).
- `mcp_server/`: an **MCP** server (official `mcp` SDK, stdio) that exposes the same three tools to any MCP client, such as Claude Code.
- `config.py` (settings from environment variables) and `wiring.py` (builds the price model, the tools, the chat models and the agent).
- CI on Python 3.11 and 3.12: `ruff`, `import-linter` (architecture rules) and `pytest`.

**About the data:** US data used as a proxy; the schema is ready for Mexican data from AutoPrice Radar. Prices are in USD, never converted to pesos. The license (`apache-2.0`) is the one declared on the dataset card, and the card does not document where the data comes from. Details, assumptions and metrics: [`docs/DATOS.md`](docs/DATOS.md).

**About the documents:** the 27 Spanish documents in `data_docs/` (buying paperwork in Mexico, inspection, maintenance, technical concepts) are **written by the project** for demonstration: no Hugging Face dataset of car reviews or specs had a license we could trust. They contain no model spec sheets and no figures, so questions like "how many horsepower does model X have?" are answered with "I don't know".

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
```

Download the data and train the baseline (needs internet, no API keys):

```bash
uv run python scripts/download_data.py
uv run python scripts/train_price_model.py
```

Build the document index (the first run downloads the embedding model, about 470 MB, to the Hugging Face cache outside the repo; no API keys):

```bash
uv run python scripts/build_index.py
uv run python scripts/check_retrieval.py   # optional: scores used to calibrate RAG_MIN_SCORE
```

Settings are read only from environment variables (see `.env.example`). To use a local `.env` file: `uv run --env-file .env <command>`. No keys are needed to run the tests.

## Ask the agent live

1. Copy `.env.example` to `.env` (save it as UTF-8 **without BOM**) and fill in `NVIDIA_API_KEY` (build.nvidia.com) and `GOOGLE_API_KEY` (Google AI Studio). Use free accounts: no payment method on NVIDIA and a Google project **without billing**, so a mistake can never cost money.
2. Download the data, train the baseline and build the document index (above).
3. Run the fixed question set, your own question, or a chat with memory. Without `--provider`, `DEFAULT_PROVIDER` answers (Gemini, chosen by the evaluation) and `FALLBACK_PROVIDER` (NVIDIA NIM) takes over if it fails; `--provider X` uses only X:

```bash
uv run --env-file .env python scripts/ask.py --provider nvidia_nim
uv run --env-file .env python scripts/ask.py --provider gemini --pause 10 "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
uv run --env-file .env python scripts/ask.py --chat
```

If your `.env` was copied before phase 4, it may still say `DEFAULT_PROVIDER=nvidia_nim`: your `.env` wins over the code defaults.

## LLM providers

The agent works with any of seven providers, chosen with `DEFAULT_PROVIDER` / `FALLBACK_PROVIDER` or `scripts/ask.py --provider <name>`. Adding one was a new adapter module and one line in the factory, without touching the tools or the agent.

| Provider | `<name>` | How it was tested |
|---|---|---|
| NVIDIA NIM | `nvidia_nim` | **Live** |
| Google Gemini | `gemini` | **Live** |
| OpenAI | `openai` | Mocks, with wire tests |
| Anthropic Claude | `anthropic` | Mocks, with wire tests |
| Amazon Bedrock | `bedrock` | Mocks, with wire tests |
| Azure AI Foundry | `azure_foundry` | Mocks, with wire tests |
| Google Vertex AI | `vertex` | Mocks, adapter tests only (no wire test) |

The five mock-only providers were **never called live**: none has a free tier without a payment method. Their variables, credentials, example models and known restrictions are in [`docs/PROVIDERS.md`](docs/PROVIDERS.md).

## MCP server

The same three tools are also exposed as an **MCP (Model Context Protocol) server**, so any MCP client (Claude Code, an IDE) can use them. It is built with `MCPServer` (formerly FastMCP) from the official `mcp` Python SDK, speaks **stdio** (the client launches it as a subprocess) and runs the same tool code as the agent: only the wrapper changes. It needs **no LLM keys**: the client brings its own LLM.

| Tool | What it returns |
|---|---|
| `estimate_price` | Estimated price, min-max range, currency and a data note |
| `search_similar_listings` | Closest listings, number of matches and their median price |
| `search_docs` | Document fragments with `title`, `document_id` and `section` to cite, or `found: false` |

Results come as structured JSON with a published output schema; tool failures come back with `isError: true` and the project's `error_code`. All three tools are annotated read-only.

**Through MCP, citations and "I don't know" depend on the client.** In the agent, the code appends the sources and answers "I don't know" itself. Over MCP, the client's LLM writes the answer: the server sends it the data to do so (sources, `found: false` with a note) and short instructions when it connects.

After downloading the data, training the baseline and building the index (see Setup):

```bash
uv run python scripts/check_mcp_server.py   # starts the real server over stdio and calls each tool, no LLM
claude mcp add --scope local autoprice -e HF_HUB_OFFLINE=1 -- uv --directory <path-to-repo> run python -m autoprice_copilot.mcp_server
```

Then open Claude Code, check `/mcp` and ask, for example, "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?". `--scope local` keeps the configuration in your user settings, not in the repository. The server takes about 30 s to start (it loads PyTorch, the embedding model and Chroma), so wait until `/mcp` shows it connected. **Known limitation:** Claude Code waits at most 30 s for an MCP server to connect, and this server needed 24-27 s in the live test. 2 of the 6 one-shot runs (`claude -p`) hit that limit, and both were the comparison question ("Muéstrame autos parecidos a un Honda Civic 2019 manual.", the first run and its repetition; the timeout depends on startup time, not on the question): Claude had no tools and answered from its own knowledge, without listings. The other 4 runs used the tools, cited the documents, said "I don't know" when the documents had nothing and kept prices in USD. (#7)

**Known issue:** `search_similar_listings` matches models by whole words, so "CX-5" also finds "CX-30 2.5 ..." listings (the "5" comes from "2.5"), and those listings enter the median price. The matching comes from phase 2 and is pending a fix. (#6)

## Evaluation: NVIDIA NIM vs Gemini

```bash
uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
uv run python scripts/run_evals.py --report
```

Same 20 cases, same prompt, temperature set to 0 and 3 repetitions per provider, each provider alone (no fallback). The decision rule was written before running it. Summary (full tables, manual review and examples in [`docs/EVALS.md`](docs/EVALS.md)):

| Metric | Gemini `gemini-3.5-flash-lite` | NVIDIA NIM Nemotron |
|---|---|---|
| Right tool | 98 % | 83 % |
| Valid tool arguments | 100 % | 93 % |
| Cited when required | 100 % | 80 % |
| Right "I don't know" (after manual review) | 97 % | 95 % |
| Consistency over 3 repetitions | 90 % | 90 % |
| Latency p50 / p95 | 5.9 s / 10.3 s | 3.6 s / 10.1 s |
| Rate-limit errors | 0 | 0 |

**Decision:** Gemini is the default and NVIDIA NIM the fallback: Gemini wins on quality by more than 5 points (97.5 % vs 89.2 %). What the numbers hide: in one case Nemotron invented a year and a mileage, in all 3 repetitions ("the newest one" → 2024, 10 km), and it declined some car questions as "off topic". Gemini 3.5 Flash-Lite ignores the temperature, so its consistency was not measured under the same conditions. The first run found two code bugs (tools whose name came with a leading space, sent by Gemini, were not run; accented names like "Huracán" found no listings). Both were fixed and the evaluation was repeated; run 1 is archived in `evals/results/run-1/`.

### Tested live vs. with mocks

| Component | How it was tested |
|---|---|
| NVIDIA NIM, `nvidia/nemotron-3.5-lightning-30b-a3b` | **Live**: 11 fixed questions, a 3-turn chat and two evaluation runs (60 scored turns each), 2026-11-25/26 |
| Google Gemini, `gemini-3.5-flash-lite` | **Live**: 11 fixed questions, a 3-turn chat and two evaluation runs (60 scored turns each), 2026-11-25/26 |
| Automatic fallback between providers | **Live** in one forced test: an NVIDIA model ID that does not exist gave a 404 and Gemini answered. Every retry and fallback path is also tested with mocks |
| Embeddings `intfloat/multilingual-e5-small` + ChromaDB | **Live** (local): index of the real documents and threshold calibration with 20 questions |
| Tools, citations, LangGraph agent, memory, retries and fallback, provider factory, evaluation metrics | Automated tests with fake chat models (that can also fail on purpose), a fake `sleep` and fake SDK classes (no network, no keys) |
| Chroma adapter in tests | Real ChromaDB in a temporary folder with fake embeddings (no model download) |
| MCP server | **Live with Claude Code as client** (5 questions, 2026-11-26) and with `scripts/check_mcp_server.py` over stdio on the real data. Automated tests use the real MCP client, in memory and over a stdio subprocess, with test doubles behind the tools. The evaluation metrics above are the agent's, not MCP's |
| OpenAI, Anthropic, Amazon Bedrock, Azure AI Foundry | **Mocks only, never live.** Adapter tests, plus wire tests: one agent turn through the real SDK against a fake HTTP server (botocore's `Stubber` for Bedrock), checking the tool schemas sent, the tool call parsed, the tool result sent back and a 429 retried |
| Google Vertex AI | **Mocks only, never live.** Adapter tests only, no wire test: same SDK as Gemini (tested live) on its Vertex AI backend |

- **Why Nemotron and not DeepSeek:** NVIDIA removed the free DeepSeek endpoint. The model is just `NVIDIA_MODEL_ID`, so switching back needs no code change.
- **Why Gemini 3.5 Flash-Lite:** `gemini-3.8-flash` was returning 503 "high demand" on the test day. Flash-Lite is free, stable and supports function calling. Google's pricing page lists `gemini-3.8-flash` paid prices "through December 31, 2026"; check the free tier again after that date.
- **Gemini free tier and your data:** on the free tier Google may use prompts to improve its products. Do not send personal data.
- **Known limitation:** the baseline returns a price even for a make or model it never saw (it treats them as missing), so `estimate_price` cannot tell the LLM that a car is unknown. `search_similar_listings` does say so (`total_matches = 0`).
- **Known limitation (RAG):** when the agent searched the documents and found nothing, the code answers "I don't know" itself. But the code cannot force the LLM to search: in the evaluation Nemotron declined two car questions as "off topic" without searching (see `docs/EVALS.md`).
