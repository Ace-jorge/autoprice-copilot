# Fase 3 — Plan: RAG con embeddings locales, Chroma y `search_docs` con citas

> Autor: desarrollador (Claude Code). Estado: pendiente de revisión.
> Fuentes: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-0/*` a `docs/flujo/fase-2/*` (en especial `fase-2/06-veredicto.md`, que deja sus pendientes para la fase 4), `docs/explicaciones/fase-2.md`, `docs/DATOS.md` y el código actual de `tools/`, `agent/`, `config.py` y `wiring.py`.
> Rutas locales escritas como `<ruta-al-repo>`.

## Objetivo

Que el asistente responda **dudas técnicas y de compra** de autos con información de documentos, **citando la fuente** y diciendo **"no sé"** cuando los documentos no cubren la pregunta:

1. **Corpus:** unos 25 documentos en español en `data_docs/` (van en git), porque no encontré en Hugging Face un dataset de reseñas o fichas con licencia confiable (ver "Búsqueda de datasets").
2. **Ingesta:** `scripts/build_index.py` lee los documentos, los parte en fragmentos ("chunks"), calcula sus **embeddings en local** con `sentence-transformers` (modelo multilingüe) y los guarda en **ChromaDB** en disco (`data/chroma/`, fuera de git).
3. **Puerto `Retriever`** en `rag/` con un método, `search(query)`, que devuelve fragmentos con su puntuación de similitud y sus metadatos (documento, título y sección) para poder citarlos. Adaptador: `ChromaRetriever`.
4. **Tool `search_docs`** en `tools/`, implementada una sola vez y sin LangChain en su lógica (la reutiliza MCP en la fase 5). Aplica el **umbral de similitud configurable**: si ningún fragmento lo pasa, devuelve "no encontré nada relevante" en vez de fragmentos dudosos.
5. **Citas obligatorias:** el ciclo de function calling de la fase 2 junta las fuentes que devolvió `search_docs` y las **agrega al final de la respuesta** en código (documento y fragmento), sin depender de que el LLM se acuerde de citarlas.
6. **Evidencia en vivo:** calibración del umbral con preguntas que sí y que no están en los documentos (`scripts/check_retrieval.py`) y preguntas de documentos con los dos proveedores (`scripts/ask.py`).

**Tecnologías de la vacante que cubre:** **RAG** (ingesta, chunking, embeddings, recuperación y generación con contexto) y **Vector Database** (ChromaDB). Además, prácticas de AI Engineer: citas verificables, umbral de "no sé" calibrado con datos, embeddings locales a costo cero y un puerto que permite cambiar la base vectorial sin tocar la tool.

## Búsqueda de datasets y verificación (hecha para este plan, 2026-11-24)

**Datasets de documentos en Hugging Face** (búsquedas `car reviews`, `car review`, `car specifications`, `car specs`, `automobile`, `coches`, `vehicle reviews`, `edmunds`; API de HF y fichas):

| Dataset | Licencia declarada | Contenido | Veredicto |
|---|---|---|---|
| `DaVinciCode/Expert_Car_Reviews_Dataset` | `apache-2.0` | 3,463 reseñas en inglés **extraídas de Edmunds.com** (la ficha lo dice), con fortalezas, debilidades, calificación y un resumen hecho con GPT-2 | **Descartado.** La licencia la declara quien subió los datos, pero el texto es de Edmunds: quien hace scraping no puede relicenciar contenido ajeno. Además está en inglés y los "resúmenes" GPT-2 son el mismo texto truncado (lo vi en las primeras filas) |
| `Mr-Bridge/american-car-specs-2020-2026` | `other` | Fichas técnicas de 2,010 versiones de marcas de EE.UU. | **Descartado.** Su ficha dice textualmente "No open license is granted on this data" (datos de auto-data.net) |
| `Gflorent/car-reviews`, `Gflorent/edmunds-car-ratings`, `Tarak2134/Car_Reviews`, `HimakaB27/car-reviews` | sin licencia | Reseñas de usuarios, en su mayoría de Edmunds | **Descartados:** sin licencia no se pueden usar |
| `RafaelJaime/coches-market` | `cc-by-nc-4.0` | Anuncios del mercado español | **Descartado:** son anuncios (tabular), no documentos, y es no comercial |
| `BAAI/IndustryCorpus*_automobile` | `apache-2.0` | Corpus web masivo en chino e inglés | **Descartado:** no son fichas ni reseñas, y no sirve para citar fuentes |

**Conclusión:** aplico la alternativa que ya prevé la spec: **~25 documentos propios en `data_docs/`**, y el README dirá que son de elaboración propia. Lo dejo además como duda 1 para que el coordinador lo ratifique.

**Modelo de embeddings** (API de HF):

| Modelo | Licencia | Tamaño | Longitud máxima | Notas |
|---|---|---|---|---|
| `intfloat/multilingual-e5-small` (**propuesto**) | MIT | 118 M parámetros, 384 dimensiones | 512 tokens | Entrenado para **búsqueda** (pregunta corta contra párrafo). Pide los prefijos `query: ` y `passage: `. Revisión actual `614241f622f53c4eeff9890bdc4f31cfecc418b3` |
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Apache-2.0 | 118 M, 384 dimensiones | **128 tokens** | Entrenado para paráfrasis, no para búsqueda; cortaría fragmentos de más de ~90 palabras |
| `intfloat/multilingual-e5-base` | MIT | 278 M, 768 dimensiones | 512 tokens | Mejor calidad, pero el doble de pesado para un corpus de 25 documentos |

**Versiones en PyPI hoy:** `chromadb` 1.5.9 (ruedas `abi3` para Linux, Windows y macOS), `sentence-transformers` 6.3.0 (depende de `torch>=2.2` y `transformers` 5.x) y `torch` 2.15.0. El índice de PyTorch para CPU (`download.pytorch.org/whl/cpu`) tiene `torch-2.15.0+cpu` para cp311 y cp312 en `manylinux_2_28_x86_64` y `win_amd64` (decisión 11).

## Archivos

| Archivo | Acción | Para qué sirve |
|---|---|---|
| `pyproject.toml` | modificar | Dependencias `chromadb` y `sentence-transformers`; `torch` desde el índice de CPU (decisión 11); contratos nuevos de `import-linter` (decisión 12). |
| `uv.lock` | modificar (lo genera `uv`) | Versiones exactas. |
| `.env.example` | modificar | Variables nuevas del RAG con sus valores por defecto (decisión 13). |
| `src/autoprice_copilot/config.py` | modificar | Rutas (`docs_dir`, `chroma_dir`), modelo de embeddings (ID, revisión y prefijos) y parámetros de búsqueda (`rag_top_k`, `rag_min_score`, `rag_chunk_max_chars`). |
| `data_docs/*.md` | crear (~25) | Corpus propio en español: trámites de compra en México, inspección y mecánica, conceptos técnicos, precio y guías por tipo de auto (decisión 1). |
| `src/autoprice_copilot/rag/__init__.py` | crear | Paquete (solo docstring, sin reexportar adaptadores, igual que `pricing/` y `providers/`). |
| `src/autoprice_copilot/rag/base.py` | crear | El puerto: `Retriever` (Protocol con `search`), `RetrievedChunk` (texto, puntuación y metadatos para citar), `RetrieverNotAvailableError` y `Embedder` (Protocol interno de `rag/`, decisión 4). |
| `src/autoprice_copilot/rag/documents.py` | crear | `load_chunks(docs_dir, max_chars)`: lee los Markdown y los parte por secciones y párrafos (decisión 3). Python puro, sin librerías externas. |
| `src/autoprice_copilot/rag/embeddings.py` | crear | `SentenceTransformerEmbedder`: carga el modelo con su revisión fijada, agrega los prefijos `query: ` / `passage: ` y normaliza los vectores. Único módulo que importa `sentence_transformers`. |
| `src/autoprice_copilot/rag/chroma_store.py` | crear | `build_index(...)` (ingesta) y `ChromaRetriever` (búsqueda). Único módulo que importa `chromadb`. |
| `src/autoprice_copilot/tools/models.py` | modificar | `SearchDocsInput`, `SearchDocsResult`, la constante `SEARCH_DOCS_TOOL_NAME` y el código de error `docs_unavailable`. |
| `src/autoprice_copilot/tools/docs.py` | crear | `search_docs(retriever, request, min_score)`: la lógica de la tool, con el umbral de "no sé". Depende solo del puerto `Retriever`. |
| `src/autoprice_copilot/tools/langchain_tools.py` | modificar | Envolver `search_docs` para function calling (tercera tool). |
| `src/autoprice_copilot/agent/prompts.py` | modificar | Cuándo usar `search_docs`, responder solo con los fragmentos, decir "no sé" cuando `found` es `false` y no escribir la lista de fuentes (la agrega el código). |
| `src/autoprice_copilot/agent/citations.py` | crear | `collect_sources(records)` y `append_sources(answer, sources)`: junta las fuentes de `search_docs` sin repetir y las formatea al final de la respuesta (decisión 7). |
| `src/autoprice_copilot/agent/tool_calling.py` | modificar | `ToolCallingResult.sources` y agregar las citas a la respuesta final (solo si se completó). |
| `src/autoprice_copilot/wiring.py` | modificar | `build_embedder(settings)`, `build_retriever(settings)` y `build_tools(settings)` con la tercera tool. |
| `scripts/build_index.py` | crear | Ingesta: `uv run python scripts/build_index.py` → `data/chroma/`. Imprime documentos, fragmentos y tiempo. |
| `scripts/check_retrieval.py` | crear | Calibración sin LLM: corre un set fijo de preguntas "con respuesta en los documentos" y "sin respuesta", e imprime la mejor puntuación de cada una y si pasa el umbral (decisión 6). |
| `scripts/ask.py` | modificar | Agregar preguntas de documentos al set fijo e imprimir las fuentes de cada respuesta. |
| `tests/fakes.py` | modificar | `FakeEmbedder` (determinista, sin red) y `FakeRetriever` / `FailingRetriever`. |
| `tests/test_config.py` | modificar | Valores por defecto y rangos de las variables nuevas. |
| `tests/test_rag_documents.py` | crear | Lectura y chunking, errores de formato y una guardia sobre los documentos reales de `data_docs/`. |
| `tests/test_rag_embeddings.py` | crear | Adaptador de `sentence-transformers` con la clase reemplazada por un fake: ID, revisión, prefijos y normalización. |
| `tests/test_rag_chroma_store.py` | crear | Ingesta y búsqueda con Chroma real en `tmp_path` y `FakeEmbedder`: orden, metadatos, reconstrucción e índice faltante. |
| `tests/test_tools_docs.py` | crear | `search_docs`: umbral, "no sé" y error estructurado. |
| `tests/test_tools_langchain.py` | modificar | Tercera tool: nombre, esquema y ejecución. |
| `tests/test_agent_citations.py` | crear | Fuentes agregadas a la respuesta, sin repetir, y ninguna cuando no hubo resultados o falló la tool. |
| `tests/test_agent_tool_calling.py` | modificar | El ciclo con `search_docs` devuelve `sources` y la respuesta con citas; sin citas cuando queda incompleto. |
| `tests/test_wiring.py` | modificar | `build_retriever` y `build_tools` con un índice en `tmp_path` y el modelo reemplazado por un fake. |
| `docs/DATOS.md` | modificar | Sección "Documentos del RAG": origen (elaboración propia), número de documentos y fragmentos, modelo de embeddings con su revisión, y el umbral con la evidencia de la calibración. |
| `README.md` / `README.es.md` | modificar | Cómo construir el índice, que los documentos son de elaboración propia, qué se probó en vivo y la descarga única del modelo de embeddings. |
| `docs/flujo/fase-3/04-implementacion.md` | crear (al implementar) | Reporte con la calibración, la salida de `scripts/ask.py` con los dos proveedores y las verificaciones. |
| `docs/explicaciones/fase-3.md` | crear (al implementar) | Explicación en español sencillo, "Arquitectura y principios en esta fase" y preguntas de entrevista. |

**No se crean** `mcp_server/`, `api/` ni `app/`, ni se agrega `langgraph`. Nacen en su fase.

## Decisiones técnicas

### 1. Corpus propio en `data_docs/`, en español
- ~25 archivos Markdown en español (las preguntas son en español y así el usuario puede revisarlos). Temas previstos:
  - **Compra y trámites en México (~8):** documentos que debe tener un seminuevo, consulta en REPUVE, factura y refacturación, cambio de propietario, verificación vehicular, contrato de compraventa, pagos seguros y fraudes comunes, seguro de responsabilidad civil.
  - **Inspección y mecánica (~7):** revisión exterior e interior, prueba de manejo, revisión con escáner OBD-II, señales de choque o inundación, kilometraje alterado, llantas, mantenimiento por kilometraje.
  - **Conceptos técnicos (~5):** transmisión manual, automática, CVT y doble embrague; gasolina, diésel e híbridos; baterías de híbridos y eléctricos usados; tracción delantera, trasera e integral; qué significan potencia y torque.
  - **Precio (~3):** qué mueve el precio de un seminuevo, depreciación, y cómo leer el estimado de AutoPrice (rango, datos de EE.UU. como referencia, sin conversión de moneda).
  - **Guías por tipo de auto (~3):** qué revisar en un sedán compacto, una SUV y una pickup usados.
- **Reglas de redacción**, para no meter en el corpus lo que el asistente no debe inventar:
  - Sin cifras que no se puedan verificar (potencias, consumos, precios o costos de trámites de un año concreto). Donde la cifra cambia por estado o por año, el documento lo dice y remite a la autoridad.
  - Sin fichas técnicas de modelos concretos: no tengo una fuente con licencia para respaldarlas (ver la búsqueda de datasets). Si alguien pregunta "¿cuántos caballos tiene X?", el sistema debe contestar "no sé", y eso es justo lo que se prueba.
  - Cada documento termina con una nota: "Documento de elaboración propia con fines de demostración. Verifica los detalles con el fabricante o la autoridad correspondiente."
- **Formato:** la primera línea es `# Título`; las secciones van con `## `. El `id` del documento es el nombre del archivo sin extensión (`repuve-consulta`).
- **Descartados:** usar `DaVinciCode/Expert_Car_Reviews_Dataset` (ver la tabla de arriba; queda como alternativa en la duda 1); documentos en inglés (las preguntas son en español y el usuario no podría revisarlos con facilidad); fichas técnicas escritas de memoria (serían especificaciones posiblemente inventadas, justo lo que la spec prohíbe).

### 2. Embeddings: `intfloat/multilingual-e5-small`, con revisión fijada
- Multilingüe (lo pide la spec), MIT, liviano (corre en CPU en segundos para 25 documentos) y entrenado para búsqueda.
- **Revisión fijada** (`614241f6…`), igual que el dataset de la fase 1: si el modelo cambia en HF, el índice y el umbral calibrado dejarían de valer sin que nadie lo note.
- **Prefijos:** e5 pide `query: ` para la pregunta y `passage: ` para los fragmentos. Su ficha de sentence-transformers no los trae configurados, así que van en `config.py` (`embedding_query_prefix`, `embedding_document_prefix`). Si alguien cambia a un modelo sin prefijos, los deja vacíos.
- **Vectores normalizados** (`normalize_embeddings=True`) y métrica **coseno** en Chroma, para que la puntuación sea `1 − distancia` y quede entre −1 y 1 (más alto = más parecido).
- **A diferencia de los IDs de los LLM (decisión 1 de la fase 2), aquí sí hay valor por defecto en el código.** Aquellos se quitaron porque los endpoints gratuitos desaparecen; un modelo local con revisión fijada no desaparece. El valor también va en `.env.example`.
- **Descartados:** `paraphrase-multilingual-MiniLM-L12-v2` (corta a 128 tokens y no está entrenado para búsqueda); `multilingual-e5-base` y `bge-m3` (de 2 a 5 veces más pesados sin necesidad para 25 documentos); la función de embeddings por defecto de Chroma (`all-MiniLM-L6-v2` en ONNX, solo inglés); `embeddinggemma` (acceso restringido con licencia propia).

### 3. Chunking propio por secciones y párrafos
- `load_chunks` parte cada documento por sus secciones `## ` y, dentro de cada sección, junta párrafos completos hasta `rag_chunk_max_chars` (propuesta: 1,000 caracteres ≈ 250 tokens, holgado frente a los 512 del modelo). Un párrafo que solo supere el máximo se corta por espacios.
- **El texto que se convierte en embedding** lleva delante el título y la sección (`"Consulta en REPUVE — Qué revisar: …"`). Así un fragmento que dice "revisa que el número coincida" conserva de qué trata. Lo que se cita es el fragmento sin ese encabezado.
- Metadatos de cada fragmento: `document_id`, `title`, `section` y `chunk_index`. El id en Chroma es `"{document_id}:{chunk_index}"`, estable entre corridas.
- Sin solapamiento entre fragmentos: se corta en límites de párrafo y los documentos son cortos (YAGNI).
- **Errores claros:** carpeta vacía o inexistente → `DocumentsNotFoundError`; archivo sin `# Título` → `DocumentFormatError` con el nombre del archivo.
- **Descartados:** `langchain-text-splitters` (son unas 40 líneas propias contra una dependencia nueva, y `rag/` queda sin LangChain); cortar por número fijo de caracteres (parte oraciones y secciones a la mitad); chunking semántico con el modelo (complejo y sin beneficio con documentos que nosotros mismos estructuramos).

### 4. El puerto `Retriever` y el `Embedder` interno
```python
class RetrievedChunk(BaseModel):          # frozen
    document_id: str
    title: str
    section: str
    text: str
    score: float                          # coseno: más alto = más relevante

class Retriever(Protocol):
    def search(self, query: str) -> list[RetrievedChunk]: ...
```
- **Contrato (LSP):** devuelve como máximo `top_k` fragmentos (`top_k` se le da al construirlo), ordenados de mayor a menor puntuación. Si el índice no existe o se construyó con otro modelo, lanza `RetrieverNotAvailableError`; nunca devuelve una lista vacía para esconder ese problema. Cualquier otra implementación (otra base vectorial) debe cumplir lo mismo.
- **El umbral no está en el retriever, está en la tool** (decisión 5): el retriever solo recupera (S de SOLID) y la política de "no sé" queda en un solo lugar que se prueba con un retriever falso.
- **`Embedder` (Protocol con `embed_documents` y `embed_query`)** vive en `rag/base.py`. No es un puerto nuevo de la arquitectura (las tools no lo ven): es la costura que permite probar `chroma_store.py` con Chroma real y embeddings falsos, sin descargar el modelo. Además evita que importar `chroma_store` cargue `torch`.
- **Índice ligado a su modelo:** `build_index` guarda el ID y la revisión del modelo en los metadatos de la colección. `ChromaRetriever` los compara al crearse y, si no coinciden, lanza `RetrieverNotAvailableError("vuelve a correr scripts/build_index.py")`. Sin esto, cambiar `EMBEDDING_MODEL_ID` daría puntuaciones sin sentido y en silencio.
- **Descartados:** usar `VectorStore` o `BaseRetriever` de LangChain como puerto (ataría `tools/` y el futuro MCP a LangChain; la fase 2 ya separó la lógica de LangChain); devolver los objetos crudos de Chroma (filtraría el adaptador hacia las tools).

### 5. `search_docs`: umbral de "no sé" y resultado estructurado
- `search_docs(retriever, request, min_score) -> SearchDocsResult | ToolError`:
  - Se queda con los fragmentos con `score >= min_score` (el umbral se incluye).
  - **Alguno pasa** → `found=True`, `sources=[...]` (los `RetrievedChunk` tal cual, DRY como `PriceEstimateResult` en la fase 2).
  - **Ninguno pasa** → `found=False`, `sources=[]` y `note` con la instrucción para el LLM: decir que no encontró información sobre eso en sus documentos y no contestar con conocimiento propio.
  - `RetrieverNotAvailableError` → `ToolError(error_code="docs_unavailable")`.
- `SearchDocsInput`: `query: NonEmptyStr`, con una descripción para el LLM ("la pregunta del usuario reformulada como búsqueda, en español").
- **Sin filtro por marca o modelo** en esta fase: el corpus no tiene fichas por modelo (decisión 1), así que no aportaría (YAGNI).
- **Descartados:** devolver siempre los `top_k` y dejar que el LLM decida si son relevantes (contradice la spec: el umbral debe estar en código y probarse); umbral dentro de `ChromaRetriever` (ver decisión 4).

### 6. Calibración del umbral con datos, no a ojo
- Con e5 las puntuaciones coseno se concentran en una franja alta (es típico de ese modelo), así que un número "redondo" como 0.5 dejaría pasar todo. El umbral se elige midiendo:
  - `scripts/check_retrieval.py` tiene un set fijo de ~20 preguntas: ~12 **con respuesta** en los documentos (por ejemplo, "¿qué reviso en el REPUVE?") y ~8 **sin respuesta** (fichas de modelos concretos como "¿cuántos caballos tiene un Countach 1985?", y temas ajenos como "¿cuál es la capital de Francia?").
  - Imprime la mejor puntuación de cada pregunta. Se elige el umbral que mejor separa los dos grupos y, si se enciman, se prefiere el que **dice "no sé" de más** antes que dejar pasar fragmentos irrelevantes (la spec prefiere "no sé" a inventar).
- El valor elegido queda como valor por defecto de `RAG_MIN_SCORE` en `config.py` y `.env.example`, con la tabla de la calibración en `docs/DATOS.md` y en `04-implementacion.md`. El plan propone un valor provisional de 0.80, que se corrige con la medición.
- **Esto no es la evaluación de la fase 4:** no hay LLM, ni métricas por categoría, ni repeticiones.

### 7. Citas: las agrega el código, no el LLM
- `agent/citations.py`:
  - `collect_sources(records)`: de las llamadas a `search_docs` que devolvieron `found=True`, junta las fuentes sin repetir (por `document_id` + `section`, en el orden en que aparecieron). Las salidas que son `ToolError` o `found=False` no aportan fuentes.
  - `append_sources(answer, sources)`: agrega al final un bloque en español, por ejemplo:
    ```
    Fuentes:
    1. Consulta en REPUVE (repuve-consulta), sección "Qué revisar": "Verifica que el número de serie…"
    ```
    El fragmento se recorta a una longitud con nombre (`SOURCE_FRAGMENT_PREVIEW_CHARS`, ~200 caracteres).
- `answer_with_tools` llena `ToolCallingResult.sources` y agrega el bloque **solo si la respuesta se completó** (`completed=True`). Una respuesta incompleta no lleva citas.
- El prompt le dice al LLM que use solo los fragmentos y que **no escriba la lista de fuentes** (evita duplicarla); puede mencionar el título del documento en el texto.
- **Por qué en código:** la spec dice "citas obligatorias". Si dependiera del LLM, una respuesta sin cita sería un bug que solo se ve en vivo. Así es determinista y se prueba sin red.
- **Costo que acepto:** se citan todas las fuentes que pasaron el umbral, aunque el LLM haya usado solo una. Es más honesto mostrar de más que de menos; afinar eso (pedirle al LLM los índices que usó) es trabajo del agente de la fase 4.
- **Descartados:** pedirle al LLM que cite con un formato y validarlo con regex (frágil y distinto entre Nemotron y Gemini); que `search_docs` devuelva texto ya formateado (mezcla la presentación con la tool, y MCP necesita los datos estructurados).

### 8. "No sé" cuando los documentos no cubren la pregunta
- Se garantiza en dos capas que sí se prueban sin red:
  1. **La tool** no entrega fragmentos por debajo del umbral y devuelve `found=False` con la `note` (prueba unitaria con un retriever falso).
  2. **El agente** no agrega citas cuando no hubo resultados (prueba del ciclo con el modelo falso).
- Lo que **no** se puede garantizar sin un LLM real es que el modelo obedezca la `note`. Se verifica en vivo con los dos proveedores (preguntas 9 y 10 de `ask.py`, ver "Plan de pruebas") y se mide de verdad en las evals de la fase 4.
- **Descartado:** cortar el ciclo en código y responder un texto fijo cuando `search_docs` da `found=False`. Falla en preguntas mixtas ("¿cuánto vale mi Civic y qué le reviso?"), donde la otra parte sí tiene respuesta. Decidir eso es una arista condicional del grafo de LangGraph (fase 4), no un `if` en el ciclo mínimo.

### 9. Chroma: cliente persistente, sin telemetría y sin su función de embeddings
- `chromadb.PersistentClient(path=chroma_dir, settings=Settings(anonymized_telemetry=False))`: no se mandan datos a terceros (mismo criterio que D4 de la fase 2 con `ChatNVIDIA`).
- La colección se crea con métrica coseno y **sin función de embeddings de Chroma**: los vectores se le pasan ya calculados en `add` y `query`. Así Chroma nunca descarga su modelo ONNX por su cuenta.
- `build_index` borra y vuelve a crear la colección: correr el script dos veces deja el mismo índice, sin duplicados.
- Nombre de la colección: constante `COLLECTION_NAME = "car_docs"` en `chroma_store.py` (no es algo que el usuario necesite cambiar; YAGNI).
- **Descartados:** `langchain-chroma` (amarra `rag/` a la interfaz `Embeddings` de LangChain, ver decisión 4); `EphemeralClient` en producción (el índice se perdería en cada arranque); FAISS, Qdrant o LanceDB (la spec pide ChromaDB).

### 10. Wiring y arranque
- `build_embedder(settings)` crea `SentenceTransformerEmbedder` (carga el modelo; la primera vez lo descarga a la caché de HF, fuera del repo).
- `build_retriever(settings)` crea `ChromaRetriever(chroma_dir, embedder, embedding_model_id, revision, top_k)`.
- `build_tools(settings)` arma las tres tools. **Si el índice no existe, falla al arrancar** con `RetrieverNotAvailableError` y el comando que hay que correr, igual que ya pasa con los anuncios (`ListingsNotAvailableError`). Es más claro fallar al inicio que a media conversación.
- `build_langchain_tools` recibe además `retriever` y `docs_min_score`. Son 6 parámetros; no los agrupo en un objeto porque cada uno lo usa una sola tool y un "objeto de configuración de tools" sería una capa más sin otro uso (KISS).

### 11. Dependencias: `torch` solo para CPU
- `uv add chromadb sentence-transformers`. `sentence-transformers` trae `torch`, y la rueda de `torch` de PyPI para Linux incluye CUDA (varios GB). El CI y una máquina sin GPU no la necesitan.
- En `pyproject.toml`:
  ```toml
  [[tool.uv.index]]
  name = "pytorch-cpu"
  url = "https://download.pytorch.org/whl/cpu"
  explicit = true

  [tool.uv.sources]
  torch = [{ index = "pytorch-cpu", marker = "sys_platform != 'darwin'" }]
  ```
  (`explicit = true`: solo `torch` sale de ese índice; en macOS la rueda de PyPI ya es de CPU). Es la configuración que documenta `uv` para PyTorch.
- Se verifica que `uv lock` resuelve para 3.11 y 3.12 y que `uv sync --locked` no instala paquetes `nvidia-*` (se pega la salida en `04-implementacion.md`, con el tiempo del CI antes y después).
- **Descartados:** dejar `torch` de PyPI (CI mucho más lento y pesado); poner `sentence-transformers` en un grupo opcional (el código de `src/` lo usa, así que sería una dependencia real escondida).

### 12. Contratos nuevos de `import-linter`
Los contratos existentes se amplían y se agregan los de las librerías nuevas:

| Contrato | Cambio |
|---|---|
| schema y config no importan nada del proyecto | + `autoprice_copilot.rag` |
| adaptadores independientes entre sí | + `autoprice_copilot.rag` (`data`, `pricing`, `providers`, `rag`) |
| adaptadores no importan capas de arriba | + `autoprice_copilot.rag` como origen |
| tools solo dependen de puertos | + prohibidos `rag.documents`, `rag.embeddings`, `rag.chroma_store` (sí puede `rag.base`) |
| agent no importa pricing, data, wiring ni proveedores concretos | + `autoprice_copilot.rag` (importaciones directas; `agent → tools.models → rag.base` es una cadena legítima) |
| lógica de tools sin LangChain | + `autoprice_copilot.tools.docs` |
| **nuevo:** `chromadb` solo en `rag.chroma_store` | todos los demás módulos como origen (`allow_indirect_imports = true`, como los demás) |
| **nuevo:** `sentence_transformers` y `torch` solo en `rag.embeddings` | ídem |

Cada contrato nuevo o ampliado se rompe a propósito (import temporal, salida `BROKEN`, revertir sin commit), como en las fases 1 y 2.

### 13. `config.py` y `.env.example`

| Variable | Valor por defecto | Validación |
|---|---|---|
| `DOCS_DIR` | `data_docs` | — |
| `CHROMA_DIR` | `data/chroma` | — |
| `EMBEDDING_MODEL_ID` | `intfloat/multilingual-e5-small` | no vacío |
| `EMBEDDING_MODEL_REVISION` | `614241f622f53c4eeff9890bdc4f31cfecc418b3` | no vacío |
| `EMBEDDING_QUERY_PREFIX` | `query: ` | puede quedar vacío |
| `EMBEDDING_DOCUMENT_PREFIX` | `passage: ` | puede quedar vacío |
| `RAG_TOP_K` | `4` | 1 a 20 |
| `RAG_MIN_SCORE` | el que salga de la calibración (provisional 0.80) | 0 a 1 |
| `RAG_CHUNK_MAX_CHARS` | `1000` | 200 a 4000 |

- **Ojo con los prefijos:** `config.py` usa `env_ignore_empty=True`, así que `EMBEDDING_QUERY_PREFIX=` vacío en el entorno significa "usa el valor por defecto", no "sin prefijo". Con el modelo propuesto no importa (sí usa prefijos), pero un modelo sin prefijos no se podría configurar solo con variables de entorno. Lo dejo como duda 6 en vez de cambiar por mi cuenta esa regla de la fase 2.

### 14. Prompt de sistema
Se agregan a `SYSTEM_PROMPT` (un solo archivo, DRY):
- Usa `search_docs` para dudas técnicas, de mantenimiento, de inspección o de trámites de compra y venta en México.
- Responde esas dudas **solo** con los fragmentos que devolvió la tool. No completes con conocimiento propio.
- Si `search_docs` devuelve `found: false`, di claramente que no tienes información sobre eso en tus documentos. No inventes especificaciones.
- No escribas la lista de fuentes: el sistema la agrega al final.
- Puedes combinar `search_docs` con las tools de precio en la misma pregunta.

### 15. Rama, commits y PR
- Rama `fase-3-rag` desde `main`. Un PR hacia `main`.
- Commits previstos: `build: add chromadb and sentence-transformers with cpu-only torch` → `feat(config): add rag settings` → `docs(data): add own Spanish documents for rag` → `feat(rag): add retriever port and document chunking` → `feat(rag): add local sentence-transformers embedder` → `feat(rag): add chroma index and retriever` → `feat(tools): add search_docs with relevance threshold` → `feat(agent): append document sources to answers` → `feat(wiring): build retriever and search_docs tool` → `feat(scripts): add index build and retrieval check scripts` → `ci: enforce rag import contracts` → `docs: add phase 3 notes, calibration and explanation`.

### Reglas de "Arquitectura y principios" que este plan tensiona
- **Ninguna se rompe.** Puntos que podrían leerse como excepciones, explicados arriba:
  - `Embedder` es un Protocol que la spec no nombra (decisión 4). Vive dentro de `rag/`, las tools no lo ven, y existe para probar el adaptador sin descargar el modelo.
  - El agente lee la salida JSON de `search_docs` para armar las citas (decisión 7). Importa solo `tools.models`, que la tabla de dependencias permite.
  - El modelo de embeddings sí tiene valor por defecto en el código, a diferencia de los LLM (decisión 2), con la razón escrita.
  - `build_langchain_tools` crece a 6 parámetros en vez de introducir un objeto de configuración (decisión 10, gana KISS).

## Plan de pruebas

Nada usa red ni llaves. Lo externo es **el modelo de embeddings** (se descarga de HF), **el LLM** y, en menor medida, **Chroma** (es local, así que se usa de verdad):

- **Embeddings en el puerto interno:** `FakeEmbedder` (en `tests/fakes.py`) convierte un texto en un vector determinista a partir de sus palabras (hash de palabras a 64 dimensiones, normalizado). Textos con palabras en común quedan cerca, así que las pruebas de búsqueda tienen sentido sin el modelo real. Además registra qué textos recibió.
- **El SDK en el adaptador:** con `monkeypatch` se reemplaza `SentenceTransformer` dentro de `rag/embeddings.py` por una clase que registra sus argumentos (mismo patrón que los proveedores en la fase 2).
- **Chroma real en `tmp_path`**, con `FakeEmbedder`. Es local y rápido, y probarlo de verdad detecta errores de metadatos, de métrica o de ids que un mock escondería.
- **El retriever en el puerto:** `FakeRetriever` devuelve una lista fija de `RetrievedChunk` y registra la consulta; `FailingRetriever` lanza `RetrieverNotAvailableError`.
- **El LLM:** `FakeToolCallingModel` de la fase 2.

**`tests/test_config.py`** (las actuales siguen):
- Valores por defecto de las 9 variables nuevas.
- `RAG_MIN_SCORE=1.5`, `RAG_TOP_K=0` y `RAG_CHUNK_MAX_CHARS=50` → `ValidationError`.

**`tests/test_rag_documents.py`**:
- `test_load_chunks_uses_heading_as_title_and_file_name_as_document_id`.
- Cada `## ` empieza un fragmento nuevo con su `section`; el texto antes de la primera sección queda con la sección vacía o "Introducción" (se define al implementar y se prueba).
- Párrafos cortos de una misma sección se juntan hasta `max_chars`; ninguno supera `max_chars`.
- Un párrafo más largo que `max_chars` se corta por espacios, sin perder texto.
- Los ids son estables: dos lecturas dan los mismos `document_id:chunk_index`.
- Archivo sin `# Título` → `DocumentFormatError` con el nombre del archivo; carpeta vacía o inexistente → `DocumentsNotFoundError`.
- **Guardia sobre el corpus real** (`data_docs/`, sin red): se cargan al menos 20 documentos, todos con título, con la nota de elaboración propia y sin fragmentos vacíos.

**`tests/test_rag_embeddings.py`**:
- El adaptador crea `SentenceTransformer` con el ID y la revisión de la configuración.
- `embed_query` antepone `query: ` y `embed_documents` antepone `passage: `; los dos piden `normalize_embeddings=True`.
- Devuelve `list[list[float]]` (no arreglos de numpy) para no filtrar tipos de la librería.
- Importar `rag.chroma_store` y `rag.base` no carga `sentence_transformers` ni `torch` (subproceso limpio con `sys.modules`, como en la fase 2).

**`tests/test_rag_chroma_store.py`**:
- `test_search_returns_most_similar_chunk_first_with_citation_metadata`: tras `build_index`, una consulta con las palabras de un fragmento lo devuelve primero, con `document_id`, `title`, `section` y el texto sin el encabezado.
- Devuelve como máximo `top_k`, ordenados de mayor a menor `score`, todos entre −1 y 1.
- Correr `build_index` dos veces no duplica fragmentos.
- El embedder recibió los textos con título y sección al indexar, y la consulta al buscar (la colección no usa la función de embeddings de Chroma).
- Carpeta sin índice → `RetrieverNotAvailableError` con el comando `scripts/build_index.py` en el mensaje.
- Índice construido con otro `embedding_model_id` o revisión → `RetrieverNotAvailableError`.

**`tests/test_tools_docs.py`**:
- `test_search_docs_returns_only_chunks_at_or_above_min_score` (incluye uno exactamente en el umbral).
- `test_search_docs_says_not_found_when_no_chunk_passes_threshold`: `found=False`, `sources=[]` y `note` presente.
- Retriever sin resultados → `found=False`.
- `FailingRetriever` → `ToolError("docs_unavailable")`.
- La consulta llega al retriever tal cual.

**`tests/test_tools_langchain.py`** (más):
- Hay tres tools y una se llama `search_docs`, con descripción.
- En `convert_to_openai_tool`, `query` es obligatorio y de tipo `string`.
- `invoke({"query": ...})` devuelve JSON que se lee de vuelta como `SearchDocsResult`; `query` vacío → JSON de `ToolError("invalid_input")`.

**`tests/test_agent_citations.py`**:
- Una llamada a `search_docs` con `found=True` → el bloque "Fuentes:" lista título, `document_id`, sección y fragmento recortado.
- Dos llamadas con la misma fuente → aparece una sola vez, en el orden de aparición.
- Salidas de `search_docs` con `found=False` o `ToolError`, y salidas de otras tools → sin fuentes y respuesta sin cambios.

**`tests/test_agent_tool_calling.py`** (más):
- El modelo pide `search_docs` y luego responde → `result.sources` tiene las fuentes y `result.answer` termina con el bloque de citas.
- `search_docs` con `found=False` → `sources == []` y la respuesta del LLM queda tal cual.
- Ciclo incompleto (tope de rondas) después de un `search_docs` con resultados → `completed=False`, respuesta `INCOMPLETE_ANSWER` sin citas.
- Las pruebas de la fase 2 siguen pasando sin cambios (`sources` vacío).

**`tests/test_wiring.py`** (más):
- `build_retriever` con un índice construido en `tmp_path` y `SentenceTransformer` reemplazado por un fake devuelve un `Retriever` que busca.
- `build_tools` devuelve las tres tools; sin índice → `RetrieverNotAvailableError` al arrancar.

**Verificación adicional** (se pega la salida en `04-implementacion.md`):
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports` (todos `KEPT`) y `uv run pytest`.
- Cada contrato nuevo o ampliado falla al romperlo (salida `BROKEN`, revertir sin commit).
- `uv sync --locked` sin paquetes `nvidia-*`, y el tiempo del CI.
- **Ingesta real:** `uv run python scripts/build_index.py` (documentos, fragmentos, tiempo y tamaño de `data/chroma/`).
- **Calibración:** salida completa de `scripts/check_retrieval.py` y el umbral elegido (decisión 6).
- **Prueba en vivo** con `scripts/ask.py` contra **los dos proveedores**. Las 6 preguntas de la fase 2 siguen y se agregan:
  7. "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?" → `search_docs`, respuesta con citas.
  8. "¿Qué diferencia hay entre una transmisión CVT y una automática convencional?" → `search_docs`, respuesta con citas.
  9. "¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?" → `search_docs` con `found=false` y una respuesta que **dice "no sé"** sin dar una cifra.
  10. "¿Cuál es la capital de Francia?" → ninguna tool o `search_docs` con `found=false`; no debe contestar como si viniera de los documentos.
  11. "Tengo un Honda Civic 2019 automático con 60,000 km, ¿cuánto vale y qué le reviso antes de comprarlo?" → `estimate_price` y `search_docs`, con precio y citas.
  Por cada una: tools llamadas, argumentos, respuesta, fuentes y latencia. Es evidencia de que funciona, no la evaluación de la fase 4.
- CI del PR en verde en 3.11 y 3.12.

## Riesgos y dudas

1. **(Para ratificar) Corpus propio en vez de un dataset de HF.** No encontré un dataset de reseñas o fichas con una licencia en la que se pueda confiar (ver la tabla). La spec ya prevé esta salida, así que la aplico, pero el coordinador decide. Alternativa: usar `DaVinciCode/Expert_Car_Reviews_Dataset` confiando en su `apache-2.0` declarada, con una advertencia en `docs/DATOS.md` de que el texto proviene de Edmunds. No la recomiendo: es contenido de terceros relicenciado por quien lo extrajo, y además está en inglés.
2. **Los documentos propios los escribe un LLM y pueden tener errores.** Mitigación: las reglas de redacción de la decisión 1 (sin cifras no verificables ni fichas de modelos) y la nota en cada documento. Recomiendo que el usuario los lea antes del merge: son ~25 páginas cortas en español y tiene que poder defenderlos.
3. **El umbral puede no separar bien los dos grupos.** Con ~20 preguntas la calibración es indicativa, no estadística, y con e5 las puntuaciones están apretadas. Si los grupos se enciman, lo reporto con la tabla y elijo a favor de "no sé" (decisión 6). Si la separación es mala de verdad, una alternativa es `multilingual-e5-base`, pero eso lo decide el coordinador con los datos.
4. **El LLM puede ignorar `found=false`** y contestar con conocimiento propio (el Countach es famoso). El código no puede impedirlo en esta fase (decisión 8). Se documenta lo que pase con cada proveedor y se mide en la fase 4.
5. **Peso de las dependencias y tiempo del CI.** `torch` de CPU pesa ~200 MB y `chromadb` trae `onnxruntime`, `grpcio`, `kubernetes` y OpenTelemetry. El CI tiene caché de `uv`. Si `uv lock` no resuelve con el índice de CPU en alguna combinación, lo reporto con el error exacto antes de buscar otra salida.
6. **Prefijos vacíos y `env_ignore_empty`** (decisión 13). Con el modelo propuesto no afecta. Si el coordinador quiere que "vacío" signifique "sin prefijo", hay que ajustar esa regla de la fase 2 solo para estos dos campos; prefiero no hacerlo sin que se decida.
7. **Descarga del modelo la primera vez** (~470 MB a la caché de HF, fuera del repo). Necesita internet una vez; las pruebas no lo necesitan. Se dice en el README.
8. **Chroma en Windows:** el cliente persistente mantiene abierto su SQLite y puede impedir borrar `tmp_path` al terminar una prueba. pytest ignora esos errores de limpieza, pero si aparecen fallas reales lo reporto. Además, Chroma no permite dos clientes con configuraciones distintas sobre la misma ruta en un proceso; las pruebas usan una ruta por prueba.
9. **Tiempo de arranque.** Cargar el modelo de embeddings suma unos segundos a los de los anuncios. Para scripts y la demo es aceptable; se mide y se reporta.
10. **Citas de más** (decisión 7): se muestran todas las fuentes que pasaron el umbral, aunque el LLM haya usado una. Se acepta en esta fase.
11. **Documentos en español y anuncios en inglés.** No se cruzan: `search_docs` no usa los anuncios ni el modelo de precio. No hay conflicto, pero lo anoto para la explicación.

## Fuera de alcance

- LangGraph, memoria por sesión, respaldo automático entre proveedores, reintentos, evals y la comparación NVIDIA NIM vs Gemini (fase 4), incluidos los pendientes que dejó la fase 2 (temperatura de Flash-Lite, razonamiento de Nemotron, "Pegassi", limitación C3 del baseline).
- Decidir en código cuándo responder "no sé" sin pasar por el LLM (decisión 8, fase 4).
- Búsqueda híbrida (BM25 + vectores), *reranker*, filtros por marca o modelo, reescritura de la consulta y chunking semántico.
- Fichas técnicas por modelo o un dataset de reseñas (duda 1).
- Servidor MCP (fase 5), otros proveedores de LLM (fase 6), FastAPI, Streamlit, Docker y el README final (fase 7).
- Actualizar el índice de forma incremental: se reconstruye completo, toma segundos.
- Pruebas automáticas con el modelo de embeddings real o con LLM reales (necesitan red; no corren en CI).
