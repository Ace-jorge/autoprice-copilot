# AutoPrice Copilot — Especificación del proyecto

> Fuente de verdad para los tres agentes (desarrollador, revisor y coordinador). Solo el usuario la modifica.

## Objetivo del proyecto

Construir un asistente de IA que responda preguntas sobre autos seminuevos (precio justo, comparación con autos similares, dudas técnicas de modelos), pensado para el mercado mexicano. Debe cubrir **de forma mínima pero funcional y defendible** este stack que piden vacantes de AI Engineer:

Python · LLMs · Function Calling · RAG · Vector Database · AI Agents / Agentic AI · LangGraph · MCP (Model Context Protocol) · OpenAI · Anthropic Claude · Google Gemini · Amazon Bedrock · Google Vertex AI · Azure AI Foundry · NVIDIA NIM (DeepSeek)

"Mínimo" significa: cada tecnología se usa de verdad en un flujo que funciona y tiene pruebas. No significa poner código muerto para que aparezca el nombre de la tecnología.

Este proyecto es la futura **capa conversacional de AutoPrice Radar**, un proyecto aparte de ML para valuación de autos que todavía no tiene datos ni modelo. Por eso todo lo que dependa de datos o del modelo de precio debe ser **intercambiable** (ver "Esquema de datos" e "Interfaz del modelo de precio").

## Restricciones (no negociables)

1. **Costo cero.**
   - **Dos LLM en vivo que compiten entre sí: DeepSeek vía NVIDIA y Google Gemini (free tier).** Hasta la Fase 4 el proveedor por defecto es DeepSeek. En la Fase 4 se decide cuál queda por defecto según los resultados de la evaluación (ver "Comparación de proveedores").
   - **DeepSeek vía NVIDIA** (build.nvidia.com, endpoint gratuito, API compatible con OpenAI en `https://integrate.api.nvidia.com/v1`, variable `NVIDIA_API_KEY`). Usa `langchain-nvidia-ai-endpoints` (`ChatNVIDIA`) o `ChatOpenAI` con `base_url`. Antes de fijar el modelo, **verifica en build.nvidia.com** cuál DeepSeek está como "Free Endpoint" y soporta tool calling (por ejemplo `deepseek-ai/deepseek-v3.1-terminus` o `deepseek-ai/deepseek-v3.2`). **No uses variantes "Speciale"**, porque no soportan tool calling. El ID del modelo va en configuración, nunca fijo en el código.
   - **Google Gemini (free tier)**: verifica en la documentación oficial de Google qué modelo Gemini con tool calling está hoy en el free tier y ponlo en configuración.
   - Los embeddings se hacen **en local** (`sentence-transformers`, un modelo multilingüe porque las preguntas son en español).
   - Los demás proveedores (OpenAI, Anthropic, Bedrock, Vertex AI, Azure AI Foundry) se implementan como adaptadores configurables y se prueban con **mocks**.
   - El README dice con honestidad qué se probó en vivo y qué no.
2. **Datos de Hugging Face, descargados por script.**
   - `scripts/download_data.py` descarga con la librería `datasets` y transforma al esquema del proyecto. **Los datos no se suben a git** (`data/` va en `.gitignore`).
   - Busca en Hugging Face el mejor dataset tabular de autos usados con estos criterios, en orden: (a) que la licencia permita su uso; (b) que sea de México o LatAm, si existe; (c) que tenga marca, modelo, año, kilometraje, transmisión y precio; (d) que tenga al menos varios miles de filas. Candidato si no hay nada mejor: `vumichien/kagglex-cohort4` (EE.UU., precios en USD; **revisa su licencia y su origen en la ficha del dataset** antes de usarlo).
   - Si el dataset no es mexicano, **no conviertas los precios a pesos ni inventes ciudades mexicanas**. Se usa como proxy con su moneda real (`currency = "USD"`), y el README lo dice con claridad: "datos de EE.UU. como proxy; esquema listo para datos mexicanos de AutoPrice Radar".
   - Para el RAG busca también en Hugging Face un dataset de reseñas o fichas técnicas de autos con licencia compatible. Si no hay uno adecuado, escribe unos 25 documentos propios en `data_docs/` (estos sí van en git) y di en el README que son de elaboración propia.
   - Registra en `docs/DATOS.md`: dataset usado, URL, licencia, número de filas, columnas originales y cómo se mapearon al esquema.
