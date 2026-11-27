# Fase 3 — Decisión del coordinador (plan)

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `docs/flujo/fase-3/01-plan.md`, `docs/flujo/fase-3/02-revision-antigravity.md`, `docs/PROYECTO.md`, `CLAUDE.md`, y el código actual de `pyproject.toml`, `.env.example`, `.github/workflows/ci.yml`, `config.py`, `wiring.py`, `providers/factory.py`, `tools/models.py` y `agent/tool_calling.py`.
> Estado del repo verificado (2026-11-24): `main` en `09bfc81` (merge del PR #2), solo `docs/flujo/fase-3/` sin rastrear. `uv run pytest` → 183 passed; `uv run ruff check .` → sin errores; `uv run lint-imports` → 11 contratos `KEPT`, 0 rotos.

## 1. Veredicto

**APROBADO CON CAMBIOS**

El plan cubre RAG y Vector DB de verdad y sin costo: embeddings locales multilingües con la revisión fijada, ChromaDB en disco sin telemetría y sin su función de embeddings, un puerto `Retriever` con un solo método, el umbral de "no sé" en la tool (no en el adaptador) y las citas agregadas por código, que no dependen de que el LLM se acuerde. Que el umbral se calibre midiendo y no a ojo, y que se prefiera "no sé" cuando los grupos se enciman, es justo lo que pide la spec. Las tensiones con los principios (el `Embedder` interno, el valor por defecto del modelo, los 6 parámetros) están declaradas y justificadas.

Los cambios cierran huecos de `import-linter`, un bug silencioso con los prefijos de e5, el tipo de `sources` en `agent/`, varios bordes de Chroma y **un error del plan que no vio el revisor**: en `uv`, `[tool.uv.sources]` solo se aplica a dependencias **directas**. Si `torch` no está en `dependencies`, el índice de CPU se ignora y el CI instala `torch` con CUDA (instrucción 1).

**Decisión sobre las dudas del plan:**

| Duda | Decisión |
|---|---|
| 1. Corpus propio vs dataset de HF | **Se ratifica el corpus propio** (~25 documentos en `data_docs/`). Hacer scraping de Edmunds y luego ponerle `apache-2.0` no vuelve legal relicenciar el texto, y además está en inglés. La spec (restricción 2) prevé esta salida. El usuario lee los documentos antes del merge (instrucción 6). |
| 2. Errores en documentos escritos por un LLM | Se aceptan las reglas de redacción del plan, más reglas extra en la instrucción 5 (nada de cifras, costos, plazos, artículos de ley ni URLs). |
| 3. El umbral puede no separar bien | Se acepta la regla del plan. Si la separación es mala de verdad, **no** se cambia a `multilingual-e5-base` por cuenta propia: se reporta con la tabla y decido yo en el veredicto. |
| 4. El LLM puede ignorar `found=false` | Se acepta: se documenta lo que pase con cada proveedor y se mide en la fase 4. No se corta el ciclo en código (decisión 8 del plan). |
| 5. Peso de dependencias | Se acepta, con la corrección de `torch` como dependencia directa (instrucción 1). |
| 6. Prefijos vacíos y `env_ignore_empty` | **No se toca `env_ignore_empty=True`** ni se escribe un `EnvSettingsSource` propio (YAGNI: hoy solo existe e5). Se documenta la limitación en un comentario de `config.py`. |
| 7, 8, 9, 10 y 11 | Se aceptan tal como están en el plan. |

## 2. Resultado de pytest, ruff y lint-imports

No aplica: es la decisión sobre el **plan**. Estado de partida en `main`: 183 passed, `ruff` sin errores, 11 contratos `KEPT`. Se corren en `06-veredicto.md` junto con el CI del PR.

## 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| B1 | Agregar `autoprice_copilot.rag` a los 4 contratos existentes de librerías confinadas y listar los submódulos hermanos de `rag/` en los 2 contratos nuevos | **Aceptada** | Es correcto: `import-linter` confina listando a todos los demás como origen, así que sin `rag` en esos contratos `rag/` podría importar `sklearn` o un SDK de LLM y todo saldría `KEPT`. En la fase 2 se hizo lo mismo al crear `providers`, `tools` y `agent`. Lista exacta en la instrucción 3. |
| B2 | Los prefijos `query: ` y `passage: ` pierden el espacio final en `.env` sin comillas | **Aceptada, con una verificación más** | El riesgo es real y silencioso: `"query:¿Qué…"` no rompe nada visible, solo degrada los embeddings y la calibración. Comillas dobles + comentario en `.env.example`. La prueba de `test_config.py` solo fija el valor por defecto; por eso se pide además verificar el archivo de verdad con `uv run --env-file .env.example` (instrucción 4). |
| B3 | Tipo de `ToolCallingResult.sources` sin romper `agent/ ↛ rag/` | **Aceptada con otra solución** | Hay que decidirlo antes de implementar, sí. Pero se rechaza la opción A (`DocumentCitation` en `agent/`): copia los campos de `RetrievedChunk` y agrega una conversión sin beneficio hoy (viola DRY). Tampoco hace falta una subclase (opción B tal cual), porque no hay nada que agregarle. Se usa un **alias de tipo** en `tools/models.py`: `DocumentSource: TypeAlias = RetrievedChunk`. `agent/` lo importa desde `tools.models`, que es la cadena `agent → tools.models → rag.base` que la tabla permite y que ya existe con `pricing.base`. Una línea, sin conversión (instrucción 9). `score` se queda: no estorba y `scripts/ask.py` lo imprime. |
| R1.1 | Comprobar que `chroma_dir` existe **antes** de crear `PersistentClient` | **Aceptada** | `PersistentClient` crea la carpeta y un SQLite vacío como efecto secundario. Con una línea de `if not chroma_dir.exists()` el error es inmediato, claro y sin dejar basura. |
| R1.2 | En `wiring.py`, validar el índice antes de cargar el modelo de embeddings | **Rechazada** | Para lograrlo hay que duplicar la validación (en `wiring` y en `ChromaRetriever`) o hacer que el embedder cargue el modelo de forma diferida, y todo es para mejorar unos segundos en un caso de error. KISS. El riesgo de descargar el modelo en pruebas se cubre de otra forma: `HF_HUB_OFFLINE=1` en CI y `SentenceTransformer` reemplazado en toda prueba que arme el retriever (instrucción 15). |
| R2 | Deduplicar por `(document_id, chunk_index)`, sección vacía y saltos de línea en la cita | **Aceptada con una precisión** | La spec pide citar "documento y fragmento". Con `(document_id, section)` se perdería el segundo fragmento de una sección larga. `chunk_index` ya existe en los metadatos, así que agregarlo a `RetrievedChunk` no cuesta nada. **Se decide:** el texto antes del primer `## ` queda con `section=""` y la cita **omite** `, sección "…"` si está vacía. No se inventa la etiqueta "Introducción". La vista previa normaliza espacios con `" ".join(text.split())` antes de recortar. |
| R3 | La nota de elaboración propia ensucia los embeddings | **Aceptada** | Repetir la misma frase en los 25 últimos fragmentos mete ruido justo con las palabras que usan las preguntas fuera de tema ("fabricante", "autoridad"), y puede mover la calibración. La nota va después de una línea `---` y `load_chunks` descarta lo que quede después de la **última** línea `---`. La nota sigue visible en git y la guardia la verifica (instrucción 5). |
| R4.1 | Acotar la puntuación a [−1, 1] | **Aceptada** | Una línea. Evita fallas intermitentes por precisión de float32. |
| R4.2 | `n_results=min(top_k, count)` y `count == 0` → `[]` | **Aceptada con cambio** | `min(top_k, count)` sí. Pero devolver `[]` con una colección vacía contradice el contrato del propio plan (decisión 4): un índice vacío es un índice roto, y una lista vacía lo escondería como un "no sé" normal. **Colección vacía → `RetrieverNotAvailableError`** con el comando para reconstruir. |
| R4.3 | Calcular los embeddings antes de borrar la colección | **Aceptada** | Si falla la carga del modelo, no se pierde el índice anterior. Reordenar líneas no cuesta nada. |
| R4.4 | `sorted(docs_dir.glob("*.md"))` | **Aceptada** | El orden de `glob` cambia entre ext4 y NTFS. Si no se ordena, los ids `document_id:chunk_index` y las pruebas pueden cambiar según la máquina. |
| R5 | Postura sobre las dudas 1 y 6 | **Aceptada** | Coincide con la decisión de arriba. |
| O1 | Importar `SentenceTransformerEmbedder` de forma diferida en `wiring.py` | **Rechazada** | No da un beneficio que se pueda medir: en una corrida de `pytest`, `torch` se carga una vez de todos modos (`test_rag_embeddings.py` y `test_wiring.py` importan `rag.embeddings` para reemplazar `SentenceTransformer`), y todos los scripts que usan `wiring` necesitan el embedder. La garantía que sí importa ya está en el plan: importar `rag.base` y `rag.chroma_store` no carga `torch` (prueba en subproceso). |
| O2 | Aceptar dos conjuntos de tools válidos en `scripts/ask.py` (pregunta 10) | **Aceptada** | Si no se hace, la evidencia en vivo mostraría "NO" en un caso correcto y confundiría al leer `04-implementacion.md`. Se resuelve con una tupla de `frozenset` aceptados. |
| O3 | Constantes para los nombres de las tres tools | **Aceptada** | Si `search_docs` tiene constante, las otras dos también. Son dos líneas y quitan strings mágicos repetidos entre `langchain_tools.py` y `scripts/ask.py`. No cambia ningún comportamiento de la fase 2. |

## 4. Instrucciones para el desarrollador

**Dependencias e infraestructura**

1. Agrega `torch` como **dependencia directa** en `[project].dependencies` (además de `chromadb` y `sentence-transformers`), con el índice `pytorch-cpu` (`explicit = true`) y `[tool.uv.sources]` como en la decisión 11. Razón: `uv` solo aplica `tool.uv.sources` a dependencias directas. En `04-implementacion.md` pega: (a) la entrada de `torch` en `uv.lock`, donde se vea la fuente `download.pytorch.org/whl/cpu` para Linux y Windows; (b) la salida de `uv sync --locked` con `uv pip list | grep -i nvidia` vacío; (c) el tiempo del job de CI antes (PR #2) y después.
2. En `.github/workflows/ci.yml` agrega `HF_HUB_OFFLINE: "1"` al `env` del job. Así, si alguna prueba intenta cargar el modelo real, falla en vez de descargarlo, y la regla "pruebas sin internet" queda verificada por el CI. Ningún otro cambio en el CI.
3. Contratos de `import-linter` (decisión 12 del plan + B1):
   - Agrega `autoprice_copilot.rag` a `source_modules` en los 4 contratos existentes de `sklearn`/`joblib`, `datasets`, `langchain_nvidia_ai_endpoints` y `langchain_google_genai`.
   - Contrato nuevo de `chromadb`: como origen, todos los paquetes del proyecto (`schema`, `config`, `data`, `pricing`, `providers`, `tools`, `agent`, `wiring`) **más** `rag.base`, `rag.documents` y `rag.embeddings`.
   - Contrato nuevo de `sentence_transformers` y `torch`: lo mismo, pero con `rag.base`, `rag.documents` y `rag.chroma_store`.
   - Agrega también `rag` a los contratos estructurales (schema/config, independencia de adaptadores, adaptadores sin capas superiores), prohíbe a `tools` los módulos `rag.documents`, `rag.embeddings` y `rag.chroma_store`, prohíbe a `agent` el paquete `autoprice_copilot.rag` (con `allow_indirect_imports = true`, que ya existe) y agrega `tools.docs` al contrato "sin LangChain".
   - Rompe a propósito cada contrato nuevo o ampliado (import temporal, salida `BROKEN`, revertir sin commit) y pega las salidas en `04-implementacion.md`.

**Configuración**

4. Agrega a `config.py` las 9 variables de la decisión 13. En `.env.example`, escribe los prefijos **entre comillas dobles** (`EMBEDDING_QUERY_PREFIX="query: "`, `EMBEDDING_DOCUMENT_PREFIX="passage: "`) con un comentario de una línea que explique por qué. En `config.py`, un comentario corto sobre la limitación de `env_ignore_empty` con prefijos vacíos (duda 6). En `test_config.py`: valores por defecto, rangos inválidos y una prueba de que los dos prefijos por defecto terminan en espacio. En `04-implementacion.md` pega la salida de `uv run --env-file .env.example python -c "from autoprice_copilot.config import Settings; s = Settings(); print(repr(s.embedding_query_prefix), repr(s.embedding_document_prefix))"`, que debe mostrar `'query: '` y `'passage: '`.

**Corpus**

5. Escribe los ~25 documentos de `data_docs/` siguiendo la decisión 1, con estas reglas extra, porque son **datos mexicanos** y no se pueden inventar:
   - Sin cifras: ni costos, ni plazos, ni multas, ni porcentajes, ni años de vigencia de una norma. Si el dato cambia por estado o por año, se dice así y se remite a la autoridad.
   - Sin números de artículos de ley, sin nombres de normas oficiales (NOM) y **sin URLs**. Se nombra a la institución (por ejemplo, "el REPUVE" o "la secretaría de movilidad de tu estado"), no una página.
   - Sin fichas de modelos concretos ni datos de marcas.
   - La nota de elaboración propia va al final, después de una línea `---`. `load_chunks` descarta lo que quede después de la última línea `---` (R3). Pruebas: el pie no aparece en ningún fragmento y la guardia del corpus real verifica que todos los archivos traen la nota.
6. En `04-implementacion.md` agrega una lista de los documentos (archivo y título) y pide de forma explícita que el usuario los lea. **El merge depende de que el usuario confirme que los leyó**; lo verifico en `06-veredicto.md`.

**RAG**

7. `RetrievedChunk` lleva `chunk_index: int` además de los campos de la decisión 4 (R2). `load_chunks` itera `sorted(docs_dir.glob("*.md"))`. El texto antes del primer `## ` queda con `section=""`.
8. `chroma_store.py`:
   - `ChromaRetriever` comprueba `chroma_dir.exists()` antes de crear `PersistentClient` y lanza `RetrieverNotAvailableError` con el comando `uv run python scripts/build_index.py`, sin crear archivos (prueba: la carpeta sigue sin existir después del error).
   - Colección vacía, o creada con otro modelo o revisión → `RetrieverNotAvailableError`. Nunca `[]` para esconder un índice roto.
   - `search` usa `n_results=min(top_k, count)` y acota la puntuación con `max(-1.0, min(1.0, 1.0 - distance))`.
   - `build_index` calcula todos los embeddings **antes** de borrar y recrear la colección. Prueba: si el embedder falla, el índice anterior sigue sirviendo para buscar.

**Tools y agente**

9. En `tools/models.py`: `DocumentSource: TypeAlias = RetrievedChunk` (con un comentario: "agent/ y mcp_server/ importan el tipo desde aquí, no desde rag/"), `SearchDocsInput`, `SearchDocsResult` (`found`, `sources: list[DocumentSource]`, `note`), el código de error `docs_unavailable` y las constantes `ESTIMATE_PRICE_TOOL_NAME`, `SEARCH_SIMILAR_LISTINGS_TOOL_NAME` y `SEARCH_DOCS_TOOL_NAME`, que se usan en `langchain_tools.py`, `agent/citations.py` y `scripts/ask.py` (O3).
10. `agent/citations.py` y `agent/tool_calling.py` anotan las fuentes como `list[DocumentSource]` importado desde `tools.models`. `collect_sources` solo lee los registros cuyo `name == SEARCH_DOCS_TOOL_NAME` y deduplica por `(document_id, chunk_index)`. Una salida que no se pueda leer como `SearchDocsResult` (por ejemplo, el JSON de un `ToolError`) se ignora capturando **solo** `ValidationError`, nunca `Exception`.
11. `append_sources`: si `section` está vacía, omite `, sección "…"`. La vista previa del fragmento se normaliza con `" ".join(text.split())` y luego se recorta a `SOURCE_FRAGMENT_PREVIEW_CHARS`. El bloque solo se agrega si `completed=True` (decisión 7).
12. El prompt (decisión 14) dice qué hacer con `found: false`, pero **no** agrega reglas de las fases 4 o 5. Las pruebas de la fase 2 tienen que seguir pasando sin cambios en lo que verifican.

**Calibración y evidencia en vivo**

13. `scripts/check_retrieval.py` con el set fijo de la decisión 6. En `04-implementacion.md` pega la tabla completa (pregunta, grupo, mejor puntuación, pasa/no pasa), el umbral elegido y por qué. Si los grupos se enciman, gana "no sé". Si la separación es mala de verdad (por ejemplo, más de 2 preguntas sin respuesta pasan el mejor umbral posible), **no cambies de modelo**: repórtalo y yo decido en el veredicto.
14. `scripts/ask.py`: agrega las preguntas 7 a 11 del plan; `expected_tools` acepta una tupla de `frozenset` válidos (O2); imprime las fuentes de cada respuesta. Córrelo contra **los dos proveedores** y pega la salida.

**Pruebas y cierre**

15. Ninguna prueba descarga el modelo ni usa red: toda prueba que llegue a `SentenceTransformerEmbedder` (incluidas las de `test_wiring.py`, también la de "sin índice") reemplaza `SentenceTransformer` con `monkeypatch`. Comprueba en local con `HF_HUB_OFFLINE=1 uv run pytest`.
16. Antes de abrir el PR, todo en verde: `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports` y `uv run pytest`. Rama `fase-3-rag`, commits de la decisión 15 del plan y un PR hacia `main`. Pega en `04-implementacion.md` el número del PR y el estado del CI en 3.11 y 3.12.
17. `docs/DATOS.md` (sección "Documentos del RAG": origen propio, número de documentos y fragmentos, modelo con licencia MIT y revisión, umbral y su calibración), `README.md` / `README.es.md` (documentos de elaboración propia, cómo construir el índice, descarga única del modelo, qué se probó en vivo) y `docs/explicaciones/fase-3.md`, con su sección "Arquitectura y principios en esta fase" y preguntas de entrevista.

## 5. Fuera de alcance

- LangGraph, memoria por sesión, respaldo automático entre proveedores, reintentos, `evals/`, `run_evals.py` y la comparación NVIDIA NIM vs Gemini (fase 4), con los pendientes que dejó la fase 2.
- Decidir en código cuándo responder "no sé" sin pasar por el LLM, y pedirle al LLM qué fuentes usó para citar solo esas (fase 4).
- Búsqueda híbrida (BM25), *reranker*, filtros por marca o modelo, reescritura de la consulta, solapamiento entre fragmentos y chunking semántico.
- Cambiar a `multilingual-e5-base` u otro modelo de embeddings sin que el coordinador lo decida.
- Fichas técnicas por modelo, datasets de reseñas y cualquier dato mexicano con cifras.
- Cambiar `env_ignore_empty` o escribir una fuente de configuración propia.
- Carga diferida del embedder en `wiring.py` (O1) y validar el índice antes de cargar el modelo (R1.2).
- Servidor MCP (fase 5), otros proveedores (fase 6), FastAPI, Streamlit, Docker y el README final (fase 7).
- Índice incremental y pruebas automáticas con el modelo de embeddings real o con LLM reales.
