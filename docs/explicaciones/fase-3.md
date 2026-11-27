# Fase 3 explicada: el asistente busca en documentos y cita la fuente (RAG)

## Qué problema resuelve

En la fase 2 el asistente ya sabía calcular precios con nuestras herramientas. Pero si alguien pregunta "¿qué reviso en el REPUVE antes de comprar?", el LLM solo tiene su memoria. Puede contestar algo que suena bien y es falso, y no hay forma de saber de dónde lo sacó.

**RAG** (*Retrieval-Augmented Generation*, generación aumentada con recuperación) resuelve eso en dos pasos:

1. **Recuperar:** antes de contestar, buscamos en **nuestros documentos** los fragmentos que más se parecen a la pregunta.
2. **Generar:** le damos esos fragmentos al LLM y le pedimos que conteste **solo con eso**.

Esta fase entrega:

1. **27 documentos propios en español** (`data_docs/`) sobre trámites de compra en México, inspección, mantenimiento y conceptos técnicos.
2. **Embeddings locales:** cada fragmento se convierte en un vector con un modelo que corre en tu computadora, sin llave y sin costo.
3. **Una base de datos vectorial (ChromaDB)** que guarda esos vectores y encuentra los más parecidos a una pregunta.
4. **La tool `search_docs`**, con un **umbral de "no sé"**: si nada se parece lo suficiente, lo dice en vez de entregar fragmentos dudosos.
5. **Citas obligatorias:** el código agrega al final de la respuesta de qué documento y de qué fragmento salió la información.

## Cómo funciona paso a paso

### 1. Partir los documentos en fragmentos (chunking)

Un documento completo es demasiado grande y mezcla temas. Lo partimos por secciones (`## `) y, dentro de cada sección, juntamos párrafos completos hasta 1000 caracteres:

```python
def split_document(file_name: str, markdown: str, max_chars: int) -> list[DocumentChunk]:
    """Split one document by sections, packing whole paragraphs up to ``max_chars``."""
    title, body = _split_title(file_name, _without_footer(markdown.splitlines()))
    document_id = Path(file_name).stem
    chunks: list[DocumentChunk] = []
    for section, paragraphs in _sections(body):
        for text in _pack(paragraphs, max_chars):
            chunks.append(DocumentChunk(document_id=document_id, title=title, ...))
    return chunks
```

- Cortamos en límites de **párrafo**, no a la mitad de una oración.
- `_without_footer` quita la nota "Documento de elaboración propia…" que va al final de cada archivo, después de `---`. Si la dejáramos, la misma frase aparecería en 27 fragmentos y metería ruido en la búsqueda.
- Al fragmento le ponemos delante su título y su sección antes de convertirlo en vector (`"Consulta en el REPUVE — Qué revisar: …"`). Así, un fragmento que dice "revisa que el número coincida" no pierde de qué trata.

### 2. Convertir texto en vectores (embeddings)

Un **embedding** es una lista de números (aquí, 384) que representa el **significado** de un texto. Dos textos que dicen cosas parecidas quedan cerca, aunque usen palabras distintas ("auto robado" y "reporte de robo").

```python
class SentenceTransformerEmbedder:
    def embed_query(self, text: str) -> list[float]:
        return self._encode([f"{self._query_prefix}{text}"])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, normalize_embeddings=True, ...)
        return vectors.tolist()
```

- El modelo es `intfloat/multilingual-e5-small`: **multilingüe** (las preguntas son en español), con licencia MIT y lo bastante liviano para correr en CPU.
- Lo fijamos a una **revisión exacta**. Si el modelo cambiara en Hugging Face, los vectores cambiarían y el umbral calibrado dejaría de valer.
- e5 pide prefijos: `query: ` para la pregunta y `passage: ` para los fragmentos.
- **Normalizamos** los vectores (largo 1). Así la similitud coseno va de −1 a 1 y es fácil de comparar.

### 3. Guardar y buscar en ChromaDB (la base vectorial)

`build_index` guarda cada fragmento con su vector y sus **metadatos** (documento, título, sección, número de fragmento). `ChromaRetriever.search` convierte la pregunta en vector y le pide a Chroma los más cercanos:

```python
result = self._collection.query(
    query_embeddings=[self._embedder.embed_query(query)],
    n_results=min(self._top_k, self._count()),
    include=["documents", "metadatas", "distances"],
)
```

Detalles que evitan errores silenciosos:

- **Nosotros calculamos los vectores**, no Chroma. Así Chroma no descarga su propio modelo, que además solo sirve para inglés.
- El índice guarda **con qué modelo se construyó**. Si cambias `EMBEDDING_MODEL_ID` y no reconstruyes, el retriever falla con un mensaje claro en vez de devolver resultados sin sentido.
- Un índice **vacío o inexistente es un error**, no una lista vacía. Si no, se vería igual que un "no encontré nada", que es otra cosa.

### 4. La tool `search_docs` y el umbral de "no sé"