3. **Nada de secretos en git.** Las llaves van en `.env` (en `.gitignore`) y se incluye un `.env.example`.
4. **Las pruebas corren sin internet ni llaves.** El LLM y la descarga de datos se mockean, con un dataset mini de prueba en `tests/fixtures/`. El CI de GitHub Actions las ejecuta.
5. **Una fase a la vez.** No empiezas una fase sin un `03-decision.md` del coordinador que lo autorice.
6. **El dueño del proyecto tiene que poder explicarlo en una entrevista.** Cada fase termina con una explicación en español, para alguien que apenas está aprendiendo estos temas.

## Esquema de datos (compartido con AutoPrice Radar)

En `src/autoprice_copilot/schema.py` se definen dos modelos Pydantic: las características del auto (la entrada del modelo de precio, sin precio) y el anuncio completo (características + precio, para entrenar y para buscar similares).

**`CarFeatures`**: lo que se sabe de un auto **sin conocer su precio**.

| campo | tipo | obligatorio | nota |
|---|---|---|---|
| `make` (marca) | str | sí | |
| `model` (modelo) | str | sí | |
| `version` | str | no | |
| `year` (año) | int | sí | |
| `mileage_km` (kilometraje) | int | sí | si el origen viene en millas, convierte y documenta la conversión |
| `transmission` | str | sí | normalizado: `manual` / `automatic` / `other` |
| `fuel_type` | str | no | |
| `city` | str | no | no se inventa |
| `cosmetic_condition` (estado estético) | str | no | reservado para Radar; puede quedar vacío |

**`CarListing(CarFeatures)`**: un anuncio real, que **hereda** todos los campos de `CarFeatures` y agrega:

| campo | tipo | obligatorio | nota |
|---|---|---|---|
| `price` | float | sí | > 0 |
| `currency` | str | sí | `"USD"` o `"MXN"`, el que traiga el origen |
| `source` | str | sí | id del dataset de origen |

Cómo se usa cada uno:

- El **dataset** se mapea a `CarListing`: con él se entrena el modelo de precio y se buscan autos similares.
- `estimate_price` y `PriceModel` reciben **`CarFeatures`**, porque se usan justo cuando no se conoce el precio.
- Un `CarListing` también es un `CarFeatures` (herencia), así que se puede estimar el precio de un anuncio real para comparar estimado contra precio pedido.

Toda la app trabaja solo con estos dos modelos, nunca con columnas crudas del dataset. Cambiar de fuente de datos = escribir un nuevo mapeo, nada más.

## Interfaz del modelo de precio (intercambiable)

En `src/autoprice_copilot/pricing/`:

- Un `Protocol` llamado `PriceModel` con el método `estimate(features: CarFeatures) -> PriceEstimate`. `PriceEstimate` incluye precio estimado, rango (mínimo y máximo), moneda y `model_name`.
- `BaselinePriceModel`: regresión con scikit-learn **entrenada con `CarListing`** del dataset de HF (X = campos de `CarFeatures`, y = `price`). Guarda métricas (MAE, R²) en `docs/DATOS.md`. La moneda de `PriceEstimate` es la de los datos con que se entrenó.
- `AutoPriceRadarModel`: stub documentado que lanza `NotImplementedError` con un mensaje claro. Es el punto donde después se conecta el modelo real de Radar.
- Se elige por configuración (`PRICE_MODEL=baseline`). Las tools y el agente dependen solo del `Protocol`.

## Calidad de respuestas (enfoque empresarial)

