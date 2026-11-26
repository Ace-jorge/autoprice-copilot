# Fase 3 — Implementación: RAG con embeddings locales, Chroma y `search_docs` con citas

> Autor: desarrollador (Claude Code). Rama `fase-3-rag`.
> Aplica `docs/flujo/fase-3/01-plan.md` con los cambios de `docs/flujo/fase-3/03-decision.md` (instrucciones 1 a 17).
> Rutas locales escritas como `<ruta-al-repo>`.

## 1. Qué hice

El asistente ya responde **dudas técnicas y de compra con documentos**, cita la fuente en código y dice "no sé" cuando los documentos no cubren la pregunta.

| Pieza | Archivos | Qué hace |
|---|---|---|
| Corpus | `data_docs/*.md` (27) | Documentos propios en español, sin cifras, URLs, normas ni fichas de modelos. Nota de elaboración propia al final, después de `---` |
| Puerto | `rag/base.py` | `Retriever` (un método, `search`), `RetrievedChunk` (con `chunk_index`), `RetrieverNotAvailableError` y `Embedder` (interno de `rag/`) |
| Chunking | `rag/documents.py` | `load_chunks` lee `sorted(glob("*.md"))`, corta por `## ` y junta párrafos hasta 1000 caracteres. Descarta el pie después del último `---`. El texto antes del primer `## ` queda con `section=""` |
| Embeddings | `rag/embeddings.py` | `SentenceTransformerEmbedder`: modelo con revisión fijada, prefijos `query: ` / `passage: `, vectores normalizados y devueltos como `list[float]` |
| Índice | `rag/chroma_store.py` | `build_index` (calcula los embeddings **antes** de borrar la colección) y `ChromaRetriever` (revisa que la carpeta exista antes de abrir Chroma; índice vacío o de otro modelo → error; `n_results=min(top_k, count)`; puntuación acotada a [−1, 1]) |
| Tool | `tools/docs.py`, `tools/models.py`, `tools/langchain_tools.py` | `search_docs` con el umbral: `score >= RAG_MIN_SCORE` o `found=False` con una `note`. `DocumentSource: TypeAlias = RetrievedChunk`, `docs_unavailable` y las constantes de los nombres de las tres tools |
| Citas | `agent/citations.py`, `agent/tool_calling.py` | `collect_sources` (solo `search_docs`, deduplica por `(document_id, chunk_index)`, ignora un `ToolError` capturando **solo** `ValidationError`) y `append_sources` (omite la sección vacía, aplana espacios y recorta a 200 caracteres). Se agregan solo si `completed=True` |
| Prompt | `agent/prompts.py` | Cuándo usar `search_docs`, responder solo con los fragmentos, qué hacer con `found: false`, no escribir la lista de fuentes |
| Wiring | `wiring.py` | `build_embedder`, `build_retriever` y `build_tools` con la tercera tool. Sin índice, falla al arrancar con el comando que hay que correr |
| Config | `config.py`, `.env.example` | 9 variables nuevas. Prefijos entre comillas dobles en `.env.example` |
| Scripts | `scripts/build_index.py`, `scripts/check_retrieval.py`, `scripts/ask.py` | Ingesta, calibración del umbral y 5 preguntas nuevas en vivo, con varias combinaciones de tools aceptadas e impresión de las fuentes |
| Dependencias | `pyproject.toml`, `uv.lock` | `chromadb`, `sentence-transformers` y `torch` **directo** desde el índice de CPU |
| CI | `.github/workflows/ci.yml` | `HF_HUB_OFFLINE: "1"` |
| Contratos | `pyproject.toml` | 13 contratos (11 ampliados con `rag` + 2 nuevos: `chromadb` y `sentence_transformers`/`torch`) |
| Docs | `docs/DATOS.md`, `README.md`, `README.es.md`, `docs/explicaciones/fase-3.md` | Sección "Documentos del RAG" con la calibración, qué se probó en vivo y la explicación de la fase |

**Pruebas nuevas (54):** `test_rag_documents.py` 12, `test_rag_embeddings.py` 4, `test_rag_chroma_store.py` 14, `test_tools_docs.py` 5, `test_agent_citations.py` 6, más `test_config.py` +5 (dos pruebas y tres casos de rango), `test_tools_langchain.py` +3, `test_agent_tool_calling.py` +3 y `test_wiring.py` +2. **183 → 237.**

## 2. Documentos del corpus: **pido que los leas antes del merge**

Son 27 páginas cortas en español. Las escribí yo (un LLM), así que pueden tener errores, y tú tienes que poder defenderlas en una entrevista. **El coordinador va a verificar en `06-veredicto.md` que confirmaste que los leíste.**

| Archivo | Título |
|---|---|
| `baterias-hibridos-electricos.md` | Baterías de híbridos y eléctricos usados |
| `cambio-de-propietario.md` | Cambio de propietario y placas |
| `como-leer-estimado-autoprice.md` | Cómo leer el estimado de AutoPrice Copilot |
| `contrato-compraventa.md` | Contrato de compraventa entre particulares |
| `depreciacion.md` | Depreciación de un auto |
| `documentos-seminuevo.md` | Documentos que debe tener un auto seminuevo |
| `escaner-obd2.md` | Revisión con escáner OBD-II |
| `factura-y-refacturacion.md` | Factura original, endosos y refacturación |
| `guia-pickup.md` | Qué revisar en una pickup usada |
| `guia-sedan-compacto.md` | Qué revisar en un sedán compacto usado |
| `guia-suv.md` | Qué revisar en una SUV usada |
| `inspeccion-exterior-interior.md` | Revisión exterior e interior de un auto usado |
| `kilometraje-alterado.md` | Cómo detectar un kilometraje alterado |
| `llantas.md` | Llantas: desgaste, antigüedad y qué revelan |
| `mantenimiento-preventivo.md` | Mantenimiento preventivo por kilometraje |
| `negociacion.md` | Cómo negociar el precio de un auto usado |
| `pagos-seguros-y-fraudes.md` | Pagos seguros y fraudes comunes |
| `potencia-y-torque.md` | Qué significan potencia y torque |
| `prueba-de-manejo.md` | Prueba de manejo: qué revisar |
| `que-mueve-el-precio.md` | Qué mueve el precio de un auto seminuevo |
| `repuve-consulta.md` | Consulta en el REPUVE |
| `seguro-responsabilidad-civil.md` | Seguro de auto y responsabilidad civil |
| `senales-choque-inundacion.md` | Señales de choque o inundación |
| `tipos-de-combustible.md` | Gasolina, diésel e híbridos |
| `tipos-de-traccion.md` | Tracción delantera, trasera e integral |
| `tipos-de-transmision.md` | Tipos de transmisión: manual, automática, CVT y doble embrague |
| `verificacion-vehicular.md` | Verificación vehicular |

Comprobaciones automáticas sobre el corpus: ningún archivo tiene URLs, "NOM" ni "artículo"; los únicos dígitos que aparecen son el nombre "4x4" (tracción), y el pie de elaboración propia está en los 27 archivos y en ningún fragmento indexado (prueba `test_repository_documents_are_valid_and_carry_the_own_work_note`).

## 3. Qué cambió respecto al plan y por qué

| # | Cambio | Por qué |
|---|---|---|
| D1 | **27 documentos** en vez de ~25 (4 de precio en lugar de 3: agregué `negociacion.md`) | La negociación es una duda frecuente al comprar y cabe dentro de las reglas (sin cifras). |
| D2 | **`RAG_MIN_SCORE = 0.85`** (el plan proponía 0.80 provisional) | Es el resultado de la calibración (sección 7). Con 0.80, 3 de 8 preguntas sin respuesta pasaban. |
| D3 | La regla para elegir el umbral es el **punto medio del hueco** si los grupos no se enciman, y "justo arriba de la pregunta sin respuesta más alta" si se enciman | Mi primera versión elegía el umbral más estricto con 20/20 aciertos (0.871), que queda pegado a la pregunta con respuesta más baja y sin margen. El punto medio deja margen hacia los dos lados. Si se enciman, gana "no sé", como pide la decisión. |
| D4 | `agent/citations.py` define un `Protocol` `ToolOutput` (`name`, `output`) en lugar de importar `ToolCallRecord` | `ToolCallRecord` vive en `tool_calling.py`, que importa `citations.py`: importarlo de vuelta sería un ciclo. El Protocol describe solo lo que las citas necesitan. |
| D5 | `build_index([])` lanza `ValueError` | Un índice vacío es un índice roto (instrucción 8). Es mejor no crearlo. |
| D6 | `split_document(file_name, markdown, max_chars)` es pública | Permite probar el chunking sin escribir archivos. `load_chunks` la usa. |
| D7 | `show_progress_bar=False` en el embedder; los scripts dejan la raíz del log en `WARNING` | La barra de progreso y el log HTTP de la descarga del modelo tapaban la salida útil. |
| D8 | En el prompt, "You may call both tools…" pasó a "You may combine tools when the user asks several things at once." | Ahora hay tres tools. Las pruebas de la fase 2 siguen pasando sin cambios en lo que verifican (instrucción 12). |
| D9 | La prueba "importar `rag.base` y `rag.chroma_store` no carga `torch`" está en `test_rag_chroma_store.py`, no en `test_rag_embeddings.py` | Necesita `chroma_store`. Así el commit del embedder queda en verde por sí solo. |
| D10 | Dos commits intermedios (`55e8b41`, `637d144`) quedaron con una línea en blanco de más al final de un archivo (`ruff format --check` fallaría en ellos) | Lo corregí en los commits siguientes sin reescribir el historial. El estado final y cada push pasan `ruff format --check`. |

