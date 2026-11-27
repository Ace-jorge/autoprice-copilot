# Fase 3 — Revisión del plan (Antigravity)

> Revisor: Antigravity.
> Plan revisado: `docs/flujo/fase-3/01-plan.md`.
> Referencias: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-2/06-veredicto.md` y el estado actual del repositorio (`pyproject.toml`, `.env.example`, `.gitignore`, `.github/workflows/ci.yml`, `src/autoprice_copilot/schema.py`, `src/autoprice_copilot/config.py`, `src/autoprice_copilot/wiring.py`, `src/autoprice_copilot/tools/`, `src/autoprice_copilot/agent/`, `scripts/ask.py`, `tests/fakes.py`, `tests/test_config.py`, `tests/test_wiring.py`).

## Resumen general

El plan está bien acotado a la fase 3, respeta todas las restricciones centrales de `docs/PROYECTO.md` (costo cero con embeddings locales multilingües, ChromaDB local, lógica de `search_docs` sin LangChain para reutilizar en MCP, citas deterministas en código, umbral de "no sé" calibrado con datos y pruebas sin red ni llaves) y no adelanta trabajo de fases futuras (LangGraph, memoria, respaldo entre proveedores, evals ni MCP). La investigación de datasets de Hugging Face está bien fundamentada y la salida por ~25 documentos propios en `data_docs/` aplica exactamente la alternativa prevista por la especificación.

Hay **tres bloqueantes**: un hueco en los contratos de `import-linter` de `pyproject.toml` (el nuevo módulo `rag` no se agrega a los 4 contratos existentes de librerías externas confinadas), un problema real con espacios al final en `.env.example` para los prefijos `query: ` / `passage: ` de e5, y una indefinición de tipos entre `ToolCallingResult.sources` (`agent/`) y `RetrievedChunk` (`rag.base`) frente a la regla que prohíbe a `agent/` importar `rag/`. Se suman cinco recomendaciones concretas (incluyendo postura sobre las dudas 1 y 6) y tres opcionales.

---

## Bloqueantes

### B1. Contratos de `import-linter` incompletos: `autoprice_copilot.rag` queda fuera de los 4 contratos existentes de librerías confinadas
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, decisión 12 (líneas 203–217), frente a `docs/PROYECTO.md` (líneas 172–180) y `pyproject.toml` (líneas 122–187).
- **Qué está mal:** La tabla de la decisión 12 actualiza los contratos estructurales y crea dos contratos nuevos (`chromadb` y `sentence_transformers`/`torch`), pero omite agregar `autoprice_copilot.rag` a `source_modules` en los **4 contratos existentes** que confinan librerías externas en `pyproject.toml`:
  1. `sklearn` y `joblib` (`pyproject.toml`, líneas 122–137).
  2. `datasets` (`pyproject.toml`, líneas 139–153).
  3. `langchain_nvidia_ai_endpoints` (`pyproject.toml`, líneas 155–170).
  4. `langchain_google_genai` (`pyproject.toml`, líneas 172–187).
  Además, en los 2 contratos nuevos conviene explicitar los submódulos hermanos dentro de `rag/` que deben figurar en `source_modules` (si no, `rag.base` o `rag.documents` podrían importar `chromadb` o `torch` sin disparar el contrato).
- **Por qué importa:** Como `import-linter` confina librerías por lista de módulos origen (comentario en `pyproject.toml`, líneas 50–51), sin agregar `autoprice_copilot.rag` a esos 4 contratos el paquete `rag/` podría importar `sklearn`, `datasets` o SDKs de LLM y `lint-imports` reportaría `KEPT`, violando las reglas de dependencia obligatorias de `docs/PROYECTO.md`. En la fase 2 sí se actualizaron los contratos previos al crear `providers`, `tools` y `agent`.
- **Qué propongo:**
  1. Agregar `"autoprice_copilot.rag"` a `source_modules` en los 4 contratos existentes de confinamiento de librerías externas en `pyproject.toml`.
  2. En el contrato de `chromadb`, listar en `source_modules` todos los paquetes del proyecto **más** `autoprice_copilot.rag.base`, `autoprice_copilot.rag.documents` y `autoprice_copilot.rag.embeddings`.
  3. En el contrato de `sentence_transformers` y `torch`, listar todos los paquetes **más** `autoprice_copilot.rag.base`, `autoprice_copilot.rag.documents` y `autoprice_copilot.rag.chroma_store`.

### B2. Los prefijos de e5 (`query: ` y `passage: `) pierden el espacio final en `.env` si se escriben sin comillas
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, decisión 2 (línea 104) y decisión 13 (líneas 227–228).
- **Qué está mal:** El plan define `EMBEDDING_QUERY_PREFIX` como `query: ` y `EMBEDDING_DOCUMENT_PREFIX` como `passage: `, y prevé ponerlos en `.env.example`. En archivos `.env`, los parsers (incluido `uv run --env-file .env`) y los editores con recorte automático de espacios al final de línea eliminan silenciosamente los espacios finales sin comillas: `EMBEDDING_QUERY_PREFIX=query: ` se lee como `"query:"` (sin espacio).
- **Por qué importa:** Al concatenar `"query:" + pregunta` se produce `"query:¿Qué reviso?"` en vez de `"query: ¿Qué reviso?"`, rompiendo el formato con el que se entrenó `intfloat/multilingual-e5-small` y degradando en silencio los embeddings y la calibración del umbral en cuanto el usuario corre los scripts con `--env-file .env`.
- **Qué propongo:** Escribir esos valores entre comillas dobles en `.env.example` (`EMBEDDING_QUERY_PREFIX="query: "` y `EMBEDDING_DOCUMENT_PREFIX="passage: "`) con un comentario breve de una línea explicando el por qué (para conservar el espacio final), y añadir en `tests/test_config.py` (junto con las 9 variables nuevas en `SETTINGS_ENV_VARS`) una aserción explícita de que ambos prefijos conservan el espacio final.

### B3. Indefinición del tipo de `ToolCallingResult.sources` frente a la regla de dependencia `agent/` ↛ `rag/`
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, tabla de archivos (líneas 58, 62–63), decisión 4 (líneas 119–125), decisión 5 (línea 138), decisión 7 (líneas 153–161), decisión 12 (línea 212) y líneas 250–251, frente a `docs/PROYECTO.md` (línea 168).
- **Qué está mal:** El plan indica que:
  - `RetrievedChunk` vive en `rag/base.py`;
  - `SearchDocsResult.sources` usa `RetrievedChunk`;
  - `agent/citations.py` (`collect_sources`, `append_sources`) y `agent/tool_calling.py` (`ToolCallingResult.sources`) trabajan con esas fuentes;
  - y a la vez `agent/` tiene prohibido importar `autoprice_copilot.rag` de forma directa (`import-linter` y tabla de `docs/PROYECTO.md`: `agent/` solo importa `tools/`, `providers/`, `schema`, `config`).
  El plan no define qué tipo anotará `ToolCallingResult.sources` ni los parámetros/retorno de `agent/citations.py` sin violar esa regla.
- **Por qué importa:** Todo el código en `src/` lleva type hints y modelos Pydantic. Si `agent/citations.py` o `agent/tool_calling.py` importan `RetrievedChunk` desde `autoprice_copilot.rag.base`, rompen el contrato de `import-linter` y la tabla obligatoria de `docs/PROYECTO.md`.
- **Qué propongo:** Definir explícitamente en `03-decision.md` cuál de estas dos opciones simples se usa antes de implementar:
  - **Opción A (recomendada, KISS y limpia):** definir un modelo pequeño `DocumentCitation` (o `SourceCitation`, frozen) en `agent/citations.py` con solo los campos que se citan (`document_id`, `title`, `section`, `chunk_index`, `text` —sin `score`, que es detalle interno de recuperación—), construido a partir de `SearchDocsResult.model_validate_json(...)` (que vive en `tools.models`). Así `agent/` solo importa `tools.models` y no depende del tipo de `rag.base`.
  - **Opción B:** exponer un alias/subclase en `tools/models.py` (como `PriceEstimateResult(PriceEstimate)` en la fase 2) para que `agent/` importe el tipo solo desde `tools.models`.

---

## Recomendados

### R1. Validar la existencia del índice antes de cargar `SentenceTransformer` en `build_retriever` y evitar crear directorios vacíos
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, decisión 4 (línea 132), decisión 9 (línea 175) y decisión 10 (líneas 182–184).
- **Qué está mal:** Según la decisión 10, `build_retriever(settings)` crea primero el embedder (`SentenceTransformerEmbedder`, que carga PyTorch y puede descargar ~470 MB la primera vez) y después instancia `ChromaRetriever`. Además, `chromadb.PersistentClient(path=chroma_dir)` crea automáticamente el directorio y un archivo `chroma.sqlite3` vacío en disco si `chroma_dir` no existe.
- **Por qué importa:** Si el índice no fue construido todavía (caso común al arrancar por primera vez, y también en la prueba "sin índice" de `tests/test_wiring.py`), el programa tardaría varios segundos (o intentaría descargar el modelo sin internet en pruebas si se olvida el monkeypatch) solo para fallar después con `RetrieverNotAvailableError`, dejando además una carpeta/SQLite vacía en disco como efecto secundario.
- **Qué propongo:**
  1. En `ChromaRetriever` (y en una función pequeña de validación en `rag/chroma_store.py`, p. ej. abrir/validar la colección), comprobar `if not chroma_dir.exists()` **antes** de instanciar `PersistentClient`, lanzando `RetrieverNotAvailableError` con la instrucción `uv run python scripts/build_index.py`.
  2. En `wiring.py`, validar que el índice existe y coincide con `embedding_model_id` y `embedding_model_revision` **antes** de llamar a `build_embedder(settings)`. Así un índice faltante o desactualizado falla al instante y sin tocar Hugging Face ni PyTorch.

### R2. Deduplicar citas por `(document_id, chunk_index)` en vez de `(document_id, section)` y sanear sección vacía y saltos de línea
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, decisión 3 (línea 112), decisión 4 (líneas 119–125), decisión 7 (líneas 154–160) y `tests/test_rag_documents.py` (línea 270).
- **Qué está mal:**
  1. La decisión 7 deduplica fuentes por `(document_id, section)`. Si una sección supera `rag_chunk_max_chars` (1,000 caracteres) y se divide en dos fragmentos que pasan el umbral, el segundo se descarta y la vista previa de la cita solo muestra el primero, aunque la respuesta haya salido del segundo.
  2. La prueba de línea 270 deja abierto si el texto anterior al primer `## ` tendrá `section=""` o `"Introducción"`. Con `section=""`, el formato de la línea 158 produciría `, sección "": "..."`.
  3. Como `load_chunks` une párrafos dentro de una sección, `chunk.text` contendrá saltos de línea (`\n\n`) que romperán visualmente la lista numerada de `append_sources`.