- **Citas obligatorias en RAG:** cada respuesta que use documentos incluye las fuentes (documento y fragmento). El retriever devuelve metadatos y el agente los muestra.
- **"No sé" antes que inventar:** si el retriever no encuentra nada relevante (umbral de similitud configurable) o las tools fallan, el agente lo dice. No inventa precios ni especificaciones. Esto se prueba con pruebas automáticas.
- **Evaluación:** en `evals/preguntas.yaml` van de 15 a 20 preguntas con lo que se espera: qué tool debía usarse, si debía citar fuente y si debía responder "no sé". `scripts/run_evals.py` las corre contra el LLM real y genera `docs/EVALS.md` con aciertos por categoría. No corre en CI porque necesita llaves.

## Comparación de proveedores (DeepSeek vs Gemini)

- `scripts/run_evals.py --providers nvidia_deepseek,gemini` corre **las mismas preguntas, con el mismo prompt de sistema y la misma temperatura (0)** contra ambos proveedores. Cada pregunta se repite 3 veces para medir consistencia.
- Métricas por proveedor:
  - % de herramienta correcta elegida
  - % de llamadas a herramientas con argumentos válidos (que pasan la validación del esquema)
  - % de respuestas con cita cuando correspondía
  - % de "no sé" correcto (ni inventó ni se negó sin razón)
  - Consistencia entre las 3 repeticiones
  - Latencia p50 y p95
  - Errores de límite de uso (rate limit) y otros errores de API
  - Calidad del español (revisión manual de 5 respuestas, documentada)
- Resultado en `docs/EVALS.md`: tabla comparativa, 2 o 3 ejemplos concretos donde difieren y una **decisión justificada** de cuál queda por defecto (`DEFAULT_PROVIDER` en configuración). El otro queda como respaldo automático si el primero falla o llega a su límite.
- Si un proveedor falla por límite de uso, el script reintenta con espera y registra el error. No cuenta como respuesta incorrecta, pero sí se reporta.

## Stack técnico

- Python 3.11+, `uv` para dependencias, `ruff` para lint, `pytest` para pruebas e `import-linter` para verificar las reglas de dependencia
- LangChain (modelos de chat y utilidades) + **LangGraph** para el agente
- **ChromaDB** en local como base de datos vectorial
- `scikit-learn` para el modelo de precio baseline
- `datasets` (Hugging Face) para descargar datos
- **MCP**: SDK oficial de Python (`mcp`, con FastMCP)
- FastAPI para la API y Streamlit para una demo mínima
- Docker (un `Dockerfile`)
- Código, nombres y comentarios en **inglés**. Docs de flujo y explicaciones en **español**. `README.md` en inglés y `README.es.md` en español.

## Arquitectura objetivo

```
src/autoprice_copilot/
  schema.py       # CarFeatures y CarListing (esquema compartido con Radar)
  config.py       # Settings (pydantic-settings) leídas de variables de entorno
  wiring.py       # composition root: arma las implementaciones concretas según config y las inyecta
  data/           # mapeos dataset HF -> CarListing
  pricing/        # PriceModel (Protocol), BaselinePriceModel, AutoPriceRadarModel (stub)
  providers/      # factory get_chat_model(provider): nvidia_deepseek (live), gemini (live), openai, anthropic, bedrock, vertex, azure_foundry; DEFAULT_PROVIDER + fallback
  rag/            # ingesta (chunking + embeddings locales), retriever sobre Chroma con metadatos para citas
  tools/          # estimate_price, search_similar_listings, search_docs (function calling)
  agent/          # grafo LangGraph: decide herramienta -> ejecuta -> responde (con citas o "no sé"), memoria por sesión
  mcp_server/     # servidor MCP que expone las mismas tools
  api/            # FastAPI: POST /chat
app/streamlit_app.py
scripts/download_data.py
scripts/run_evals.py
evals/preguntas.yaml
tests/
docs/PROYECTO.md  docs/DATOS.md  docs/EVALS.md
docs/flujo/       # comunicación entre agentes
docs/explicaciones/
```

