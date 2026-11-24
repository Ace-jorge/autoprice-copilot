# AutoPrice Copilot

> 🚧 **Work in progress.** This repository is being built phase by phase. Only the project skeleton and the data schema exist today.

AutoPrice Copilot will be an AI assistant that answers questions about used cars (fair price, comparison with similar listings, technical questions about models), aimed at the Mexican market. It is planned as the conversational layer of AutoPrice Radar, a separate ML project for car valuation.

[Leer en español](README.es.md)

## What exists today

- `src/autoprice_copilot/schema.py`: the `CarListing` data model (Pydantic) with its validations and tests.
- Tooling: `uv`, `ruff`, `pytest` and a GitHub Actions CI that runs them on Python 3.11 and 3.12.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Copy `.env.example` to `.env` when later phases need API keys. No keys are needed to run the tests.