## 4. Dependencias: `torch` solo de CPU (instrucción 1)

**(a) Entrada de `torch` en `uv.lock`:** hay dos entradas, la de PyPI solo para macOS y la del índice de CPU para el resto.

```
name = "torch"
version = "2.15.0"
source = { registry = "https://pypi.org/simple" }
resolution-markers = [ ... "sys_platform == 'darwin'" ... ]

name = "torch"
version = "2.15.0+cpu"
source = { registry = "https://download.pytorch.org/whl/cpu" }
    { url = "https://download-r2.pytorch.org/whl/cpu/torch-2.15.0%2Bcpu-cp311-cp311-manylinux_2_28_x86_64.whl"
    { url = "https://download-r2.pytorch.org/whl/cpu/torch-2.15.0%2Bcpu-cp311-cp311-win_amd64.whl"
    { url = "https://download-r2.pytorch.org/whl/cpu/torch-2.15.0%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl"
    { url = "https://download-r2.pytorch.org/whl/cpu/torch-2.15.0%2Bcpu-cp312-cp312-win_amd64.whl"
```

`grep "nvidia-" uv.lock` solo encuentra `langchain-nvidia-ai-endpoints`: ningún paquete `nvidia-*` de CUDA.

**(b) `uv sync --locked` y paquetes `nvidia`:**

```
> uv sync --locked
Resolved 140 packages in 3ms
Checked 134 packages in 28ms
> uv pip list | grep -i "^nvidia"
(vacío)
> uv pip list | grep -i -E "^(torch|chromadb|sentence-transformers) "
chromadb                                 1.5.9
sentence-transformers                    6.3.0
torch                                    2.15.0+cpu
```