```python
def search_docs(retriever: Retriever, request: SearchDocsInput, min_score: float):
    try:
        chunks = retriever.search(request.query)
    except RetrieverNotAvailableError as error:
        return ToolError(error_code="docs_unavailable", message=str(error))
    relevant = [chunk for chunk in chunks if chunk.score >= min_score]
    if not relevant:
        return SearchDocsResult(found=False, sources=[], note=NOT_FOUND_NOTE)
    return SearchDocsResult(found=True, sources=relevant)
```

Una base vectorial **siempre** devuelve "lo más parecido", aunque no tenga nada que ver con la pregunta. Si preguntas "¿cuál es la capital de Francia?", algún fragmento va a quedar primero. El umbral (`RAG_MIN_SCORE`) es la línea que separa "esto sí es relevante" de "esto solo es lo menos lejano".

### 5. Calibrar el umbral con datos

No elegí 0.5 ni 0.8 "porque suena bien". `scripts/check_retrieval.py` corre 20 preguntas: 12 que los documentos **sí** responden y 8 que **no** (fichas técnicas de modelos y temas ajenos):

- Con respuesta: puntuaciones de **0.871 a 0.936**.
- Sin respuesta: de **0.708 a 0.824**.

Los grupos no se enciman, así que elegí el **punto medio del hueco: 0.85**. Deja margen hacia los dos lados. Si se hubieran encimado, la regla era preferir decir "no sé" de más antes que dejar pasar fragmentos irrelevantes.

### 6. Las citas las pone el código

```python
def collect_sources(records: Sequence[ToolOutput]) -> list[DocumentSource]:
    sources: dict[tuple[str, int], DocumentSource] = {}
    for record in records:
        if record.name != SEARCH_DOCS_TOOL_NAME:
            continue
        try:
            result = SearchDocsResult.model_validate_json(record.output)
        except ValidationError:
            continue  # a ToolError: nothing was found, so there is nothing to cite
        for source in result.sources if result.found else []:
            sources.setdefault((source.document_id, source.chunk_index), source)
    return list(sources.values())
```

Después de que el LLM contesta, el ciclo junta las fuentes de `search_docs` y agrega un bloque como este:

```
Fuentes:
1. Consulta en el REPUVE (repuve-consulta), sección "Qué revisar en el resultado": "- Que el auto no tenga reporte de robo vigente. …"
```

Si dependiera del LLM, una respuesta sin cita sería un error que solo se ve en vivo. Así es **determinista** y se prueba sin internet.

### 7. Lo que pasó en vivo

Con las mismas 11 preguntas, Gemini acertó 11 y Nemotron 10:

- **Los dos dijeron "no sé"** con el Lamborghini Countach: el umbral descartó todo y ninguno dio una cifra.
- **Nemotron no llamó a `search_docs`** en la pregunta de CVT contra automática: contestó con su propia memoria. El código no puede obligar al LLM a usar una herramienta. Eso se mide en la fase 4.

## Por qué se eligió así

| Decisión | Alternativas descartadas | Por qué |
|---|---|---|
| Documentos propios | `DaVinciCode/Expert_Car_Reviews_Dataset` (dice `apache-2.0`, pero es texto copiado de Edmunds); `Mr-Bridge/american-car-specs` (sin licencia abierta) | Quien copia contenido ajeno no puede relicenciarlo. La spec prevé esta salida. |
| `multilingual-e5-small` | `paraphrase-multilingual-MiniLM` (corta a 128 tokens, no está entrenado para búsqueda); `e5-base` o `bge-m3` (de 2 a 5 veces más pesados) | Multilingüe, MIT, entrenado para pregunta-contra-párrafo y liviano. |
| Chunking propio por secciones | `langchain-text-splitters`; cortar cada N caracteres | Son ~40 líneas contra una dependencia más, y cortar a ciegas parte oraciones. |
| Chroma directo | `langchain-chroma` | Ataría `rag/` y el futuro servidor MCP a LangChain. |
| Umbral en la tool | Umbral dentro del retriever; dejar que el LLM decida | La política de "no sé" queda en un solo lugar que se prueba con un retriever falso. |
| Citas en código | Pedirle al LLM que cite y validarlo con regex | Frágil y distinto entre proveedores. |
| `torch` solo de CPU | `torch` de PyPI | La versión de PyPI para Linux trae CUDA (varios GB) que ni el CI ni una laptop sin GPU usan. |

## Arquitectura y principios en esta fase

