# AutoPrice Copilot

> 🚧 **En construcción.** Este repositorio se construye por fases. Hoy tiene el esquema de datos, un dataset descargado de Hugging Face y un modelo de precio baseline.

AutoPrice Copilot será un asistente de IA que responde preguntas sobre autos seminuevos (precio justo, comparación con anuncios similares, dudas técnicas de modelos), pensado para el mercado mexicano. Está planeado como la capa conversacional de AutoPrice Radar, un proyecto aparte de ML para valuación de autos.

[Read in English](README.md)

## Qué existe hoy

- `schema.py`: `CarFeatures` (un auto sin su precio) y `CarListing` (características + precio), compartidos con AutoPrice Radar.
- `data/`: mapeo del dataset de Hugging Face [`vumichien/kagglex-cohort4`](https://huggingface.co/datasets/vumichien/kagglex-cohort4) a `CarListing`.
- `pricing/`: la interfaz `PriceModel`, un baseline con scikit-learn y un stub donde se conectará el modelo de AutoPrice Radar.
- `config.py` (configuración desde variables de entorno) y `wiring.py` (elige el modelo de precio).
- CI en Python 3.11 y 3.12: `ruff`, `import-linter` (reglas de arquitectura) y `pytest`.

**Sobre los datos:** datos de EE.UU. como proxy; esquema listo para datos mexicanos de AutoPrice Radar. Los precios están en USD y nunca se convierten a pesos. La licencia (`apache-2.0`) es la que declara la ficha del dataset, y la ficha no documenta de dónde vienen los datos. Detalles, supuestos y métricas: [`docs/DATOS.md`](docs/DATOS.md).

## Instalación

Requiere [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
```

Descargar los datos y entrenar el baseline (necesita internet, no necesita llaves):

```bash
uv run python scripts/download_data.py
uv run python scripts/train_price_model.py
```

La configuración se lee solo de variables de entorno (ver `.env.example`). Para usar un archivo `.env` local: `uv run --env-file .env <comando>`. Para correr las pruebas no se necesita ninguna llave.
