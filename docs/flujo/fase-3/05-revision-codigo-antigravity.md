# Fase 3 — Revisión de código (Antigravity)

> Revisor: Antigravity.
> Rama revisada: `fase-3-rag` contra `main` (`ab8d253..f7cca4b`, 15 commits, 66 archivos).
> Documentos consultados: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-3/03-decision.md`, `docs/flujo/fase-3/04-implementacion.md`, `docs/DATOS.md`, `docs/explicaciones/fase-3.md`, `README.md`, `README.es.md`, y todo el código, scripts, configuración y pruebas del diff.

## Verificación ejecutada localmente

- `uv run ruff check .` → `All checks passed!`
- `uv run ruff format --check .` → `55 files already formatted`
- `uv run lint-imports` → `Contracts: 13 kept, 0 broken.` (`Analyzed 55 files, 116 dependencies.`)
- `$env:HF_HUB_OFFLINE="1"; uv run pytest` → `237 passed` (sin red ni llaves, 54 pruebas nuevas respecto a `main`)
- `uv run --env-file .env.example python -c "from autoprice_copilot.config import Settings; s = Settings(); print(repr(s.embedding_query_prefix), repr(s.embedding_document_prefix))"` → `'query: ' 'passage: '`
- Verificación independiente de la métrica coseno en `ChromaRetriever` (vectores unitarios idéntico, ortogonal y opuesto) → `[('a', 1.0), ('b', 0.0), ('c', -1.0)]`
- Auditoría automática de `data_docs/*.md`: 27 documentos, 143 fragmentos (109 a 786 caracteres, todos ≤ 1,000), exactamente una línea `---` por archivo, 0 URLs, 0 menciones a `NOM` o `artículo`, únicos dígitos `4x4` en tres guías de tracción, y nota de elaboración propia en los 27 archivos y en 0 fragmentos indexados.
- `uv.lock`: `torch 2.15.0+cpu` desde `https://download.pytorch.org/whl/cpu` para Linux y Windows (`torch 2.15.0` desde PyPI solo con `sys_platform == 'darwin'`), 0 paquetes `nvidia-*` de CUDA.
- Búsqueda de secretos (`nvapi-`, `AIza`, `sk-`) y rutas locales (`C:\Users\`, `C:/Users/`) en `git diff main...HEAD` y en los 15 mensajes de commit: 0 coincidencias.
- Archivos protegidos (`docs/PROYECTO.md`, `CLAUDE.md`, `.agents/`, `.claude/`): sin modificaciones.

## Resumen general

La implementación es limpia, legible y fiel a `docs/PROYECTO.md` y a las 17 instrucciones de `docs/flujo/fase-3/03-decision.md`:

- **Arquitectura y dependencias:** los 13 contratos de `import-linter` cubren la tabla obligatoria completa (incluidos `autoprice_copilot.rag` en los 4 contratos previos de librerías confinadas y los submódulos hermanos en los 2 contratos nuevos de `chromadb` y `sentence_transformers`/`torch`). `tools/docs.py` depende solo de `rag.base` y no importa `langchain_core`; `agent/citations.py` y `agent/tool_calling.py` importan `DocumentSource` solo desde `tools.models`; `wiring.py` sigue siendo el único composition root; `CarFeatures`, `CarListing` y `PriceModel` siguen intactos.
- **RAG, umbral y citas:** el chunking (`rag/documents.py`), el embedder local (`rag/embeddings.py`), Chroma sin telemetría ni función de embeddings propia (`rag/chroma_store.py`), el umbral `RAG_MIN_SCORE = 0.85` en `tools/docs.py` y las citas deterministas en `agent/citations.py` cumplen cada detalle pedido (validación de carpeta antes de `PersistentClient`, índice vacío o de otro modelo como `RetrieverNotAvailableError`, cálculo de embeddings antes de borrar el índice previo, deduplicación por `(document_id, chunk_index)`, omisión de sección vacía, aplanado de saltos de línea y citas solo cuando `completed=True`).
- **Calidad y transparencia:** funciones cortas, tipadas y sin código muerto ni sobre-ingeniería. El reporte en `04-implementacion.md`, `docs/DATOS.md`, `README.md`, `README.es.md` y `docs/explicaciones/fase-3.md` documentan con honestidad la calibración (incluido el margen estrecho) y el comportamiento real de ambos proveedores (Nemotron 10/11, Gemini 11/11).

---

## Bloqueantes

Ninguno.

---

## Recomendados

### R1. Agregar una prueba en `tests/test_rag_chroma_store.py` que verifique la métrica coseno real (no L2 por defecto)
- **Archivo:** `tests/test_rag_chroma_store.py`, función `test_search_returns_at_most_top_k_sorted_by_score_within_cosine_range` (líneas 73–81).
- **Qué está mal:** Todas las pruebas del adaptador usan `FakeEmbedder`, cuyos vectores tienen solo componentes no negativas, y solo comprueban orden y que `score` caiga en `[-1.0, 1.0]`. Si en el futuro cambiara el formato de `configuration=COSINE_CONFIGURATION` en ChromaDB y la colección cayera en silencio a su distancia por defecto (L2 al cuadrado, donde $1 - \|u - v\|^2 = 2(u \cdot v) - 1$), el orden entre vectores unitarios sería idéntico y todas las puntuaciones seguirían entre `-1.0` y `1.0`, por lo que **ninguna prueba fallaría**, aunque las puntuaciones reales cambiarían por completo (un vector ortogonal daría `-1.0` en vez de `0.0`) e invalidarían el umbral `RAG_MIN_SCORE`.
- **Por qué importa:** La calibración del umbral depende de que Chroma use similitud coseno exacta (`1 - distance == dot(u, v)`), y `configuration={"hnsw": {"space": "cosine"}}` es una API de Chroma 1.x sensible a cambios de versión.
- **Qué propongo:** Añadir una prueba pequeña en `tests/test_rag_chroma_store.py` con un embedder de 3 líneas que devuelva vectores unitarios idéntico `[1.0, 0.0]`, ortogonal `[0.0, 1.0]` y opuesto `[-1.0, 0.0]`, verificando `pytest.approx(1.0)`, `pytest.approx(0.0)` y `pytest.approx(-1.0)`.

---

## Opcionales

### O1. Rechazar encabezados `# ` vacíos con `DocumentFormatError` en `rag/documents.py`
- **Archivo:** `src/autoprice_copilot/rag/documents.py`, función `_split_title` (líneas 88–92).
- **Qué se puede mejorar:** Si un archivo empieza por `"#   \n\nTexto."`, `lines[first].startswith("# ")` es verdadero, `_split_title` devuelve `title = ""` y luego `DocumentChunk` lanza un `ValidationError` de Pydantic sin indicar el nombre del archivo en lugar de `DocumentFormatError`.
- **Qué propongo:** Extraer `title = lines[first].removeprefix(TITLE_PREFIX).strip()` y comprobar `if not title:` antes de regresar, lanzando `DocumentFormatError` con `file_name`.

### O2. Redondear a 3 decimales el punto medio en `scripts/check_retrieval.py`
- **Archivo:** `scripts/check_retrieval.py`, función `_print_best_threshold` (línea 79).
- **Qué se puede mejorar:** `round((highest_uncovered + lowest_covered) / 2, 2)` funcionó bien con el hueco actual (`0.824`–`0.871` → `0.85`), pero si el corpus cambiara y el hueco quedara por debajo de `0.01` (p. ej. `0.851` y `0.854`), redondear a 2 decimales daría `0.85`, por debajo de `highest_uncovered`, dejando pasar una pregunta sin respuesta aunque el script imprima `Groups separated`.
- **Qué propongo:** Usar `round(..., 3)` (coherente con las líneas 75–76 y 83 del mismo archivo).

### O3. Aislar las variables de entorno en `tests/test_wiring.py`
- **Archivo:** `tests/test_wiring.py`, `_index_settings` y `test_build_tools_*` (líneas 38–48 y 81–146).
- **Qué se puede mejorar:** A diferencia de `tests/test_config.py`, `tests/test_wiring.py` construye `Settings(...)` sin limpiar variables del entorno del shell (`PRICE_MODEL`, `RAG_TOP_K`, etc.). Si quien corre `pytest` tuviera `PRICE_MODEL=radar` exportado en su terminal, `test_build_tools_wires_the_price_model_and_the_listings` fallaría.
- **Qué propongo:** Limpiar en una fixture `autouse` las variables relevantes (o reutilizar una lista compartida) para que las pruebas de `wiring` no dependan del shell local.

### O4. Verificaciones pendientes para el coordinador (`06-veredicto.md`)
- **Contexto:** Desde este entorno local sin red no se puede consultar GitHub con `gh`.
- **Qué propongo:** Confirmar en `06-veredicto.md`:
  1. Con `gh pr view 3` y `gh pr checks 3`: que la descripción del PR #3 no contiene rutas locales ni secretos y que el CI sobre `f7cca4b` está en verde en Python 3.11 y 3.12.
  2. La condición de la instrucción 6 de `03-decision.md`: que el usuario confirmó haber leído los 27 documentos de `data_docs/` antes de aprobar el merge.
  3. Que este `05-revision-codigo-antigravity.md` y `06-veredicto.md` entren al PR antes del merge.


---

## Ronda 2

> Revisor: Antigravity.
> Cambios revisados: `f7cca4b..087a32d` (`git diff f7cca4b..HEAD`, 7 commits, 14 archivos) sobre la rama `fase-3-rag`.
> Documentos consultados: `docs/flujo/fase-3/06-veredicto.md` (ronda 1 y adenda), `docs/flujo/fase-3/04-implementacion.md` (sección "Correcciones (ronda 2)"), `docs/DATOS.md`, `src/autoprice_copilot/rag/documents.py`, `scripts/check_retrieval.py`, `tests/fakes.py`, `tests/test_config.py`, `tests/test_rag_chroma_store.py`, `tests/test_rag_documents.py`, `tests/test_wiring.py` y los 3 documentos modificados en `data_docs/`.

### Verificación ejecutada localmente

- `uv run ruff check .` → `All checks passed!`
- `uv run ruff format --check .` → `55 files already formatted`
- `uv run lint-imports` → `Contracts: 13 kept, 0 broken.` (`Analyzed 55 files, 116 dependencies.`)
- `$env:HF_HUB_OFFLINE="1"; uv run pytest` → `239 passed` (237 → 239, sin red ni llaves)
- `$env:PRICE_MODEL="radar"; $env:RAG_TOP_K="1"; $env:HF_HUB_OFFLINE="1"; uv run pytest tests/test_wiring.py` → `10 passed`
- Búsqueda en `data_docs/*.md` de `Profeco`, `https?://` y `www.`: 0 coincidencias.
- Revisión de los 7 mensajes de commit de la ronda 2 y archivos protegidos (`docs/PROYECTO.md`, `CLAUDE.md`, `.agents/`, `.claude/`): sin secretos, sin rutas locales y sin modificaciones en archivos protegidos.

### Confirmación de las instrucciones de `06-veredicto.md` (ronda 1 y adenda)

1. **Métrica coseno (instrucción 1 / R1):** `tests/test_rag_chroma_store.py` (`4756440`) añade `FixedVectorEmbedder` y `test_scores_are_cosine_similarity_not_another_distance` verificando `1.0`, `0.0` y `-1.0` (`pytest.approx(..., abs=1e-6)`). `04-implementacion.md` registra que la prueba falla (`-1.0 != 0.0`) al quitar `configuration=COSINE_CONFIGURATION`. Cumplida.
2. **Título vacío (instrucción 2 / O1):** `src/autoprice_copilot/rag/documents.py` (`9673ca5`) rechaza `# ` sin texto lanzando `DocumentFormatError` con el nombre del archivo, cubierto por `test_empty_title_is_rejected_naming_the_file` en `tests/test_rag_documents.py`. Cumplida.
3. **Redondeo del umbral (instrucción 3 / O2):** `scripts/check_retrieval.py` (`8201b67`) redondea e imprime el punto medio a 3 decimales (`0.848`) y mantiene `RAG_MIN_SCORE` en `0.85` (dentro del hueco `0.824`–`0.871`). Cumplida.
4. **Aislamiento de `test_wiring.py` (instrucción 4 / O3):** `SETTINGS_ENV_VARS` vive ahora en `tests/fakes.py` (`ce935a1`), reutilizada en `tests/test_config.py` (DRY) y limpiada en una fixture `autouse` de `tests/test_wiring.py`, verificado con `PRICE_MODEL=radar` y `RAG_TOP_K=1` en el entorno. Cumplida.
5. **Redacción de documentos y recalibración (instrucciones 8–14 / U1–U4):** commit separado `92e2a76` (`docs(data): soften unverified claims in rag documents`) corrige las 4 frases exactamente según la adenda en `contrato-compraventa.md` (sin Profeco; hora de entrega como acuerdo), `repuve-consulta.md` ("suele ser gratuita; confírmalo…", sin URL) y `guia-sedan-compacto.md` ("muy comunes en México"). La guardia del corpus no cambió y sigue pasando. La recalibración tras reconstruir el índice está en `04-implementacion.md` y reflejada con honestidad en `docs/DATOS.md` (`0.916 → 0.913` y punto medio `0.848` manteniendo `0.85`). Cumplidas.
6. **Documentación del flujo (instrucciones 5 y 6):** `05-revision-codigo-antigravity.md` y `06-veredicto.md` (ronda 1) entraron al PR en `0b0d556`, y `04-implementacion.md` agrega la sección "Correcciones (ronda 2)" con las salidas y los pendientes de la fase 4 (incluyendo la oferta de convertir a pesos con prioridad). Cumplida.

### Bloqueantes

Ninguno.

### Recomendados

Ninguno.

### Opcionales

Ninguno. (Solo confirmar en GitHub con `gh pr view 3` y `gh pr checks 3` la descripción del PR #3 y el CI en verde sobre `087a32d` en Python 3.11 y 3.12, e incluir esta ronda 2 de `05-revision-codigo-antigravity.md` y la ronda 2 de `06-veredicto.md` antes del merge.)
