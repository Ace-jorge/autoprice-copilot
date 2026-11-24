# AutoPrice Copilot

> 🚧 **En construcción.** Este repositorio se construye por fases. Hoy solo existen el esqueleto del proyecto y el esquema de datos.

AutoPrice Copilot será un asistente de IA que responde preguntas sobre autos seminuevos (precio justo, comparación con anuncios similares, dudas técnicas de modelos), pensado para el mercado mexicano. Está planeado como la capa conversacional de AutoPrice Radar, un proyecto aparte de ML para valuación de autos.

[Read in English](README.md)

## Qué existe hoy

- `src/autoprice_copilot/schema.py`: el modelo de datos `CarListing` (Pydantic) con sus validaciones y pruebas.
- Herramientas: `uv`, `ruff`, `pytest` y un CI en GitHub Actions que los corre en Python 3.11 y 3.12.

## Instalación

Requiere [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Copia `.env.example` a `.env` cuando las fases siguientes necesiten llaves de API. Para correr las pruebas no se necesita ninguna llave.
