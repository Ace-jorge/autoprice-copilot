# AutoPrice Copilot

> 🚧 **En construcción.** Este repositorio se construye por fases. Hoy tiene el esquema de datos, un dataset de Hugging Face, un modelo de precio baseline y tres herramientas que los LLM en vivo llaman con function calling, incluida la búsqueda en documentos (RAG) con citas.

AutoPrice Copilot será un asistente de IA que responde preguntas sobre autos seminuevos (precio justo, comparación con anuncios similares, dudas técnicas de modelos), pensado para el mercado mexicano. Está planeado como la capa conversacional de AutoPrice Radar, un proyecto aparte de ML para valuación de autos.

[Read in English](README.md)

## Qué existe hoy

- `schema.py`: `CarFeatures` (un auto sin su precio) y `CarListing` (características + precio), compartidos con AutoPrice Radar.
- `data/`: mapeo del dataset de Hugging Face [`vumichien/kagglex-cohort4`](https://huggingface.co/datasets/vumichien/kagglex-cohort4) a `CarListing`.
- `pricing/`: la interfaz `PriceModel`, un baseline con scikit-learn y un stub donde se conectará el modelo de AutoPrice Radar.
- `rag/`: chunking de documentos, embeddings locales (`sentence-transformers`, multilingüe) y un índice en ChromaDB, detrás de la interfaz `Retriever`.
- `tools/`: `estimate_price`, `search_similar_listings` y `search_docs`, implementadas una sola vez, con errores estructurados para el LLM. `search_docs` responde "no encontré" por debajo de un umbral de similitud calibrado en vez de devolver coincidencias débiles.
- `providers/`: `get_chat_model(provider)` devuelve un modelo de chat de LangChain para **NVIDIA NIM** (Nemotron) o **Google Gemini**.
- `agent/`: un ciclo mínimo y acotado de function calling, el prompt de sistema y las citas que el código agrega a cada respuesta con documentos (el agente con LangGraph llega en la fase 4).
- `config.py` (configuración desde variables de entorno) y `wiring.py` (arma el modelo de precio, las herramientas y el modelo de chat).
- CI en Python 3.11 y 3.12: `ruff`, `import-linter` (reglas de arquitectura) y `pytest`.

**Sobre los datos:** datos de EE.UU. como proxy; esquema listo para datos mexicanos de AutoPrice Radar. Los precios están en USD y nunca se convierten a pesos. La licencia (`apache-2.0`) es la que declara la ficha del dataset, y la ficha no documenta de dónde vienen los datos. Detalles, supuestos y métricas: [`docs/DATOS.md`](docs/DATOS.md).

**Sobre los documentos:** los 27 documentos en español de `data_docs/` (trámites de compra en México, inspección, mantenimiento, conceptos técnicos) son **de elaboración propia**, con fines de demostración: ningún dataset de reseñas o fichas de autos en Hugging Face tenía una licencia confiable. No incluyen fichas técnicas de modelos ni cifras, así que preguntas como "¿cuántos caballos tiene el modelo X?" se responden con "no sé".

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

Construir el índice de documentos (la primera vez descarga el modelo de embeddings, unos 470 MB, a la caché de Hugging Face fuera del repo; no necesita llaves):

```bash
uv run python scripts/build_index.py
uv run python scripts/check_retrieval.py   # opcional: puntuaciones para calibrar RAG_MIN_SCORE
```

La configuración se lee solo de variables de entorno (ver `.env.example`). Para usar un archivo `.env` local: `uv run --env-file .env <comando>`. Para correr las pruebas no se necesita ninguna llave.

## Preguntarle a un LLM en vivo (function calling)

1. Copia `.env.example` a `.env` (guárdalo como UTF-8 **sin BOM**) y llena `NVIDIA_API_KEY` (build.nvidia.com) y `GOOGLE_API_KEY` (Google AI Studio). Usa cuentas gratuitas: sin método de pago en NVIDIA y un proyecto de Google **sin facturación**, para que un error nunca cueste dinero.
2. Descarga los datos, entrena el baseline y construye el índice de documentos (arriba).
3. Corre el set fijo de preguntas, o tu propia pregunta:

```bash
uv run --env-file .env python scripts/ask.py --provider nvidia_nim
uv run --env-file .env python scripts/ask.py --provider gemini --pause 5 "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
```

### Probado en vivo y con mocks

| Componente | Cómo se probó |
|---|---|
| NVIDIA NIM, `nvidia/nemotron-3.5-lightning-30b-a3b` | **En vivo**, 2026-11-24 (11 preguntas fijas, 5 sobre documentos) |
| Google Gemini, `gemini-3.5-flash-lite` | **En vivo**, 2026-11-24 (11 preguntas fijas, 5 sobre documentos) |
| Embeddings `intfloat/multilingual-e5-small` + ChromaDB | **En vivo** (local): índice de los documentos reales y calibración del umbral con 20 preguntas |
| Herramientas, citas, ciclo de function calling, factory de proveedores | Pruebas automáticas con un modelo de chat falso y clases de SDK falsas (sin red ni llaves) |
| Adaptador de Chroma en las pruebas | ChromaDB real en una carpeta temporal con embeddings falsos (sin descargar el modelo) |

- **Por qué Nemotron y no DeepSeek:** NVIDIA retiró el endpoint gratuito de DeepSeek. El modelo es solo `NVIDIA_MODEL_ID`, así que volver a DeepSeek no requiere cambiar código.
- **Por qué Gemini 3.5 Flash-Lite:** el día de la prueba `gemini-3.8-flash` respondía 503 ("high demand"). Flash-Lite es gratuito, estable y soporta function calling. La página de precios de Google muestra los precios de pago de `gemini-3.8-flash` "through December 31, 2026"; conviene revisar el free tier después de esa fecha.
- **Free tier de Gemini y tus datos:** en el free tier Google puede usar las preguntas para mejorar sus productos. No envíes datos personales.
- **Limitación conocida:** el baseline devuelve un precio aunque la marca o el modelo no existan en los datos (los trata como faltantes), así que `estimate_price` no puede avisarle al LLM que el auto es desconocido. `search_similar_listings` sí lo dice (`total_matches = 0`).
- **Limitación conocida (RAG):** el código garantiza que se descartan las coincidencias débiles y que se citan las fuentes, pero no que el LLM obedezca `found: false` ni que llame a `search_docs`. En la prueba en vivo, Nemotron contestó la pregunta de la CVT con su propio conocimiento, sin llamar a la herramienta. Esto se mide en la evaluación de la fase 4.