- **Por qué importa:** La especificación pide citar **documento y fragmento** (`docs/PROYECTO.md`, línea 80). `chunk_index` ya existe en los metadatos de Chroma (decisión 3), así que exponerlo en `RetrievedChunk` evita perder fragmentos distintos de una misma sección sin añadir complejidad.
- **Qué propongo:** Agregar `chunk_index: int` a `RetrievedChunk`, deduplicar en `collect_sources` por `(document_id, chunk_index)`, fijar `"Introducción"` cuando haya texto antes del primer `## ` (o omitir `, sección "..."` si viene vacío) y normalizar espacios/saltos de línea con `" ".join(text.split())` antes de recortar a `SOURCE_FRAGMENT_PREVIEW_CHARS`.

### R3. Evitar que la nota final de elaboración propia contamine los embeddings y cree fragmentos huérfanos
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, decisión 1 (línea 97) y decisión 3 (líneas 110–113).
- **Qué está mal:** Todos los ~25 archivos en `data_docs/` terminan con la misma nota ("Documento de elaboración propia con fines de demostración. Verifica los detalles con el fabricante o la autoridad correspondiente."). Con el chunking descrito, esa nota se incluirá en el último fragmento de cada documento —o formará un fragmento propio sin contenido técnico si la última sección ya estaba cerca de `rag_chunk_max_chars`.
- **Por qué importa:** Repetir la misma cláusula legal en los 25 últimos fragmentos mete ruido en los embeddings (preguntas con palabras como "fabricante" o "autoridad" pueden elevar falsamente la similitud de cualquier documento) y puede terminar citada como fragmento en vez del contenido útil.
- **Qué propongo:** Poner esa nota tras una línea separadora `---` al final de cada Markdown (visible para cualquier persona que abra el archivo en git) y hacer que `load_chunks` descarte el pie tras el último `---` (2–3 líneas de Python), manteniendo la prueba guardia de `tests/test_rag_documents.py` que verifica que la nota está presente en todos los archivos de `data_docs/`.

