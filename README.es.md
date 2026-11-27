# AutoPrice Copilot

> 🚧 **En construcción.** Este repositorio se construye por fases. Hoy tiene el esquema de datos, un dataset de Hugging Face, un modelo de precio baseline, tres herramientas (incluida la búsqueda en documentos con citas), un agente en LangGraph con memoria y respaldo automático entre dos proveedores de LLM en vivo, comparados con una evaluación, un servidor MCP que expone las herramientas y adaptadores para cinco proveedores de LLM más, probados sin red con mocks.

AutoPrice Copilot será un asistente de IA que responde preguntas sobre autos seminuevos (precio justo, comparación con anuncios similares, dudas técnicas de modelos), pensado para el mercado mexicano. Está planeado como la capa conversacional de AutoPrice Radar, un proyecto aparte de ML para valuación de autos.

[Read in English](README.md)

## Qué existe hoy

- `schema.py`: `CarFeatures` (un auto sin su precio) y `CarListing` (características + precio), compartidos con AutoPrice Radar.
- `data/`: mapeo del dataset de Hugging Face [`vumichien/kagglex-cohort4`](https://huggingface.co/datasets/vumichien/kagglex-cohort4) a `CarListing`.
- `pricing/`: la interfaz `PriceModel`, un baseline con scikit-learn y un stub donde se conectará el modelo de AutoPrice Radar.
- `rag/`: chunking de documentos, embeddings locales (`sentence-transformers`, multilingüe) y un índice en ChromaDB, detrás de la interfaz `Retriever`.
- `tools/`: `estimate_price`, `search_similar_listings` y `search_docs`, implementadas una sola vez, con errores estructurados para el LLM. `search_docs` responde "no encontré" por debajo de un umbral de similitud calibrado en vez de devolver coincidencias débiles.
- `providers/`: `get_chat_model(provider)` devuelve un modelo de chat de LangChain para siete proveedores: **NVIDIA NIM** (Nemotron) y **Google Gemini**, probados en vivo, y **OpenAI**, **Anthropic Claude**, **Amazon Bedrock**, **Google Vertex AI** y **Azure AI Foundry**, probados solo con mocks. Ver [Proveedores de LLM](#proveedores-de-llm).
- `agent/`: un agente en **LangGraph** (4 nodos y 2 aristas condicionales) con memoria por sesión, reintentos con espera exponencial y respaldo automático al otro proveedor. Cuando los documentos no cubren la pregunta, el propio código responde "no sé", sin volver a preguntarle al LLM. Las citas las agrega el código.
- `evals/` y `src/autoprice_copilot/evals/`: 20 casos de evaluación (5 escritos por el dueño del proyecto) y las métricas, probadas sin internet. `scripts/run_evals.py` los corre contra los proveedores en vivo y genera [`docs/EVALS.md`](docs/EVALS.md).
- `mcp_server/`: un servidor **MCP** (SDK oficial `mcp`, stdio) que expone las mismas tres herramientas a cualquier cliente MCP, como Claude Code.
- `config.py` (configuración desde variables de entorno) y `wiring.py` (arma el modelo de precio, las herramientas, los modelos de chat y el agente).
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

## Preguntarle al agente en vivo

1. Copia `.env.example` a `.env` (guárdalo como UTF-8 **sin BOM**) y llena `NVIDIA_API_KEY` (build.nvidia.com) y `GOOGLE_API_KEY` (Google AI Studio). Usa cuentas gratuitas: sin método de pago en NVIDIA y un proyecto de Google **sin facturación**, para que un error nunca cueste dinero.
2. Descarga los datos, entrena el baseline y construye el índice de documentos (arriba).
3. Corre el set fijo de preguntas, tu propia pregunta o una conversación con memoria. Sin `--provider` responde `DEFAULT_PROVIDER` (Gemini, elegido por la evaluación) y, si falla, entra `FALLBACK_PROVIDER` (NVIDIA NIM); con `--provider X` se usa solo X:

```bash
uv run --env-file .env python scripts/ask.py --provider nvidia_nim
uv run --env-file .env python scripts/ask.py --provider gemini --pause 10 "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
uv run --env-file .env python scripts/ask.py --chat
```

Si copiaste tu `.env` antes de la fase 4, puede que todavía diga `DEFAULT_PROVIDER=nvidia_nim`: tu `.env` manda sobre los valores por defecto del código.

## Proveedores de LLM

El agente funciona con cualquiera de siete proveedores, que se eligen con `DEFAULT_PROVIDER` / `FALLBACK_PROVIDER` o con `scripts/ask.py --provider <nombre>`. Agregar uno fue un módulo adaptador nuevo y una línea en la factory, sin tocar las herramientas ni el agente.

| Proveedor | `<nombre>` | Cómo se probó |
|---|---|---|
| NVIDIA NIM | `nvidia_nim` | **En vivo** |
| Google Gemini | `gemini` | **En vivo** |
| OpenAI | `openai` | Mocks, con pruebas de cable |
| Anthropic Claude | `anthropic` | Mocks, con pruebas de cable |
| Amazon Bedrock | `bedrock` | Mocks, con pruebas de cable |
| Azure AI Foundry | `azure_foundry` | Mocks, con pruebas de cable |
| Google Vertex AI | `vertex` | Mocks, solo pruebas del adaptador (sin prueba de cable) |

Los cinco proveedores con mocks **nunca se llamaron en vivo**: ninguno tiene un nivel gratuito sin método de pago. Sus variables, credenciales, modelos de ejemplo y restricciones conocidas están en [`docs/PROVIDERS.md`](docs/PROVIDERS.md) (en inglés).

## Servidor MCP

Las mismas tres herramientas también se exponen como un **servidor MCP (Model Context Protocol)**, para que cualquier cliente MCP (Claude Code, un IDE) las pueda usar. Está hecho con `MCPServer` (antes FastMCP) del SDK oficial de Python `mcp`, habla por **stdio** (el cliente lo lanza como subproceso) y corre el mismo código de herramientas que el agente: solo cambia el envoltorio. **No necesita llaves de LLM**: el LLM lo pone el cliente.

| Herramienta | Qué devuelve |
|---|---|
| `estimate_price` | Precio estimado, rango mínimo-máximo, moneda y una nota sobre los datos |
| `search_similar_listings` | Los anuncios más cercanos, el número de coincidencias y su precio mediano |
| `search_docs` | Fragmentos de documentos con `title`, `document_id` y `section` para citar, o `found: false` |

Los resultados salen como JSON estructurado con un esquema de salida publicado; los fallos de una herramienta salen con `isError: true` y el `error_code` del proyecto. Las tres herramientas están anotadas como de solo lectura.

**Por MCP, las citas y el "no sé" dependen del cliente.** En el agente, el código agrega las fuentes y responde "no sé" por su cuenta. Por MCP, la respuesta la escribe el LLM del cliente: el servidor le entrega los datos para hacerlo (fuentes, `found: false` con una nota) e instrucciones cortas al conectarse.

Después de descargar los datos, entrenar el baseline y construir el índice (ver Instalación):

```bash
uv run python scripts/check_mcp_server.py   # lanza el servidor real por stdio y llama a cada herramienta, sin LLM
claude mcp add --scope local autoprice -e HF_HUB_OFFLINE=1 -- uv --directory <ruta-al-repo> run python -m autoprice_copilot.mcp_server
```

Luego abre Claude Code, revisa `/mcp` y pregunta, por ejemplo, "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?". `--scope local` guarda la configuración en tus ajustes de usuario, no en el repositorio. El servidor tarda unos 30 s en arrancar (carga PyTorch, el modelo de embeddings y Chroma), así que espera a que `/mcp` lo muestre conectado. **Limitación conocida:** Claude Code espera como máximo 30 s a que un servidor MCP conecte, y este servidor necesitó de 24 a 27 s en la prueba en vivo. 2 de las 6 corridas de una sola pregunta (`claude -p`) llegaron a ese límite, y las dos fueron la pregunta de comparación ("Muéstrame autos parecidos a un Honda Civic 2019 manual.", la primera corrida y su repetición; el límite depende del tiempo de arranque, no de la pregunta): Claude no tuvo herramientas y respondió con lo que él sabe, sin anuncios. Las otras 4 corridas usaron las herramientas, citaron los documentos, dijeron "no sé" cuando los documentos no tenían nada y dejaron los precios en USD. (#7)

**Problema conocido:** `search_similar_listings` empareja los modelos por palabras completas, así que "CX-5" también encuentra anuncios "CX-30 2.5 ..." (el "5" sale de "2.5"), y esos anuncios entran en la mediana de precio. Esa búsqueda viene de la fase 2 y está pendiente de corregir. (#6)

## Evaluación: NVIDIA NIM vs Gemini

```bash
uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
uv run python scripts/run_evals.py --report
```

Los mismos 20 casos, el mismo prompt, temperatura configurada en 0 y 3 repeticiones por proveedor, cada proveedor solo (sin respaldo). La regla de decisión se escribió antes de correrla. Resumen (las tablas completas, la revisión manual y los ejemplos están en [`docs/EVALS.md`](docs/EVALS.md)):

| Métrica | Gemini `gemini-3.5-flash-lite` | NVIDIA NIM Nemotron |
|---|---|---|
| Herramienta correcta | 98 % | 83 % |
| Argumentos válidos | 100 % | 93 % |
| Cita cuando correspondía | 100 % | 80 % |
| "No sé" correcto (con revisión manual) | 97 % | 95 % |
| Consistencia en 3 repeticiones | 90 % | 90 % |
| Latencia p50 / p95 | 5.9 s / 10.3 s | 3.6 s / 10.1 s |
| Errores de límite de uso | 0 | 0 |

**Decisión:** Gemini queda por defecto y NVIDIA NIM de respaldo, porque Gemini gana en calidad por más de 5 puntos (97.5 % contra 89.2 %). Lo que los números no dicen: en un caso Nemotron inventó un año y un kilometraje, en las 3 repeticiones ("el más nuevo" → 2024, 10 km), y rechazó algunas preguntas de autos como "fuera de tema". Gemini 3.5 Flash-Lite ignora la temperatura, así que su consistencia no se midió en las mismas condiciones. La primera corrida encontró dos bugs de código: no se ejecutaban las herramientas cuyo nombre llegaba con un espacio al inicio (lo mandaba Gemini), y los nombres con acento como "Huracán" no encontraban anuncios. Se arreglaron los dos y la evaluación se repitió; la corrida 1 está archivada en `evals/results/run-1/`.

### Probado en vivo y con mocks

| Componente | Cómo se probó |
|---|---|
| NVIDIA NIM, `nvidia/nemotron-3.5-lightning-30b-a3b` | **En vivo**: 11 preguntas fijas, una conversación de 3 turnos y dos corridas de la evaluación (60 turnos calificados cada una), 2026-11-25/26 |
| Google Gemini, `gemini-3.5-flash-lite` | **En vivo**: 11 preguntas fijas, una conversación de 3 turnos y dos corridas de la evaluación (60 turnos calificados cada una), 2026-11-25/26 |
| Respaldo automático entre proveedores | **En vivo** en una prueba forzada: un ID de modelo de NVIDIA que no existe dio 404 y respondió Gemini. Todos los caminos de reintento y respaldo también se prueban con mocks |
| Embeddings `intfloat/multilingual-e5-small` + ChromaDB | **En vivo** (local): índice de los documentos reales y calibración del umbral con 20 preguntas |
| Herramientas, citas, agente LangGraph, memoria, reintentos y respaldo, factory de proveedores, métricas de la evaluación | Pruebas automáticas con modelos de chat falsos (que también pueden fallar a propósito), un `sleep` falso y clases de SDK falsas (sin red ni llaves) |
| Adaptador de Chroma en las pruebas | ChromaDB real en una carpeta temporal con embeddings falsos (sin descargar el modelo) |
| Servidor MCP | **En vivo con Claude Code como cliente** (5 preguntas, 2026-11-26) y con `scripts/check_mcp_server.py` por stdio sobre los datos reales. Las pruebas automáticas usan el cliente MCP real, en memoria y por un subproceso stdio, con dobles de prueba detrás de las herramientas. Las métricas de la evaluación de arriba son del agente, no de MCP |
| OpenAI, Anthropic, Amazon Bedrock, Azure AI Foundry | **Solo mocks, nunca en vivo.** Pruebas del adaptador y pruebas de cable: un turno del agente con el SDK real contra un servidor HTTP falso (el `Stubber` de botocore para Bedrock), que revisan los esquemas de herramientas enviados, la llamada a herramienta interpretada, el resultado devuelto y un 429 reintentado |
| Google Vertex AI | **Solo mocks, nunca en vivo.** Solo pruebas del adaptador, sin prueba de cable: es el mismo SDK que Gemini (probado en vivo) con su backend de Vertex AI |

- **Por qué Nemotron y no DeepSeek:** NVIDIA retiró el endpoint gratuito de DeepSeek. El modelo es solo `NVIDIA_MODEL_ID`, así que volver a DeepSeek no requiere cambiar código.
- **Por qué Gemini 3.5 Flash-Lite:** el día de la prueba `gemini-3.8-flash` respondía 503 ("high demand"). Flash-Lite es gratuito, estable y soporta function calling. La página de precios de Google muestra los precios de pago de `gemini-3.8-flash` "through December 31, 2026"; conviene revisar el free tier después de esa fecha.
- **Free tier de Gemini y tus datos:** en el free tier Google puede usar las preguntas para mejorar sus productos. No envíes datos personales.
- **Limitación conocida:** el baseline devuelve un precio aunque la marca o el modelo no existan en los datos (los trata como faltantes), así que `estimate_price` no puede avisarle al LLM que el auto es desconocido. `search_similar_listings` sí lo dice (`total_matches = 0`).
- **Limitación conocida (RAG):** cuando el agente buscó en los documentos y no encontró nada, el propio código responde "no sé". Pero el código no puede obligar al LLM a buscar: en la evaluación, Nemotron rechazó dos preguntas de autos como "fuera de tema" sin buscar (ver `docs/EVALS.md`).