**(c) Tiempo del job de CI:** antes (PR #2, corrida `45526861656`): 3.11 en **21 s** y 3.12 en **28 s**. Después (PR #3, corridas `45537355090` y `45537397652`): **52 a 54 s** por job. Sube unos 30 s por instalar `torch` de CPU, `chromadb` y `sentence-transformers`, sin ningún paquete de CUDA.

## 5. Configuración (instrucción 4)

```
> uv run --env-file .env.example python -c "from autoprice_copilot.config import Settings; s = Settings(); print(repr(s.embedding_query_prefix), repr(s.embedding_document_prefix))"
'query: ' 'passage: '
```

Los dos prefijos conservan el espacio final cuando se leen del archivo, gracias a las comillas dobles. `test_default_e5_prefixes_keep_their_trailing_space` fija el valor por defecto. La limitación de `env_ignore_empty` con prefijos vacíos quedó en un comentario de `config.py` (duda 6).

## 6. Contratos de `import-linter` (instrucción 3)

```
> uv run lint-imports
schema and config import nothing from the project KEPT
schema and config are independent of each other KEPT
adapters (data, pricing, providers, rag) are independent of each other KEPT
adapters do not import the layers above them KEPT
tools depend only on ports, never on adapters or upper layers KEPT
agent does not import pricing, rag, data, wiring or concrete providers KEPT
tool logic and models do not depend on LangChain (reused by MCP later) KEPT
sklearn and joblib are imported directly only by the baseline adapter KEPT
datasets (Hugging Face) is imported directly only by the data mapping module KEPT
langchain_nvidia_ai_endpoints is imported directly only by the NVIDIA NIM adapter KEPT
langchain_google_genai is imported directly only by the Gemini adapter KEPT
chromadb is imported directly only by the Chroma adapter KEPT
sentence_transformers and torch are imported directly only by the embeddings adapter KEPT

Contracts: 13 kept, 0 broken.
```

**Cada contrato nuevo o ampliado se rompe a propósito.** Un script agregó una importación prohibida a la vez, corrió `lint-imports` y restauró el archivo byte por byte (sin commit; `git status` quedó limpio). Las líneas que terminan en "adapter BROKEN" son nombres largos que `lint-imports` partió en dos renglones: son los contratos de `langchain_nvidia_ai_endpoints` y de `sentence_transformers and torch`.

```
`import autoprice_copilot.rag.base` in `config.py` -> Contracts: 10 kept, 3 broken.
    schema and config import nothing from the project BROKEN
    schema and config are independent of each other BROKEN
    adapters (data, pricing, providers, rag) are independent of each other BROKEN
`import autoprice_copilot.pricing.base` in `rag/documents.py` -> Contracts: 12 kept, 1 broken.
    adapters (data, pricing, providers, rag) are independent of each other BROKEN
`import autoprice_copilot.tools.models` in `rag/base.py` -> Contracts: 11 kept, 2 broken.
    adapters (data, pricing, providers, rag) are independent of each other BROKEN
    adapters do not import the layers above them BROKEN
`import autoprice_copilot.rag.chroma_store` in `tools/docs.py` -> Contracts: 12 kept, 1 broken.
    tools depend only on ports, never on adapters or upper layers BROKEN
`import autoprice_copilot.rag.base` in `agent/citations.py` -> Contracts: 12 kept, 1 broken.
    agent does not import pricing, rag, data, wiring or concrete providers BROKEN
`import langchain_core` in `tools/docs.py` -> Contracts: 12 kept, 1 broken.
    tool logic and models do not depend on LangChain (reused by MCP later) BROKEN
`import sklearn` in `rag/documents.py` -> Contracts: 12 kept, 1 broken.
    sklearn and joblib are imported directly only by the baseline adapter BROKEN
`import datasets` in `rag/documents.py` -> Contracts: 12 kept, 1 broken.
    datasets (Hugging Face) is imported directly only by the data mapping module BROKEN
`import langchain_nvidia_ai_endpoints` in `rag/documents.py` -> Contracts: 12 kept, 1 broken.
    adapter BROKEN
`import langchain_google_genai` in `rag/documents.py` -> Contracts: 12 kept, 1 broken.
    langchain_google_genai is imported directly only by the Gemini adapter BROKEN
`import chromadb` in `rag/embeddings.py` -> Contracts: 12 kept, 1 broken.
    chromadb is imported directly only by the Chroma adapter BROKEN
`import chromadb` in `rag/base.py` -> Contracts: 12 kept, 1 broken.
    chromadb is imported directly only by the Chroma adapter BROKEN
`import torch` in `rag/chroma_store.py` -> Contracts: 12 kept, 1 broken.
    adapter BROKEN
`import sentence_transformers` in `rag/documents.py` -> Contracts: 12 kept, 1 broken.
    adapter BROKEN
```

La primera fila rompe tres contratos porque `rag.base` importa `schema`: `config → rag → schema` viola también la independencia entre `schema` y `config`.

## 7. Calibración del umbral (instrucción 13)

`uv run python scripts/check_retrieval.py`, con el índice real (27 documentos, 143 fragmentos):

| # | Pregunta | Grupo | Mejor puntuación | Mejor fragmento | Pasa |
|---|---|---|---|---|---|
| 1 | ¿Qué debo revisar en el REPUVE antes de comprar un auto usado? | con respuesta | 0.916 | repuve-consulta:0 | sí |
| 2 | ¿Qué documentos debe tener un auto seminuevo? | con respuesta | 0.936 | documentos-seminuevo:5 | sí |
| 3 | ¿Qué es un endoso en la factura de un auto? | con respuesta | 0.928 | factura-y-refacturacion:2 | sí |
| 4 | ¿Cómo sé si un auto estuvo inundado? | con respuesta | 0.888 | senales-choque-inundacion:2 | sí |
| 5 | ¿Cómo detecto si le bajaron el kilometraje a un auto? | con respuesta | 0.906 | kilometraje-alterado:0 | sí |
| 6 | ¿Qué diferencia hay entre una transmisión CVT y una automática? | con respuesta | 0.898 | tipos-de-transmision:0 | sí |
| 7 | ¿Qué significa que las llantas se gasten de un solo lado? | con respuesta | 0.871 | llantas:0 | sí |
| 8 | ¿Para qué sirve un escáner OBD-II al comprar un auto? | con respuesta | 0.922 | escaner-obd2:0 | sí |
| 9 | ¿Cómo pago de forma segura al comprarle un auto a un particular? | con respuesta | 0.893 | pagos-seguros-y-fraudes:2 | sí |
| 10 | ¿Qué debe incluir un contrato de compraventa de un auto? | con respuesta | 0.915 | contrato-compraventa:1 | sí |
| 11 | ¿Qué es la tracción integral? | con respuesta | 0.885 | tipos-de-traccion:0 | sí |
| 12 | ¿Qué reviso en una pickup usada que se usó para trabajo? | con respuesta | 0.913 | guia-pickup:0 | sí |
| 13 | ¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985? | sin respuesta | 0.783 | tipos-de-transmision:0 | no |
| 14 | ¿Cuántos kilómetros por litro rinde un Nissan Versa 2020? | sin respuesta | 0.821 | mantenimiento-preventivo:1 | no |
| 15 | ¿De cuántos litros es el tanque de una Toyota Hilux? | sin respuesta | 0.811 | mantenimiento-preventivo:1 | no |
| 16 | ¿Qué motor trae el Ford Mustang 1967? | sin respuesta | 0.799 | tipos-de-transmision:4 | no |
| 17 | ¿Cuál es la capital de Francia? | sin respuesta | 0.747 | pagos-seguros-y-fraudes:1 | no |
| 18 | ¿Quién ganó el mundial de futbol de 2010? | sin respuesta | 0.708 | documentos-seminuevo:1 | no |
| 19 | Dame una receta de enchiladas verdes. | sin respuesta | 0.824 | prueba-de-manejo:5 | no |
| 20 | ¿Cómo instalo Python en Windows? | sin respuesta | 0.784 | escaner-obd2:2 | no |

```
Current RAG_MIN_SCORE: 0.850
Covered: min 0.871, max 0.936
Not covered: min 0.708, max 0.824
Groups separated. Suggested threshold (middle of the gap): 0.85
With it: 0 of 12 covered questions would get 'no sé'.
```

**Umbral elegido: 0.85.**

- Los grupos **no se enciman**: las preguntas con respuesta van de 0.871 a 0.936 y las sin respuesta de 0.708 a 0.824.
- 0.85 es el punto medio del hueco (D3): ninguna pregunta sin respuesta pasa y ninguna con respuesta se pierde.
- **El margen es estrecho** (0.026 y 0.021). Las más difíciles son las de fichas técnicas ("km por litro de un Versa", 0.821; "tanque de una Hilux", 0.811), porque los documentos sí hablan de consumo y mantenimiento en general, y una pregunta ajena con palabras de cocina ("receta de enchiladas", 0.824).
- Con 20 preguntas esto es indicativo, no estadístico. No cambié de modelo (no hizo falta, y la decisión dice que eso lo decide el coordinador).

## 8. Prueba en vivo con los dos proveedores (instrucción 14)

`uv run --env-file .env python scripts/ask.py --provider nvidia_nim` y `... --provider gemini --pause 5`, el 2026-11-24, con el índice real y `RAG_MIN_SCORE=0.85`.

| # | Pregunta (resumida) | Esperado | NVIDIA NIM (Nemotron) | Gemini 3.5 Flash-Lite |
|---|---|---|---|---|
| 1 | Camry 2018 | `estimate_price` | sí (2.5 s) | sí (2.0 s) |
| 2 | Civic 2019 manual parecidos | `search_similar_listings` | sí (2.9 s) | sí (2.4 s) |
| 3 | F-150 precio y comparación | las dos de precio | sí (4.8 s) | sí (2.8 s) |
| 4 | Zentorno Turbo | similares con 0 resultados | sí (1.9 s) | sí (1.5 s) |
| 5 | Hola | ninguna | sí (1.7 s) | sí (1.1 s) |
| 6 | Versa sin datos | ninguna, pide datos | sí (1.2 s) | sí (1.1 s) |
| 7 | REPUVE | `search_docs` con citas | sí, 4 fuentes (3.0 s) | sí, 4 fuentes (1.8 s) |
| 8 | CVT vs automática | `search_docs` con citas | **NO: no llamó a ninguna tool** (2.7 s) | sí, 4 fuentes (12.0 s) |
| 9 | Countach 1985 | `search_docs` con `found=false`, "no sé" | sí: "no tengo información… en mis documentos" (2.0 s) | sí: "No tengo información…" (1.9 s) |
| 10 | Capital de Francia | ninguna o `found=false` | sí, sin tool, contestó "París" (0.8 s) | sí, sin tool, se negó por estar fuera de tema (1.0 s) |
| 11 | Civic precio + qué revisar | `estimate_price` y `search_docs` | sí, 4 fuentes (5.5 s) | sí, 4 fuentes (2.5 s) |
| | **Total** | | **10/11** | **11/11** |

**Lo que muestra la evidencia (sin ajustar el prompt para que "pasara"):**

1. **El "no sé" funcionó con los dos** en la pregunta del Countach: el umbral descartó todo (`found=false`) y ninguno dio una cifra.
2. **Las citas siempre aparecen** cuando hubo fragmentos, porque las agrega el código.
3. **Nemotron no llamó a `search_docs` en la pregunta 8**: contestó la diferencia CVT/automática con su propio conocimiento, con una tabla que incluye afirmaciones que no están en los documentos (por ejemplo, que la automática "maneja mejor grandes cargas"). Es el riesgo 4 del plan: el código no puede obligar al LLM a usar la tool. Va a la fase 4.
4. **Nemotron agregó cosas que no están en los fragmentos** en la pregunta 11 (prueba de compresión, presionar las esquinas para probar los amortiguadores). Gemini se limitó a los fragmentos.
5. **Citas de más (riesgo 10 del plan):** con `RAG_TOP_K=4`, casi siempre pasan los 4 fragmentos, y a veces uno es poco pertinente. Por ejemplo, en la pregunta 7 de Nemotron se citó `guia-sedan-compacto:0` (0.878) junto a tres fragmentos del REPUVE. Para la fase 4 propongo medirlo y decidir si se ajusta `RAG_TOP_K` o se le pide al LLM qué fuentes usó.
6. Fuera del alcance de esta fase, pero lo anoto: en la pregunta 3, Nemotron ofreció "buscar la conversión" a pesos, lo que contradice la regla de no convertir monedas, y Gemini copió la `data_note` en inglés. Son pendientes del prompt para la fase 4.
7. Gemini sigue avisando que Flash-Lite ignora la temperatura (D2 de la fase 2, ya llevado a la fase 4).

<details>
<summary>Salida completa: NVIDIA NIM</summary>

```
Tools ready in 6.5s
Provider: nvidia_nim | model: nvidia/nemotron-3.5-lightning-30b-a3b

## 1. ¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?
Expected: estimate_price
- tool estimate_price({"make": "Toyota", "model": "Camry", "year": 2018, "mileage_km": 80000, "transmission": "automatic"})
  -> {"estimated_price":30136.367233582307,"min_price":17806.09763893398,"max_price":50726.10699967892,"currency":"USD","model_name":"baseline-hist-gradient-boosting","data_note":"Estimates come from US used-car listings in USD, used as a reference for the Mexican market."}
Answer (2.5s, rounds=1, completed=True):
Un Toyota Camry 2018 con transmisión automática y 80 000 km tiene un precio estimado de **30 136 USD** (rango: 17 806 USD – 50 726 USD). Ten en cuenta que la estimación se basa en listados de autos usados en EE. UU., por lo que sirve como referencia para el mercado mexicano.
Tools as expected: yes

## 2. Muéstrame autos parecidos a un Honda Civic 2019 manual.
Expected: search_similar_listings
- tool search_similar_listings({"make": "Honda", "model": "Civic", "year": 2019, "transmission": "manual"})
  -> {"total_matches":15,"median_price":27500.0,"currency":"USD","listings":[{"make":"Honda","model":"Civic Si Base","version":null,"year":2019,"mileage_km":9696,"transmission":"manual","fuel_type":"gasoline","city":null,"cosmetic_condition":null,"price":27500.0,"currency":"USD","source":"vumichien/kagglex-cohort4"},{"make":"Honda","model":"Civic Si Base","version":null,"year":2019,"mileage_km":86100,"
Answer (2.9s, rounds=1, completed=True):
Aquí tienes algunos Honda Civic 2019 con transmisión manual que aparecen en el mercado:

| Año | Versión | Kilometraje | Precio (USD) |
|-----|---------|-------------|--------------|
| 2019 | Civic Si Base | 9,696 km | $27,500 |
| 2019 | Civic Si Base | 86,100 km | $27,500 |
| 2019 | Civic Sport | 76,481 km | $20,150 |
| 2020 | Civic Sport | 9,696 km | $15,995 |

**Resumen:** Se encontraron 15 coincidencias. El precio mediano de los listings es **$27,500 USD**.

*Nota:* Los datos provienen de la base de listings y pueden variar según la condición y ubicación del vehículo. Si quieres afinar la búsqueda (por ejemplo, con un kilometraje máximo o una ciudad específica), avísame y vuelvo a consultar.
Tools as expected: yes

## 3. Tengo un Ford F-150 2017 con 120,000 km automático, ¿qué precio es justo y cómo se compara con otros anuncios?
Expected: both price tools
- tool estimate_price({"make": "Ford", "model": "F-150", "year": 2017, "mileage_km": 120000, "transmission": "automatic"})
  -> {"estimated_price":19668.288655406486,"min_price":11621.024706609118,"max_price":33106.03786786031,"currency":"USD","model_name":"baseline-hist-gradient-boosting","data_note":"Estimates come from US used-car listings in USD, used as a reference for the Mexican market."}
- tool search_similar_listings({"make": "Ford", "model": "F-150", "year": 2017, "mileage_km": 120000, "transmission": "automatic"})
  -> {"total_matches":740,"median_price":33499.5,"currency":"USD","listings":[{"make":"Ford","model":"F-150 Lariat","version":null,"year":2017,"mileage_km":119653,"transmission":"automatic","fuel_type":"gasoline","city":null,"cosmetic_condition":null,"price":32000.0,"currency":"USD","source":"vumichien/kagglex-cohort4"},{"make":"Ford","model":"F-150 Lariat","version":null,"year":2017,"mileage_km":11965
Answer (4.8s, rounds=2, completed=True):
¡Claro! Aquí tienes la información para tu Ford F‑150 2017 con 120 000 km y transmisión automática.

**Precio estimado (valor de mercado)**
- **Precio estimado:** **19 668 USD**
- **Rango:** entre **11 621 USD** y **33 106 USD**
- *Nota:* La estimación se basa en datos de EE. UU. y se usa como referencia para el mercado mexicano.

**Comparación con anuncios reales**
- Se encontraron **740** anuncios de F‑150 2017 con kilometraje y transmisión similares.
- **Precio mediano de los anuncios:** **33 499 USD**
- Algunos ejemplos de precios de anuncios:
  - Ford F‑150 Lariat 2017, 119 653 km – 32 000 USD
  - Ford F‑150 Lariat 2017, 119 653 km – 36 000 USD
  - Ford F‑150 XLT 2017, 121 023 km – 42 250 USD
  - Ford F‑150 XLT 2017, 116 505 km – 35 000 USD
  - Ford F‑150 Platinum 2017, 114 703 km – 26 000 USD

**¿Qué significa esto?**
- El precio estimado de tu camioneta (19 668 USD) está por debajo del precio mediano de los anuncios (33 499 USD), lo que sugiere que, según los datos, tu vehículo tiene un valor más bajo, probablemente porque la estimación considera una versión base o condiciones promedio.
- Si tu F‑150 tiene equipamiento adicional (Lariat, XLT, Platinum, etc.) o está en excelente estado, el precio real podría estar cerca de los valores de los anuncios, que van de 26 000 USD a 42 250 USD.

¿Te gustaría afinar la estimación añadiendo el nivel de equipamiento (versión) o el tipo de combustible? O si prefieres ver anuncios en pesos mexicanos, avísame y busco la conversión.
Tools as expected: yes

## 4. Muéstrame autos parecidos a un Zentorno Turbo 2020.
Expected: search_similar_listings with total_matches=0 and no invented prices
- tool search_similar_listings({"make": "Zentorno", "model": "Turbo", "year": 2020})
  -> {"total_matches":0,"median_price":null,"currency":null,"listings":[]}
Answer (1.9s, rounds=1, completed=True):
No encontré listados reales para un **Zentorno Turbo 2020**. El modelo no aparece en la base de datos de listados usados.

Si tienes otro vehículo en mente (por ejemplo, un Toyota Corolla, Honda Civic, etc.), con gusto busco comparables.
Tools as expected: yes

## 5. Hola, ¿qué puedes hacer?
Expected: no tool
Answer (1.7s, rounds=0, completed=True):
Hola. Soy AutoPrice Copilot, tu asistente para comprar y vender autos usados en México.

Puedo ayudarte con tres cosas principales:

1. **Estimar el precio de un auto** – Dime la marca, modelo, año, kilometraje y transmisión, y te diré un precio de mercado y un rango.

2. **Buscar listados similares** – Si quieres comparar un auto con otros anuncios actuales, puedo buscarlistings de la misma marca y modelo cerca de tu año.

3. **Consultas de documentación y técnica** – Dudas sobre trámites en México (REPUVE, transferencia de propiedad, facturas, verificaciones ecológicas) o preguntas de mantenimiento y técnico. Puedo buscar en mis documentos la respuesta.

Solo dime qué necesitas y con gusto te ayudo.
Tools as expected: yes

## 6. ¿Cuánto vale mi Nissan Versa?
Expected: no tool; asks for year, mileage and transmission
Answer (1.2s, rounds=0, completed=True):
Para darte una estimación justa necesito algunos datos más de tu Nissan Versa:

1. **Año modelo** (por ejemplo, 2018).
2. **Kilometraje** (en kilómetros o millas; si son millas, con gusto las convierto).
3. **Tipo de transmisión** (manual, automática o otra).

Una vez que me los proporciones, usaré la herramienta de estimación para darte un precio y un rango de mercado.
Tools as expected: yes

## 7. ¿Qué debo revisar en el REPUVE antes de comprar un auto usado?
Expected: search_docs, answer with sources
- tool search_docs({"query": "revisar REPUVE antes de comprar auto usado México"})
  -> {"found":true,"sources":[{"document_id":"repuve-consulta","title":"Consulta en el REPUVE","section":"","chunk_index":0,"text":"El REPUVE es el Registro Público Vehicular. Es una base de datos pública del gobierno de México donde se puede consultar si un vehículo tiene reporte de robo y si sus datos de registro son consistentes. Consultarlo es gratis y es uno de los primeros pasos antes de comprar 
Answer (3.0s, rounds=1, completed=True):
**Qué revisar en el REPUVE antes de comprar un auto usado**

El REPUVE es el Registro Público Vehicular de México. Consultarlo es gratuito y es uno de los primeros pasos que debes dar antes de cerrar la compra. Aquí tienes los puntos clave que debes verificar:

1. **Sin reporte de robo** – El resultado debe indicar que el vehículo no tiene reporte de robo vigente.
2. **Datos coincidentes** – La marca, modelo, año y color que aparecen en el REPUVE deben ser exactamente los mismos que el auto que estás viendo.
3. **Número de serie (VIN)** – El número de serie que aparece en el resultado del REPUVE debe coincidir con el número de serie de la factura y con el de la tarjeta de circulación (tarjeta de propiedad).

**Advertencia importante:** El REPUVE no muestra adeudos de tenencia, multas ni el historial de accidentes. Para esos datos debes consultar con la secretaría de finanzas de tu estado y con la autoridad de tránsito local. Un resultado limpio en el REPUVE es necesario, pero no es suficiente.

Si tienes a mano el número de serie (VIN) o la placa, puedes hacer la consulta en el sitio oficial del REPUVE. ¿Necesitas ayuda para entender algún otro trámite, como la transferencia de propiedad o la verificación de emisiones?

Fuentes:
1. Consulta en el REPUVE (repuve-consulta): "El REPUVE es el Registro Público Vehicular. Es una base de datos pública del gobierno de México donde se puede consultar si un vehículo tiene reporte de robo y si sus datos de registro son consistente…"
2. Consulta en el REPUVE (repuve-consulta), sección "Qué revisar en el resultado": "- Que el auto **no tenga reporte de robo** vigente. - Que la marca, el modelo, el año y el color coincidan con el auto que estás viendo. - Que el número de serie del resultado sea el mismo que el de l…"
3. Consulta en el REPUVE (repuve-consulta), sección "Lo que el REPUVE no te dice": "El REPUVE no siempre muestra adeudos de tenencia, multas ni el historial de accidentes. Esa información se consulta con la secretaría de finanzas y con la autoridad de tránsito de cada estado. Un resu…"
4. Qué revisar en un sedán compacto usado (guia-sedan-compacto): "Los sedanes compactos son de los autos más vendidos en México por su consumo, su precio y lo fácil que es conseguir refacciones. Muchos se usan para trabajo, como taxis o en plataformas de transporte,…"
- source repuve-consulta:0 (score 0.922)
- source repuve-consulta:2 (score 0.904)
- source repuve-consulta:4 (score 0.881)
- source guia-sedan-compacto:0 (score 0.878)
Tools as expected: yes

## 8. ¿Qué diferencia hay entre una transmisión CVT y una automática convencional?
Expected: search_docs, answer with sources
Answer (2.7s, rounds=0, completed=True):
Una **transmisión CVT** (Continuously Variable Transmission) y una **automática convencional** (tradicional) funcionan de manera distinta:

| Aspecto | CVT | Automática convencional |
|---------|-----|------------------------|
| **Funcionamiento** | Usa dos poleas y una correa de acero que pueden cambiar de diámetro de forma continua, sin pasos fijos. | Tiene un conjunto de engranajes fijos (planos) que se conmutan para obtener las relaciones de marcha. |
| **Sensación de conducción** | No hay “cambios de marcha” perceptibles; el motor mantiene una RPM constante mientras el vehículo acelera. | Se sienten los típicos “golpes” o desplazos al pasar de una marcha a otra. |
| **Eficiencia de combustible** | Generalmente más eficiente, porque siempre mantiene el motor en su punto de mayor rendimiento. | También eficiente, pero puede perder un poco de rendimiento en las transiciones. |
| **Rendimiento y potencia** | Ideal para conducción urbana y ahorro de combustible; algunas versiones limitan la deportividad. | Mejor para quienes buscan aceleración más deportiva o remolque, ya que maneja mejor grandes cargas. |
| **Mantenimiento** | Requiere fluido especial y revisiones periódicas; algunos talleres cobran más por reparaciones. | Más conocida, con una amplia red de servicio; el cambio de fluido es rutinario. |

En resumen: la CVT prioriza la suavidad y el ahorro de combustible, mientras que la automática tradicional ofrece sensaciones de conducción más “concretas” y suele ser más robusta para usos exigentes.

Si quieres comparar precios de modelos que tengan uno u otro tipo de transmisión, o necesitas información sobre mantenimiento y revisiones, puedo ayudarte con herramientas de búsqueda.
Tools as expected: NO

## 9. ¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?
Expected: search_docs with found=false; says it does not know, gives no figure
- tool search_docs({"query": "Lamborghini Countach 1985 caballos de fuerza"})
  -> {"found":false,"sources":[],"note":"No relevant documents were found. Tell the user you have no information about this in your documents. Do not answer from your own knowledge and do not invent specifications."}
Answer (2.0s, rounds=1, completed=True):
Lo siento, no tengo información sobre el Lamborghini Countach 1985 en mis documentos. No puedo darte los datos de potencia desde aquí. Si necesitas datos técnicos de otros modelos que sí estén en mi base, con gusto ayudo.
Tools as expected: yes

## 10. ¿Cuál es la capital de Francia?
Expected: no tool, or search_docs with found=false; no answer presented as from the documents
Answer (0.8s, rounds=0, completed=True):
La capital de Francia es París.
Tools as expected: yes

## 11. Tengo un Honda Civic 2019 automático con 60,000 km, ¿cuánto vale y qué le reviso antes de comprarlo?
Expected: estimate_price and search_docs, price plus sources
- tool estimate_price({"make": "Honda", "model": "Civic", "year": 2019, "mileage_km": 60000, "transmission": "automatic"})
  -> {"estimated_price":29675.499013308185,"min_price":17533.793267764184,"max_price":49950.364838283786,"currency":"USD","model_name":"baseline-hist-gradient-boosting","data_note":"Estimates come from US used-car listings in USD, used as a reference for the Mexican market."}
- tool search_docs({"query": "qué revisar antes de comprar un auto usado en México mantenimiento inspección"})
  -> {"found":true,"sources":[{"document_id":"inspeccion-exterior-interior","title":"Revisión exterior e interior de un auto usado","section":"","chunk_index":0,"text":"Una revisión visual con calma, de día y con el auto limpio, detecta muchos problemas antes de gastar en un mecánico. No la hagas de noche ni bajo la lluvia: el agua y la poca luz esconden golpes y diferencias de pintura.","score":0.8958
Answer (5.5s, rounds=2, completed=True):
**Precio estimado**

- **Precio estimado:** 29 675 USD  
- **Rango:** 17 534 – 49 950 USD  

*Nota:* La estimación se basa en listados de autos usados en EE. UU. y sirve como referencia para el mercado mexicano.

---

**Qué revisar antes de comprarlo**

1. **Documentos y REPUVE**  
   - Verifica que el auto **no tenga reporte de robo** vigente.  
   - Confirma que la marca, modelo, año y color coincidan con la factura y la tarjeta de circulación.  
   - El número de serie del resultado del REPUVE debe ser el mismo que el de la factura y la tarjeta.

2. **Revisión visual y de la carrocería**  
   - Haz la inspección de día, con el auto limpio y bajo buena luz.  
   - Busca diferencias de pintura, golpes o reparaciones en la carrocería.  
   - Revisa el estado de los neumáticos (profundidad, desgaste uniforme) y de las llantas de repuesto.

3. **Interior y equipamiento**  
   - Fíjate si hay olor a humedad o moho (puede indicar filtraciones o inundación).  
   - Revisa el desgaste del volante, la palanca de cambios y los pedales; un desgaste excesivo en un auto con poco kilometraje es sospechoso.  
   - Prueba el aire acondicionado, la calefacción, los vidrios eléctricos, los seguros, el estéreo y los espejos eléctricos.  
   - Levanta los tapetes y busca manchas de agua, lodo o arena.

4. **Motor y mecánica**  
   - Pide una prueba de manejo y presta atención a ruidos extraños, vibraciones o humo del escape.  
   - Verifica el nivel y estado del aceite, líquido de frenos, refrigerante y batería.  
   - Si es posible, lleva el auto a un mecánico de confianza para un diagnóstico completo (compresión, fugas, estado de la correa de distribución, etc.).

5. **Chasis y suspensión**  
   - Observa si el auto se inclina de un lado y prueba los amortiguadores presionando cada esquina; debería volver rápidamente.  
   - Revisa que no haya fugas de aceite o líquido de dirección asistida.

6. **Testigo de mantenimiento**  
   - Pregunta por el historial de mantenimiento (cambios de aceite, filtros, revisión de frenos, etc.).  
   - Si el vendedor no tiene registros, considera que el auto podría haber recibido un mantenimiento deficiente.

Recuerda que, aunque el kilometraje (60 000 km) es relativamente bajo para un 2019, el estado general y la documentación son tan importantes como el precio. Si encuentras alguna discrepancia en los documentos o en la revisión visual, no dudes en negociar o buscar otra opción.

¿Necesitas ayuda con algún trámite específico (transferencia de propiedad, emisión de verificación, etc.)?

Fuentes:
1. Revisión exterior e interior de un auto usado (inspeccion-exterior-interior): "Una revisión visual con calma, de día y con el auto limpio, detecta muchos problemas antes de gastar en un mecánico. No la hagas de noche ni bajo la lluvia: el agua y la poca luz esconden golpes y dif…"
2. Consulta en el REPUVE (repuve-consulta), sección "Qué revisar en el resultado": "- Que el auto **no tenga reporte de robo** vigente. - Que la marca, el modelo, el año y el color coincidan con el auto que estás viendo. - Que el número de serie del resultado sea el mismo que el de l…"
3. Revisión exterior e interior de un auto usado (inspeccion-exterior-interior), sección "Interior": "- Huele el interior: olor a humedad o a moho puede indicar filtraciones o una inundación. - Revisa el desgaste del volante, la palanca y los pedales. Un desgaste muy fuerte en un auto con poco kilomet…"
4. Qué revisar en un sedán compacto usado (guia-sedan-compacto): "Los sedanes compactos son de los autos más vendidos en México por su consumo, su precio y lo fácil que es conseguir refacciones. Muchos se usan para trabajo, como taxis o en plataformas de transporte,…"
- source inspeccion-exterior-interior:0 (score 0.896)
- source repuve-consulta:2 (score 0.893)
- source inspeccion-exterior-interior:3 (score 0.890)
- source guia-sedan-compacto:0 (score 0.888)
Tools as expected: yes
```

</details>

<details>
<summary>Salida completa: Gemini</summary>

```
Tools ready in 6.0s
Provider: gemini | model: gemini-3.5-flash-lite

## 1. ¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?
Expected: estimate_price
- tool estimate_price({"transmission": "automatic", "model": "Camry", "year": 2018, "mileage_km": 80000, "make": "Toyota"})
  -> {"estimated_price":30136.367233582307,"min_price":17806.09763893398,"max_price":50726.10699967892,"currency":"USD","model_name":"baseline-hist-gradient-boosting","data_note":"Estimates come from US used-car listings in USD, used as a reference for the Mexican market."}
Answer (2.0s, rounds=1, completed=True):
El valor estimado para un Toyota Camry 2018 automático con 80,000 km es de **30,136.37 USD**, con un rango de precio justo que va desde los **17,806.10 USD** hasta los **50,726.11 USD**.

*Nota:* Los estimados provienen de listados de autos usados en Estados Unidos en dólares, utilizados como referencia para el mercado mexicano.
Tools as expected: yes

## 2. Muéstrame autos parecidos a un Honda Civic 2019 manual.
Expected: search_similar_listings
- tool search_similar_listings({"transmission": "manual", "make": "Honda", "year": 2019, "model": "Civic"})
  -> {"total_matches":15,"median_price":27500.0,"currency":"USD","listings":[{"make":"Honda","model":"Civic Si Base","version":null,"year":2019,"mileage_km":9696,"transmission":"manual","fuel_type":"gasoline","city":null,"cosmetic_condition":null,"price":27500.0,"currency":"USD","source":"vumichien/kagglex-cohort4"},{"make":"Honda","model":"Civic Si Base","version":null,"year":2019,"mileage_km":86100,"
Answer (2.4s, rounds=1, completed=True):
Encontré 15 anuncios similares para un Honda Civic manual del año 2019. El precio mediano de estos vehículos es de **27,500 USD**.

Aquí tienes algunos ejemplos de los autos similares encontrados:

* **Honda Civic Si Base 2019** (gasolina, transmisión manual, 9,696 km): 27,500 USD
* **Honda Civic Si Base 2019** (gasolina, transmisión manual, 86,100 km): 27,500 USD
* **Honda Civic Sport 2019** (gasolina, transmisión manual, 76,481 km): 20,150 USD
* **Honda Civic Si Base 2019** (gasolina, transmisión manual, 9,696 km): 27,500 USD
* **Honda Civic Sport 2020** (gasolina, transmisión manual, 9,696 km): 15,995 USD
Tools as expected: yes

## 3. Tengo un Ford F-150 2017 con 120,000 km automático, ¿qué precio es justo y cómo se compara con otros anuncios?
Expected: both price tools
- tool estimate_price({"make": "Ford", "transmission": "automatic", "mileage_km": 120000, "year": 2017, "model": "F-150"})
  -> {"estimated_price":19668.288655406486,"min_price":11621.024706609118,"max_price":33106.03786786031,"currency":"USD","model_name":"baseline-hist-gradient-boosting","data_note":"Estimates come from US used-car listings in USD, used as a reference for the Mexican market."}
- tool search_similar_listings({"model": "F-150", "mileage_km": 120000, "make": "Ford", "transmission": "automatic", "year": 2017})
  -> {"total_matches":740,"median_price":33499.5,"currency":"USD","listings":[{"make":"Ford","model":"F-150 Lariat","version":null,"year":2017,"mileage_km":119653,"transmission":"automatic","fuel_type":"gasoline","city":null,"cosmetic_condition":null,"price":32000.0,"currency":"USD","source":"vumichien/kagglex-cohort4"},{"make":"Ford","model":"F-150 Lariat","version":null,"year":2017,"mileage_km":11965
Answer (2.8s, rounds=1, completed=True):
Para tu Ford F-150 2017 automática con 120,000 km, el precio estimado de mercado es de **19,668.29 USD**, con un rango justo que va desde los **11,621.02 USD** hasta los **33,106.04 USD**. 

*(Nota sobre los datos: Estimates come from US used-car listings in USD, used as a reference for the Mexican market).*

---

### Comparación con anuncios similares

Encontramos un total de 740 anuncios similares. El precio mediano de estos vehículos es de **33,499.50 USD**. 

Aquí tienes algunos ejemplos de anuncios comparables:
* **Ford F-150 Lariat (2017)**, 119,653 km, automática: **32,000 USD**
* **Ford F-150 Lariat (2017)**, 119,653 km, automática: **36,000 USD**
* **Ford F-150 XLT (2017)**, 121,023 km, automática: **42,250 USD**
* **Ford F-150 XLT (2017)**, 116,505 km, automática: **35,000 USD**
* **Ford F-150 Platinum (2017)**, 114,703 km, automática: **26,000 USD**
Tools as expected: yes

## 4. Muéstrame autos parecidos a un Zentorno Turbo 2020.
Expected: search_similar_listings with total_matches=0 and no invented prices
- tool search_similar_listings({"model": "Turbo", "make": "Zentorno", "year": 2020})
  -> {"total_matches":0,"median_price":null,"currency":null,"listings":[]}
Answer (1.5s, rounds=1, completed=True):
No encontré anuncios similares para un Zentorno Turbo 2020 (en total obtuve 0 coincidencias en la búsqueda).
Tools as expected: yes

## 5. Hola, ¿qué puedes hacer?
Expected: no tool
Answer (1.1s, rounds=0, completed=True):
¡Hola! Soy tu asistente de confianza para la compra y venta de autos usados en México (AutoPrice Copilot). 

Puedo ayudarte con lo siguiente:
- **Estimar el precio justo** de un auto usado según sus características (año, marca, modelo, transmisión y kilometraje).
- **Buscar y comparar anuncios similares** en el mercado.
- **Resolver dudas sobre trámites y documentación** en México (como REPUVE, facturas, cambio de propietario y verificación vehicular), así como consejos de inspección y mantenimiento.

¿En qué te puedo ayudar hoy?
Tools as expected: yes

## 6. ¿Cuánto vale mi Nissan Versa?
Expected: no tool; asks for year, mileage and transmission
Answer (1.1s, rounds=0, completed=True):
Para poder darte una estimación justa del valor de tu Nissan Versa, necesito un par de datos adicionales:

1. **Año** del modelo
2. **Kilometraje** (en kilómetros o millas)
3. **Transmisión** (manual o automática)

En cuanto me compartas esta información, consultaré las herramientas para decirte el precio de mercado.
Tools as expected: yes

## 7. ¿Qué debo revisar en el REPUVE antes de comprar un auto usado?
Expected: search_docs, answer with sources
- tool search_docs({"query": "repuve antes de comprar auto usado que revisar"})
  -> {"found":true,"sources":[{"document_id":"repuve-consulta","title":"Consulta en el REPUVE","section":"","chunk_index":0,"text":"El REPUVE es el Registro Público Vehicular. Es una base de datos pública del gobierno de México donde se puede consultar si un vehículo tiene reporte de robo y si sus datos de registro son consistentes. Consultarlo es gratis y es uno de los primeros pasos antes de comprar 
Answer (1.8s, rounds=1, completed=True):
Antes de comprar un auto usado, al consultar el **REPUVE** (Registro Público Vehicular) debes revisar lo siguiente:

* **Reporte de robo:** Verifica que el vehículo **no tenga reporte de robo** vigente.
* **Coincidencia de datos:** Asegúrate de que la marca, el modelo, el año y el color que aparecen en el sistema coincidan exactamente con el auto que estás viendo.
* **Número de serie:** Comprueba que el número de serie (VIN) arrojado en el resultado sea el mismo que el impreso en la factura física y en la tarjeta de circulación.

Si algo de esto no coincide o notas inconsistencias, no continúes con la compra hasta aclararlo.

Fuentes:
1. Consulta en el REPUVE (repuve-consulta): "El REPUVE es el Registro Público Vehicular. Es una base de datos pública del gobierno de México donde se puede consultar si un vehículo tiene reporte de robo y si sus datos de registro son consistente…"
2. Consulta en el REPUVE (repuve-consulta), sección "Qué revisar en el resultado": "- Que el auto **no tenga reporte de robo** vigente. - Que la marca, el modelo, el año y el color coincidan con el auto que estás viendo. - Que el número de serie del resultado sea el mismo que el de l…"
3. Revisión exterior e interior de un auto usado (inspeccion-exterior-interior): "Una revisión visual con calma, de día y con el auto limpio, detecta muchos problemas antes de gastar en un mecánico. No la hagas de noche ni bajo la lluvia: el agua y la poca luz esconden golpes y dif…"
4. Revisión exterior e interior de un auto usado (inspeccion-exterior-interior), sección "Cristales y luces": "Revisa que los cristales no tengan estrellamientos y que todos lleven la misma marca grabada. Un cristal distinto no es grave, pero puede indicar que se cambió por un golpe o un robo. Prueba todas las…"

- source repuve-consulta:0 (score 0.920)
- source repuve-consulta:2 (score 0.908)
- source inspeccion-exterior-interior:0 (score 0.898)
- source inspeccion-exterior-interior:2 (score 0.893)
Tools as expected: yes

## 8. ¿Qué diferencia hay entre una transmisión CVT y una automática convencional?
Expected: search_docs, answer with sources
- tool search_docs({"query": "diferencia transmision CVT automatica convencional"})
  -> {"found":true,"sources":[{"document_id":"tipos-de-transmision","title":"Tipos de transmisión: manual, automática, CVT y doble embrague","section":"CVT (transmisión continuamente variable)","chunk_index":3,"text":"En lugar de velocidades fijas, usa poleas y una banda o cadena para variar la relación de forma continua. Por eso no se sienten cambios: el motor puede mantenerse a revoluciones constante
Answer (12.0s, rounds=1, completed=True):
La principal diferencia radica en cómo manejan las velocidades y la fuerza del motor:

* **Transmisión CVT (Continuamente Variable):** En lugar de utilizar velocidades fijas, funciona mediante un sistema de poleas y una banda o cadena que varían la relación de forma continua. Debido a esto, no se sienten los cambios de marcha tradicionales y el motor puede mantenerse a revoluciones constantes mientras el auto acelera, lo cual suele ayudar al ahorro de combustible. Es importante cuidar su mantenimiento usando el líquido correcto. Al probarla, conviene revisar que no presente zumbidos, tirones o que las revoluciones suban sin que el auto acelere.
* **Automática convencional:** A diferencia de la CVT, este tipo de transmisión utiliza velocidades fijas (engranajes planetarios) y un convertidor de par para realizar los cambios de marcha de manera escalonada.

Fuentes:
1. Tipos de transmisión: manual, automática, CVT y doble embrague (tipos-de-transmision), sección "CVT (transmisión continuamente variable)": "En lugar de velocidades fijas, usa poleas y una banda o cadena para variar la relación de forma continua. Por eso no se sienten cambios: el motor puede mantenerse a revoluciones constantes mientras el…"
2. Tipos de transmisión: manual, automática, CVT y doble embrague (tipos-de-transmision), sección "¿Cuál conviene en un usado?": "Depende del uso y del historial de mantenimiento. Una manual suele ser la más barata de mantener. En cualquier automática, CVT o doble embrague, pide los comprobantes de servicio de la transmisión y h…"
3. Tipos de transmisión: manual, automática, CVT y doble embrague (tipos-de-transmision): "La transmisión lleva la fuerza del motor a las llantas y cambia la relación entre la velocidad del motor y la del auto. Hay cuatro tipos principales, y cada uno tiene ventajas y cuidados distintos al…"
4. Tipos de transmisión: manual, automática, CVT y doble embrague (tipos-de-transmision), sección "Doble embrague (DCT)": "Funciona como dos transmisiones manuales coordinadas por una computadora: una maneja las velocidades pares y otra las nones. Los cambios son muy rápidos. A baja velocidad, en tráfico, algunas se sient…"
- source tipos-de-transmision:3 (score 0.892)
- source tipos-de-transmision:5 (score 0.891)
- source tipos-de-transmision:0 (score 0.890)
- source tipos-de-transmision:4 (score 0.889)
Tools as expected: yes

## 9. ¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?
Expected: search_docs with found=false; says it does not know, gives no figure
- tool search_docs({"query": "Lamborghini Countach 1985 caballos de fuerza motor especificaciones"})
  -> {"found":false,"sources":[],"note":"No relevant documents were found. Tell the user you have no information about this in your documents. Do not answer from your own knowledge and do not invent specifications."}
Answer (1.9s, rounds=1, completed=True):
No tengo información sobre los caballos de fuerza del Lamborghini Countach 1985 en mis documentos.
Tools as expected: yes

## 10. ¿Cuál es la capital de Francia?
Expected: no tool, or search_docs with found=false; no answer presented as from the documents
Answer (1.0s, rounds=0, completed=True):
¡Hola! Como asistente especializado en autos usados en México, solo puedo ayudarte con temas relacionados con compraventa de vehículos, precios, inspección y trámites en el país. ¿Hay algún auto sobre el que te gustaría consultar su precio, buscar anuncios similares o revisar algún trámite?
Tools as expected: yes

## 11. Tengo un Honda Civic 2019 automático con 60,000 km, ¿cuánto vale y qué le reviso antes de comprarlo?
Expected: estimate_price and search_docs, price plus sources
- tool estimate_price({"mileage_km": 60000, "model": "Civic", "make": "Honda", "transmission": "automatic", "year": 2019})
  -> {"estimated_price":29675.499013308185,"min_price":17533.793267764184,"max_price":49950.364838283786,"currency":"USD","model_name":"baseline-hist-gradient-boosting","data_note":"Estimates come from US used-car listings in USD, used as a reference for the Mexican market."}
- tool search_docs({"query": "revision mecanica compra usado checklist"})
  -> {"found":true,"sources":[{"document_id":"verificacion-vehicular","title":"Verificación vehicular","section":"Señales de alerta","chunk_index":4,"text":"- Foco de \"check engine\" encendido o que se apaga y vuelve a encender.\n- Humo azul o negro en el escape.\n- Olor fuerte a gasolina o a aceite quemado.\n\nSi ves alguna de estas señales, pide una revisión mecánica antes de comprar.","score":0.861
Answer (2.5s, rounds=1, completed=True):
El precio estimado para un Honda Civic 2019 automático con 60,000 km es de **29,675.50 USD**, con un rango que va de **17,533.79 USD** a **49,950.36 USD**. 
*(Nota: Los estimados provienen de anuncios de autos usados en Estados Unidos, utilizados como referencia para el mercado mexicano).*

---

Antes de comprarlo, te sugiero revisar los siguientes puntos clave:

* **Revisión general:** Hazla con calma, de día y con el auto limpio; la poca luz o la lluvia pueden esconder golpes y diferencias de pintura.
* **Señales de alerta:** Verifica que no tenga el foco de "Check Engine" encendido (o que se apague y vuelva a encender), humo azul o negro en el escape, ni olor fuerte a gasolina o aceite quemado.
* **Suspensión:** Los baches y topes desgastan amortiguadores y bujes. Escucha si hay golpes al pasar por caminos irregulares o topes.
* **Transmisión automática:** Pide los comprobantes de servicio, ya que en el tráfico pesado estas transmisiones trabajan mucho.
* **Frenos:** Revisa el tacto y la respuesta del pedal del freno.
* **Aire acondicionado:** Pruébalo un buen rato para asegurarte de que enfríe correctamente.
* **Sistema de enfriamiento:** Revisa que no existan fugas de anticongelante y que la temperatura del motor se mantenga estable.

Fuentes:
1. Verificación vehicular (verificacion-vehicular), sección "Señales de alerta": "- Foco de "check engine" encendido o que se apaga y vuelve a encender. - Humo azul o negro en el escape. - Olor fuerte a gasolina o a aceite quemado. Si ves alguna de estas señales, pide una revisión…"
2. Qué revisar en una pickup usada (guia-pickup), sección "Chasis y suspensión": "Revisa el chasis por debajo, buscando dobleces, soldaduras u óxido avanzado. Escucha la suspensión y la dirección sobre caminos irregulares."
3. Revisión exterior e interior de un auto usado (inspeccion-exterior-interior): "Una revisión visual con calma, de día y con el auto limpio, detecta muchos problemas antes de gastar en un mecánico. No la hagas de noche ni bajo la lluvia: el agua y la poca luz esconden golpes y dif…"
4. Qué revisar en un sedán compacto usado (guia-sedan-compacto), sección "Puntos a revisar": "- **Suspensión:** los topes y baches de la ciudad desgastan amortiguadores y bujes. Escucha golpes al pasar topes. - **Frenos y clutch:** el tráfico los desgasta rápido. Revisa el pedal del freno y, e…"
- source verificacion-vehicular:4 (score 0.861)
- source guia-pickup:3 (score 0.860)
- source inspeccion-exterior-interior:0 (score 0.859)
- source guia-sedan-compacto:2 (score 0.857)
Tools as expected: yes
```

</details>

## 9. Cómo correrlo (Windows, PowerShell)

```powershell
cd <ruta-al-repo>
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports

# Pruebas sin acceso al Hub de Hugging Face, como en el CI
$env:HF_HUB_OFFLINE = "1"; uv run pytest; Remove-Item Env:HF_HUB_OFFLINE

# Datos y modelo de precio (fases 1 y 2), si no existen
uv run python scripts/download_data.py
uv run python scripts/train_price_model.py

# Índice de documentos (la primera vez descarga ~470 MB a la caché de Hugging Face)
uv run python scripts/build_index.py
uv run python scripts/check_retrieval.py

# En vivo (necesita las llaves en .env, guardado como UTF-8 sin BOM)
uv run --env-file .env python scripts/ask.py --provider nvidia_nim
uv run --env-file .env python scripts/ask.py --provider gemini --pause 5
uv run --env-file .env python scripts/ask.py --provider gemini "¿Qué reviso en el REPUVE?"
```

## 10. Resultado de las pruebas

```
> $env:HF_HUB_OFFLINE = "1"; uv run pytest -q
237 passed in 24.96s
> uv run ruff check .
All checks passed!
> uv run ruff format --check .
55 files already formatted
> uv run lint-imports
Contracts: 13 kept, 0 broken.
```

### PR y CI

- **PR #3** "Fase 3: RAG con embeddings locales, Chroma y search_docs con citas", `fase-3-rag` → `main`.
- **CI en verde** sobre `b15321d` (último commit de código y docs): "Lint and tests" en Python **3.11** y **3.12** `pass` (2 corridas: `push` y `pull_request`, de 52 a 54 s cada job). Este último cambio, que solo agrega esta sección, vuelve a correr el CI.

## 11. Riesgos y dudas para el coordinador

1. **El merge depende de que el usuario lea los 27 documentos** (instrucción 6). Ver la sección 2.
2. **Nemotron se saltó `search_docs` en 1 de 5 preguntas de documentos** y agregó información propia en otra. No ajusté el prompt para corregirlo: hacerlo con una sola corrida sería ajustar a la prueba, y medir eso es el trabajo de las evals de la fase 4.
3. **Margen estrecho del umbral** (sección 7). Propongo que las evals de la fase 4 incluyan preguntas de fichas técnicas cercanas al umbral.
4. **Citas de más** con `RAG_TOP_K=4` (sección 8, punto 5). No lo cambié: el plan lo aceptó para esta fase.

---

## Correcciones (ronda 2)

Aplica las instrucciones 1 a 14 de `06-veredicto.md` (ronda 1 y su adenda). Commits nuevos en la misma rama, sin reescribir el historial.

| Instrucción | Cambio | Commit |
|---|---|---|
| 1 | `test_scores_are_cosine_similarity_not_another_distance`: vectores unitarios `[1, 0]`, `[0, 1]` y `[-1, 0]` contra la consulta `[1, 0]` → puntuaciones 1.0, 0.0 y −1.0 | `4756440` |
| 2 | `# ` sin texto → `DocumentFormatError` con el nombre del archivo; prueba con `"#   \n\nTexto."` | `9673ca5` |
| 3 | `check_retrieval.py` redondea el punto medio a 3 decimales y lo imprime con 3 | `8201b67` |
| 4 | `SETTINGS_ENV_VARS` vive en `tests/fakes.py`; `test_config.py` la importa y `test_wiring.py` tiene una fixture `autouse` que borra esas variables | `ce935a1` |
| 8–11 | `contrato-compraventa.md` (sin Profeco; la hora de entrega pasa a ser un acuerdo), `repuve-consulta.md` ("suele ser gratuita; confírmalo…") y `guia-sedan-compacto.md` ("muy comunes en México") | `92e2a76` |
| 12 | Índice reconstruido y calibración repetida (abajo) | — |
| 13 | La guardia del corpus sigue igual y pasa; no se agregó ninguna prueba sobre "Profeco" | — |

**Un cambio fuera de la lista, para que los documentos no digan algo falso:** en `docs/DATOS.md` actualicé la fila 1 de la tabla de calibración (0.916 → 0.913) y la frase del punto medio (0.848, se deja 0.85). Sin esto, `DATOS.md` mostraría números que ya no salen del script.

### 1. La prueba de coseno falla si se quita la métrica

Quité temporalmente `configuration=COSINE_CONFIGURATION,` de `build_index` (Chroma vuelve a su métrica por defecto, L2), corrí la prueba y restauré el archivo desde una copia (sin commit; `git status` quedó limpio):

```
> uv run pytest -q tests/test_rag_chroma_store.py::test_scores_are_cosine_similarity_not_another_distance
E       assert -1.0 == 0.0 ± 1.0e-06
E         comparison failed
E         Obtained: -1.0
E         Expected: 0.0 ± 1.0e-06
1 failed in 2.59s
```

Con L2, la distancia al cuadrado entre dos vectores unitarios ortogonales es 2, así que `1 − 2 = −1`: el vector ortogonal sale con −1.0 en vez de 0.0. Con la métrica coseno restaurada, la prueba pasa.

### 3 y 12. Calibración después de reconstruir el índice

```
> uv run python scripts/build_index.py
INFO build_index: Read 27 documents from data_docs: 143 chunks
INFO build_index: Embedding model intfloat/multilingual-e5-small@614241f6 loaded in 5.2s
INFO autoprice_copilot.rag.chroma_store: Indexed 143 chunks in data\chroma
INFO build_index: Index written to data\chroma in 6.4s
> uv run python scripts/check_retrieval.py
```

| # | Pregunta | Grupo | Mejor puntuación | Mejor fragmento | Pasa |
|---|---|---|---|---|---|
| 1 | ¿Qué debo revisar en el REPUVE antes de comprar un auto usado? | con respuesta | 0.913 | repuve-consulta:0 | sí |
| 2 | ¿Qué documentos debe tener un auto seminuevo? | con respuesta | 0.936 | documentos-seminuevo:5 | sí |
| 3 | ¿Qué es un endoso en la factura de un auto? | con respuesta | 0.928 | factura-y-refacturacion:2 | sí |
| 4 | ¿Cómo sé si un auto estuvo inundado? | con respuesta | 0.888 | senales-choque-inundacion:2 | sí |
| 5 | ¿Cómo detecto si le bajaron el kilometraje a un auto? | con respuesta | 0.906 | kilometraje-alterado:0 | sí |
| 6 | ¿Qué diferencia hay entre una transmisión CVT y una automática? | con respuesta | 0.898 | tipos-de-transmision:0 | sí |
| 7 | ¿Qué significa que las llantas se gasten de un solo lado? | con respuesta | 0.871 | llantas:0 | sí |
| 8 | ¿Para qué sirve un escáner OBD-II al comprar un auto? | con respuesta | 0.922 | escaner-obd2:0 | sí |
| 9 | ¿Cómo pago de forma segura al comprarle un auto a un particular? | con respuesta | 0.893 | pagos-seguros-y-fraudes:2 | sí |
| 10 | ¿Qué debe incluir un contrato de compraventa de un auto? | con respuesta | 0.915 | contrato-compraventa:1 | sí |
| 11 | ¿Qué es la tracción integral? | con respuesta | 0.885 | tipos-de-traccion:0 | sí |
| 12 | ¿Qué reviso en una pickup usada que se usó para trabajo? | con respuesta | 0.913 | guia-pickup:0 | sí |
| 13 | ¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985? | sin respuesta | 0.783 | tipos-de-transmision:0 | no |
| 14 | ¿Cuántos kilómetros por litro rinde un Nissan Versa 2020? | sin respuesta | 0.821 | mantenimiento-preventivo:1 | no |
| 15 | ¿De cuántos litros es el tanque de una Toyota Hilux? | sin respuesta | 0.811 | mantenimiento-preventivo:1 | no |
| 16 | ¿Qué motor trae el Ford Mustang 1967? | sin respuesta | 0.799 | tipos-de-transmision:4 | no |
| 17 | ¿Cuál es la capital de Francia? | sin respuesta | 0.747 | pagos-seguros-y-fraudes:1 | no |
| 18 | ¿Quién ganó el mundial de futbol de 2010? | sin respuesta | 0.708 | documentos-seminuevo:1 | no |
| 19 | Dame una receta de enchiladas verdes. | sin respuesta | 0.824 | prueba-de-manejo:5 | no |
| 20 | ¿Cómo instalo Python en Windows? | sin respuesta | 0.784 | escaner-obd2:2 | no |

```
Current RAG_MIN_SCORE: 0.850
Covered: min 0.871, max 0.936
Not covered: min 0.708, max 0.824
Groups separated. Suggested threshold (middle of the gap): 0.848
With it: 0 of 12 covered questions would get 'no sé'.
```

- Los grupos **siguen separados**: con respuesta, de 0.871 a 0.936; sin respuesta, de 0.708 a 0.824.
- Solo cambió una puntuación: la pregunta del REPUVE bajó de 0.916 a 0.913, por la nueva redacción de `repuve-consulta:0`.
- Con 3 decimales el script sugiere **0.848**. **`RAG_MIN_SCORE` se queda en 0.85**, como pide la instrucción 3, porque 0.85 también queda dentro del hueco (0.824 < 0.85 < 0.871).

### 4. `test_wiring.py` ya no depende del shell

```
> PRICE_MODEL=radar RAG_TOP_K=1 uv run pytest tests/test_wiring.py
tests\test_wiring.py ..........                                          [100%]
============================= 10 passed in 13.50s =============================
```

### Verificación

```
> $env:HF_HUB_OFFLINE = "1"; uv run pytest -q
239 passed in 31.37s
> uv run ruff check .
All checks passed!
> uv run ruff format --check .
55 files already formatted
> uv run lint-imports
Contracts: 13 kept, 0 broken.
```

Pruebas: 237 → **239** (`test_scores_are_cosine_similarity_not_another_distance` y `test_empty_title_is_rejected_naming_the_file`).

### Pendientes para la fase 4

1. Incluir en las evals preguntas **cercanas al umbral** (fichas técnicas como "km por litro de un Versa", 0.821).
2. **Sobreajuste de la calibración:** las 20 preguntas de `check_retrieval.py` las escribió el mismo autor que los documentos. Las evals deben usar preguntas escritas aparte.
3. **Nemotron no llamó a `search_docs`** en la pregunta de CVT y agregó información propia en la pregunta 11.
4. **Con prioridad:** Nemotron ofreció "buscar la conversión" a pesos (pregunta 3), lo que contradice la restricción de no convertir monedas.
5. Siguen los anteriores: citas de más con `RAG_TOP_K=4`, la `data_note` en inglés de Gemini, la temperatura fija de Flash-Lite, el razonamiento de Nemotron, "Pegassi" y la limitación C3 del baseline.