## Arquitectura y principios de diseño

### Estilo: capas con puertos y adaptadores ("hexagonal ligera")

El núcleo (las tools) no depende de nada externo. El LLM, el dataset, Chroma y el modelo de precio se conectan a través de interfaces (puertos) con implementaciones intercambiables (adaptadores).

```
 Entradas:   agent/   mcp_server/   api/   app/streamlit_app.py
                \          |         |          /
                 +---------+----+----+---------+
                                v
 Núcleo:                     tools/          (una sola implementación de cada tool)
                                |  depende solo de puertos
              +-----------------+-----------------+
              v                 v                 v
 Puertos:  PriceModel      get_chat_model()    Retriever
 Adaptad.: Baseline,       DeepSeek, Gemini,   Chroma
           Radar (stub)    OpenAI, Claude...
```

- **Puertos:** `PriceModel` (Protocol en `pricing/`), `Retriever` (Protocol en `rag/`) y la factory `get_chat_model()` (en `providers/`, devuelve un `BaseChatModel` de `langchain_core`).
- **Adaptadores:** `BaselinePriceModel`, `AutoPriceRadarModel`, cada proveedor de LLM y el retriever sobre Chroma.
- **Composition root:** `wiring.py` es el único lugar que decide qué implementación concreta se usa (según `config.py`) y la inyecta. Las tools reciben sus dependencias por parámetro o constructor; no las crean ni las importan concretas. Esto es lo que permite probar con mocks.
- **No se usa Clean Architecture completa** (entidades, casos de uso, repositorios, presentadores): para este tamaño serían capas vacías que solo pasan datos. Viola KISS.

### Reglas de dependencia (obligatorias)

| Módulo | Puede importar del proyecto | No puede importar |
|---|---|---|
| `schema.py`, `config.py` | nada del proyecto | — |
| `data/`, `pricing/`, `rag/`, `providers/` | `schema`, `config` | entre sí, ni nada de las capas de arriba |
| `tools/` | `schema`, `config` y los **puertos** de `pricing/` y `rag/` | adaptadores concretos, `agent/`, `api/`, `mcp_server/`, `wiring` |
| `agent/` | `tools/`, `providers/`, `schema`, `config` | `api/`, `mcp_server/` |
| `wiring.py` | cualquier módulo de `src/` | `api/`, `mcp_server/`, `app/` |
| `api/`, `mcp_server/`, `app/` | `agent/`, `tools/`, `wiring`, `schema`, `config` | entre sí |

Librerías externas confinadas a su adaptador:

- SDKs de proveedores (`langchain_nvidia_ai_endpoints`, `langchain_google_genai`, `langchain_openai`, `langchain_anthropic`, `langchain_aws`, `langchain_google_vertexai`, `langchain_azure_ai`): solo en `providers/`.
- `chromadb` y `sentence_transformers`: solo en `rag/`.
- `sklearn`: solo en `pricing/`.
- `datasets` (Hugging Face): solo en `data/` y `scripts/`.
- Columnas crudas del dataset: solo en `data/`.

Estas reglas **se verifican automáticamente** con `import-linter` (contratos en `pyproject.toml`), que corre en CI junto con `ruff` y `pytest`.

### Principios