### R4. Endurecer `chroma_store.py` y `documents.py` contra bordes reales (precisión float32, `count < top_k`, reconstrucción segura y orden de archivos)
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, decisión 2 (línea 105), decisión 3 (línea 110), decisión 9 (línea 177) y `tests/test_rag_chroma_store.py` (líneas 284–286).
- **Qué está mal:**
  1. En ChromaDB con HNSW en float32 y vectores normalizados, la distancia coseno puede dar `-1e-7` (o `2.0000001`), haciendo que `1.0 - distance` quede ligeramente fuera de `[-1, 1]` (`1.0000001`), lo que rompería validaciones de rango o la aserción de línea 285.
  2. Si `collection.count() < top_k` (frecuente en pruebas con 2–3 fragmentos) o `collection.count() == 0`, pasar `n_results=top_k` genera advertencias o error en Chroma.
  3. Si `build_index` borra la colección antes de calcular los embeddings y falla la carga del modelo, deja destruido el índice anterior.
  4. `Path.glob("*.md")` no garantiza orden alfabético en Linux (ext4) frente a Windows (NTFS).
- **Por qué importa:** Son cuatro detalles de 1–2 líneas cada uno que previenen fallos intermitentes en CI (Linux) y comportamientos frágiles en reconstrucciones.
- **Qué propongo:**
  1. Acotar la puntuación con `max(-1.0, min(1.0, 1.0 - distance))`.
  2. En `ChromaRetriever.search`, devolver `[]` si `count == 0` y pasar `n_results=min(self._top_k, count)`.
  3. En `build_index`, calcular todos los embeddings **antes** de borrar y recrear la colección.
  4. En `load_chunks`, iterar sobre `sorted(docs_dir.glob("*.md"))`.

