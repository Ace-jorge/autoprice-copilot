# AutoPrice Copilot

> 🚧 **Work in progress.** This repository is being built phase by phase. Today it has the data schema, a dataset from Hugging Face, a baseline price model and two tools that live LLMs call through function calling.

AutoPrice Copilot will be an AI assistant that answers questions about used cars (fair price, comparison with similar listings, technical questions about models), aimed at the Mexican market. It is planned as the conversational layer of AutoPrice Radar, a separate ML project for car valuation.

[Leer en español](README.es.md)

## What exists today

- `schema.py`: `CarFeatures` (a car without its price) and `CarListing` (features + price), shared with AutoPrice Radar.
- `data/`: mapping of the Hugging Face dataset [`vumichien/kagglex-cohort4`](https://huggingface.co/datasets/vumichien/kagglex-cohort4) to `CarListing`.
- `pricing/`: the `PriceModel` interface, a scikit-learn baseline and a stub where the AutoPrice Radar model will plug in.
- `tools/`: `estimate_price` and `search_similar_listings`, implemented once, with structured errors for the LLM.
- `providers/`: `get_chat_model(provider)` returns a LangChain chat model for **NVIDIA NIM** (Nemotron) or **Google Gemini**.
- `agent/`: a minimal, bounded function-calling loop and the system prompt (the LangGraph agent comes in phase 4).
- `config.py` (settings from environment variables) and `wiring.py` (builds the price model, the tools and the chat model).
- CI on Python 3.11 and 3.12: `ruff`, `import-linter` (architecture rules) and `pytest`.

**About the data:** US data used as a proxy; the schema is ready for Mexican data from AutoPrice Radar. Prices are in USD, never converted to pesos. The license (`apache-2.0`) is the one declared on the dataset card, and the card does not document where the data comes from. Details, assumptions and metrics: [`docs/DATOS.md`](docs/DATOS.md).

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

Settings are read only from environment variables (see `.env.example`). To use a local `.env` file: `uv run --env-file .env <command>`. No keys are needed to run the tests.

## Ask a live LLM (function calling)

1. Copy `.env.example` to `.env` (save it as UTF-8 **without BOM**) and fill in `NVIDIA_API_KEY` (build.nvidia.com) and `GOOGLE_API_KEY` (Google AI Studio). Use free accounts: no payment method on NVIDIA and a Google project **without billing**, so a mistake can never cost money.
2. Download the data and train the baseline (above).
3. Run the fixed question set, or your own question:

```bash
uv run --env-file .env python scripts/ask.py --provider nvidia_nim
uv run --env-file .env python scripts/ask.py --provider gemini --pause 5 "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
```

### Tested live vs. with mocks

| Component | How it was tested |
|---|---|
| NVIDIA NIM, `nvidia/nemotron-3.5-lightning-30b-a3b` | **Live**, 2026-11-24 (6 fixed questions) |
| Google Gemini, `gemini-3.5-flash-lite` | **Live**, 2026-11-24 (6 fixed questions) |
| Tools, function-calling loop, provider factory | Automated tests with a fake chat model and fake SDK classes (no network, no keys) |

- **Why Nemotron and not DeepSeek:** NVIDIA removed the free DeepSeek endpoint. The model is just `NVIDIA_MODEL_ID`, so switching back needs no code change.
- **Why Gemini 3.5 Flash-Lite:** `gemini-3.8-flash` was returning 503 "high demand" on the test day. Flash-Lite is free, stable and supports function calling. Google's pricing page lists `gemini-3.8-flash` paid prices "through December 31, 2026"; check the free tier again after that date.
- **Gemini free tier and your data:** on the free tier Google may use prompts to improve its products. Do not send personal data.
- **Known limitation:** the baseline returns a price even for a make or model it never saw (it treats them as missing), so `estimate_price` cannot tell the LLM that a car is unknown. `search_similar_listings` does say so (`total_matches = 0`).
