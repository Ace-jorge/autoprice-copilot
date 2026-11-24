# AutoPrice Copilot

> 🚧 **Work in progress.** This repository is being built phase by phase. Today it has the data schema, a dataset downloaded from Hugging Face and a baseline price model.

AutoPrice Copilot will be an AI assistant that answers questions about used cars (fair price, comparison with similar listings, technical questions about models), aimed at the Mexican market. It is planned as the conversational layer of AutoPrice Radar, a separate ML project for car valuation.

[Leer en español](README.es.md)

## What exists today

- `schema.py`: `CarFeatures` (a car without its price) and `CarListing` (features + price), shared with AutoPrice Radar.
- `data/`: mapping of the Hugging Face dataset [`vumichien/kagglex-cohort4`](https://huggingface.co/datasets/vumichien/kagglex-cohort4) to `CarListing`.
- `pricing/`: the `PriceModel` interface, a scikit-learn baseline and a stub where the AutoPrice Radar model will plug in.
- `config.py` (settings from environment variables) and `wiring.py` (picks the price model).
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