| Principio | Dónde está | Por qué |
|---|---|---|
| **Puertos y adaptadores** | Puerto `Retriever` en `rag/base.py`; adaptador `ChromaRetriever` en `rag/chroma_store.py` | `search_docs` no sabe que existe Chroma. Cambiar a otra base vectorial = un adaptador nuevo. |
| **SOLID I (interfaces pequeñas)** | `Retriever` tiene un método (`search`); `Embedder`, dos | Implementar uno falso para pruebas son 5 líneas. |
| **SOLID L (sustitución)** | El contrato del puerto: máximo `top_k`, de mayor a menor puntuación, índice roto = `RetrieverNotAvailableError` | Otra implementación debe comportarse igual para que la tool no lo note. |
| **SOLID S (una responsabilidad)** | `documents.py` parte, `embeddings.py` vectoriza, `chroma_store.py` guarda y busca, `tools/docs.py` decide "no sé", `agent/citations.py` cita | Cada pieza se prueba sola. |
| **SOLID D (inversión de dependencias)** | `search_docs(retriever, ...)`; `wiring.build_retriever` inyecta el concreto | Las pruebas usan `FakeRetriever` y `FakeEmbedder`, sin descargar el modelo. |
| **DRY** | `SearchDocsResult.sources` usa `RetrievedChunk` tal cual (alias `DocumentSource`); constantes de nombres de las tres tools | Los campos de una cita existen en un solo lugar. |
| **KISS** | Chunking propio de ~40 líneas; `build_langchain_tools` con 6 parámetros en vez de un objeto de configuración | Una capa más no tendría otro uso hoy. |
| **YAGNI** | Sin búsqueda híbrida, *reranker*, filtros por marca ni solapamiento de fragmentos; nombre de la colección como constante | No hacen falta con 27 documentos que nosotros estructuramos. |
| **Configuración sobre código** | Modelo, revisión, prefijos, `RAG_TOP_K`, `RAG_MIN_SCORE` y tamaño de fragmento en `config.py` | El umbral calibrado cambia con una variable. |
| **Errores explícitos** | `RetrieverNotAvailableError`, `DocumentsNotFoundError`, `DocumentFormatError`, `ToolError("docs_unavailable")` | Cada error dice qué pasó y qué comando correr. |
| **Reglas verificadas** | 13 contratos de `import-linter`; `HF_HUB_OFFLINE=1` en el CI | Solo `chroma_store.py` importa `chromadb`, solo `embeddings.py` importa `sentence_transformers`/`torch`, y `agent/` no importa `rag/`. Se comprobó que cada contrato falla si se rompe. |

**Tensiones declaradas y aceptadas por el coordinador:**

- `Embedder` es un Protocol que la spec no nombra. Vive dentro de `rag/`, las tools no lo ven, y sirve para probar el adaptador sin el modelo real.
- El modelo de embeddings sí tiene valor por defecto en el código, a diferencia de los LLM, porque un modelo local con revisión fijada no desaparece como un endpoint gratuito.
- El agente lee el JSON de `search_docs` para armar las citas; solo importa `tools.models`, lo que la tabla de dependencias permite.

## Preguntas de entrevista

**1. ¿Qué es RAG y por qué no basta con un LLM grande?**
RAG es recuperar información de tus propias fuentes y dársela al LLM para que conteste con ella. Un LLM grande sabe mucho, pero no conoce tus documentos, puede estar desactualizado y, cuando no sabe, inventa con seguridad. Con RAG la respuesta sale de documentos que yo controlo, puedo citarlos y puedo decir "no sé" cuando no hay nada. En este proyecto, la pregunta del Countach se contestó con "no tengo información" en vez de una cifra de memoria.

**2. ¿Qué es un embedding y cómo eliges el modelo?**
Es un vector de números que representa el significado de un texto: textos parecidos quedan cerca. Elegí `multilingual-e5-small` por cuatro razones. Es multilingüe y las preguntas son en español; está entrenado para búsqueda (una pregunta corta contra un párrafo); tiene licencia MIT; y corre en CPU, así que el costo es cero. Lo fijé a una revisión exacta para que los vectores y el umbral no cambien solos, y descarté uno más popular que corta los textos a 128 tokens.

**3. ¿Cómo decides si un resultado es "relevante"? ¿De dónde sale el 0.85?**
Una base vectorial siempre devuelve algo, aunque sea irrelevante, así que pongo un umbral de similitud coseno. No lo elegí a ojo: corrí 20 preguntas, 12 que los documentos responden y 8 que no. Las primeras sacaron de 0.871 a 0.936 y las segundas de 0.708 a 0.824. Elegí el punto medio del hueco, 0.85. Sé que el margen es estrecho y que 20 preguntas no son estadística; por eso la fase 4 tiene evaluaciones con más casos.

**4. ¿Cómo garantizas que las respuestas citen su fuente?**
No se lo dejo al LLM. La tool devuelve los fragmentos con sus metadatos (documento, título, sección, número de fragmento). Cuando el LLM termina, mi código junta esas fuentes, quita repetidos y agrega un bloque "Fuentes:" al final. Así la cita es determinista y la pruebo sin internet. El costo que acepto es que a veces cito un fragmento que el LLM no usó, porque es más honesto mostrar de más que de menos.

**5. ¿Qué parte del "no sé" garantiza el código y qué parte no?**
El código garantiza dos cosas, y las dos tienen pruebas automáticas: que ningún fragmento por debajo del umbral llega al LLM, y que no se agregan citas cuando no hubo resultados. Lo que no puede garantizar es que el LLM obedezca. En vivo, Nemotron contestó una pregunta técnica de memoria sin llamar a la herramienta. Por eso no basta con probar el código: hay que **medir** el comportamiento del LLM, que es justo la evaluación de la fase 4.