### R5. Postura sobre las dudas abiertas del plan (Duda 1 y Duda 6)
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, "Riesgos y dudas" 1 y 6 (líneas 335 y 340).
- **Qué está mal / qué decidir:** El plan deja dos decisiones abiertas para el coordinador.
- **Por qué importa:** Cerrarlas en `03-decision.md` evita bloqueos o retrabajo al implementar.
- **Qué propongo:**
  - **Duda 1 (corpus propio vs HF):** **Ratificar los ~25 documentos propios en `data_docs/`**. `DaVinciCode/Expert_Car_Reviews_Dataset` es scraping de Edmunds relicenciado por un tercero y está en inglés; usar la salida prevista por `docs/PROYECTO.md` (línea 28) es más seguro legalmente, más claro en español y cumple con "no inventar fichas de modelos". Mantener la recomendación al usuario de revisar los documentos antes del merge.
  - **Duda 6 (`env_ignore_empty=True` y prefijos vacíos):** **No modificar `env_ignore_empty=True`** (rompería `NVIDIA_API_KEY=` vacío de `.env.example`) ni construir un `EnvSettingsSource` personalizado (sobre-ingeniería / YAGNI en esta fase, donde solo se usa `multilingual-e5-small`). Aceptarlo como limitación documentada en `config.py` por ahora.

---

## Opcionales

### O1. Carga diferida de `SentenceTransformerEmbedder` al importar `wiring.py`
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, decisión 10 (líneas 181–185) y `tests/test_rag_embeddings.py` (línea 281).
- **Qué se puede mejorar:** Si `wiring.py` importa `SentenceTransformerEmbedder` al nivel superior del módulo y `rag/embeddings.py` importa `sentence_transformers` al nivel superior, importar `wiring.py` en pruebas que no usan RAG (por ejemplo `test_radar_setting_builds_the_radar_stub` o `test_build_chat_model`) cargará `torch` innecesariamente, ralentizando el arranque de `pytest`.
- **Qué propongo:** Importar `SentenceTransformerEmbedder` dentro de `build_embedder(settings)` (o importar `SentenceTransformer` dentro de `SentenceTransformerEmbedder.__init__`), manteniendo el mismo patrón ágil de `providers/factory.py`.

### O2. Soportar dos conjuntos válidos de tools en `scripts/ask.py` para la pregunta 10
- **Referencia:** `docs/flujo/fase-3/01-plan.md`, plan de pruebas (línea 328) y `scripts/ask.py` (líneas 33–38 y 126–128).
- **Qué se puede mejorar:** La pregunta 10 ("¿Cuál es la capital de Francia?") acepta dos resultados válidos ("ninguna tool **o** `search_docs` con `found=false`"), pero `LiveQuestion.expected_tools` actualmente compara contra un único `frozenset[str]`, por lo que uno de los dos casos válidos imprimiría `Tools as expected: NO`.
- **Qué propongo:** Permitir un conjunto de combinaciones aceptadas en `LiveQuestion` (o ajustar la comprobación en 1–2 líneas) al agregar las preguntas de la fase 3 en `scripts/ask.py`.

### O3. Centralizar las constantes de nombres de las tres tools en `tools/models.py`
- **Referencia:** `docs/flujo/fase-3/01-plan.md` (línea 58), `src/autoprice_copilot/tools/langchain_tools.py` (líneas 53 y 57) y `scripts/ask.py` (líneas 27–28).
- **Qué se puede mejorar:** El plan introduce `SEARCH_DOCS_TOOL_NAME` en `tools/models.py`, mientras `"estimate_price"` y `"search_similar_listings"` siguen duplicados como literales entre `langchain_tools.py` y `scripts/ask.py`.
- **Qué propongo:** Ya que se agrega `SEARCH_DOCS_TOOL_NAME`, definir también `ESTIMATE_PRICE_TOOL_NAME` y `SEARCH_SIMILAR_LISTINGS_TOOL_NAME` en `tools/models.py` y reutilizarlas en `langchain_tools.py` y `scripts/ask.py` (son 2 líneas y evita strings mágicos repetidos).