| Principio | Cómo se aplica aquí |
|---|---|
| **KISS** | La solución más simple que cumpla la fase. Sin capas, patrones ni abstracciones que no se usen hoy. Si una regla de esta sección complica el código, gana KISS y se documenta la excepción en "Decisiones técnicas" del plan |
| **DRY** | Cada tool se implementa una vez y la usan el agente, MCP y la API. El esquema se define una sola vez en `schema.py`. Los prompts de sistema viven en un solo archivo. Pero no se fuerza DRY con abstracciones prematuras: duplicar 3 líneas es mejor que una abstracción confusa |
| **YAGNI** | Nada "por si acaso": el stub de Radar no se implementa hasta que exista el modelo; no se agregan proveedores, endpoints ni opciones fuera de la fase |
| **SOLID: S** | Un módulo, una responsabilidad: `rag/` recupera, `pricing/` estima, `providers/` crea modelos, `tools/` orquesta, `agent/` decide |
| **SOLID: O** | Agregar un proveedor o un modelo de precio = un adaptador nuevo, sin modificar `tools/` ni `agent/` |
| **SOLID: L** | Cualquier implementación de `PriceModel` o `Retriever` debe poder sustituir a otra sin que las tools lo noten (mismo contrato, mismos errores) |
| **SOLID: I** | Interfaces pequeñas: `PriceModel` tiene un método (`estimate`), `Retriever` uno (`search`) |
| **SOLID: D** | Las tools dependen de los puertos, no de las implementaciones. `wiring.py` inyecta las concretas |
| **Separación de responsabilidades** | Mapeo de datos en `data/`, lógica en `tools/`, decisión en `agent/`, entrega en `api/`/`mcp_server/`/`app/` |
| **Configuración sobre código** | Proveedor, IDs de modelos, umbrales y rutas en `config.py` (desde variables de entorno), nunca fijos en el código |

### Clean code (reglas concretas)

- Type hints en todo el código de `src/`. Los modelos de datos son Pydantic.
- Nombres descriptivos en inglés. Nada de abreviaturas crípticas (`df2`, `tmp`, `x1`).
- Funciones cortas y de un solo propósito. Como guía, ~30 líneas: si pasa de eso, probablemente hace dos cosas.
- Sin números ni strings mágicos: constantes con nombre o `config.py`.
- Errores explícitos: excepciones propias del proyecto (por ejemplo, `PriceModelNotAvailableError`), nunca `except Exception: pass`. Cuando una tool falla, le devuelve al LLM un error estructurado y entendible, no un traceback.
- `logging`, no `print`, en `src/`.
- Comentarios solo para explicar el **por qué**, no el qué. Docstrings en funciones y clases públicas.
- Pruebas legibles, con estructura arrange-act-assert y nombres que describen el comportamiento (`test_estimate_price_returns_range_in_training_currency`). Los mocks van en los puertos, no dentro de la lógica.

## Fases

| Fase | Entregable | Tecnologías que cubre |
|---|---|---|
| 0 | Esqueleto, uv, ruff, pytest, CI, `.env.example`, `CLAUDE.md` del proyecto, `schema.py` | Python |
| 1 | Ajustar `schema.py` a `CarFeatures` + `CarListing` (si la fase 0 solo creó `CarListing`) + `config.py` y `wiring.py` si no existen + contratos de `import-linter` en CI + `download_data.py` + mapeo a `CarListing` + `docs/DATOS.md` + `PriceModel` (recibe `CarFeatures`) y baseline con métricas | Datos (Hugging Face), ML |
| 2 | Tools `estimate_price` y `search_similar_listings` con **function calling**, funcionando con **ambos** proveedores en vivo (DeepSeek vía NVIDIA y Gemini) a través de la misma factory | LLMs, Function Calling, NVIDIA NIM, Gemini |
| 3 | RAG: ingesta, embeddings locales, Chroma, tool `search_docs` con citas y umbral de "no sé" | RAG, Vector DB |
| 4 | Agente en LangGraph con memoria y respaldo automático entre proveedores + `evals/` + `run_evals.py` + **comparación DeepSeek vs Gemini** + decisión del proveedor por defecto en `docs/EVALS.md` | LangGraph, AI Agents, Agentic AI, evaluación de LLMs |
| 5 | Servidor MCP con las tools, probado desde Claude Desktop o Claude Code como cliente | MCP |
| 6 | Adaptadores OpenAI, Anthropic, Bedrock, Vertex AI y Azure AI Foundry + pruebas con mocks + guía de configuración por proveedor | Multi-proveedor |
| 7 | FastAPI + Streamlit + Docker + README final con diagrama (Mermaid), tabla "probado en vivo / con mock", resultados de evals y GIF de la demo | Entrega |
