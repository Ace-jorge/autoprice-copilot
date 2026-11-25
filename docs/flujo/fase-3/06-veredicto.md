# Fase 3 — Veredicto del coordinador (código)

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `docs/flujo/fase-3/03-decision.md`, `04-implementacion.md`, `05-revision-codigo-antigravity.md`, `docs/PROYECTO.md`, `CLAUDE.md`, el diff completo de `main...fase-3-rag` (`src/`, `tests/`, `scripts/`, `pyproject.toml`, `.env.example`, `ci.yml`, README) y una muestra de `data_docs/` (`repuve-consulta.md`, `verificacion-vehicular.md`, `factura-y-refacturacion.md`, más una búsqueda de cifras y afirmaciones absolutas en los 27).

## Ronda 1 (2026-11-25)

### 1. Veredicto

**CAMBIOS REQUERIDOS** (pocos y acotados)

La implementación es buena y fiel a las 17 instrucciones de `03-decision.md`. La arquitectura se respeta: `tools/docs.py` solo conoce el puerto `Retriever`, `agent/` toma `DocumentSource` de `tools.models` y nunca de `rag/`, y `wiring.py` sigue siendo el único lugar que arma las piezas concretas. El costo sigue en cero: embeddings locales, Chroma sin telemetría y `torch` de CPU sin un solo paquete CUDA. El umbral (0.85) salió de una medición y no de una suposición. La evidencia en vivo es honesta: el reporte dice que Nemotron se saltó `search_docs` en vez de ajustar el prompt para que "pasara". La muestra de documentos que revisé está bien hecha: no tiene cifras, remite a la autoridad cuando el dato cambia por estado y lo que afirma es correcto (por ejemplo, que consultar el REPUVE es gratis y se puede hacer con NIV, placa o folio, y que la factura electrónica se verifica en el SAT).

No hay bloqueantes de arquitectura ni de restricciones. Pido una ronda 2 por dos motivos:

1. **Condición de la instrucción 6 sin cumplir:** el usuario todavía no confirma que leyó los 27 documentos de `data_docs/`. Sin esa confirmación no apruebo el merge.
2. **Cuatro cambios pequeños** que protegen la calibración y la confiabilidad de las pruebas (sección 5). Ninguno pasa de unas pocas líneas.

### 2. PR, CI y verificación local

- **PR #3**, "Fase 3: RAG con embeddings locales, Chroma y search_docs con citas", `fase-3-rag` → `main`, `OPEN`, `MERGEABLE`, cabeza en `f7cca4b`.
- **CI del PR: en verde.** "Lint and tests" pasa en Python 3.11 (44 s y 51 s) y 3.12 (53 s y 52 s), en las corridas de `push` y `pull_request`.
- **Descripción del PR:** completa (resumen, tecnologías, cómo probarlo, resultado en vivo, aviso de leer los documentos, flujo y pruebas). No tiene rutas locales ni secretos. Tampoco los 15 mensajes de commit (busqué `C:/`, `Users`, `nvapi`, `AIza`).
- **Verificación local** (la corrí yo, sobre `f7cca4b`):
  - `HF_HUB_OFFLINE=1 uv run pytest` → **237 passed** (183 → 237)
  - `uv run ruff check .` → **All checks passed!**
  - `uv run ruff format --check .` → **55 files already formatted**
  - `uv run lint-imports` → **13 kept, 0 broken**
- Sin cambios en `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` ni `.agents/`. `data/` (con `data/chroma/`) sigue fuera de git.

### 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| R1 | Ninguna prueba distingue coseno de L2: si Chroma volviera a su métrica por defecto, todo seguiría en verde | **Aceptada** | Es el hueco más importante que encontró el revisor. El umbral 0.85 solo vale si `score == coseno`. Con L2 sobre vectores unitarios, el orden de los resultados no cambia, así que ninguna prueba actual lo nota, pero un vector ortogonal pasaría de 0.0 a −1.0 y la calibración dejaría de valer en silencio. `configuration={"hnsw": {"space": "cosine"}}` es una API de Chroma 1.x que puede cambiar entre versiones. Una prueba con tres vectores (idéntico, ortogonal y opuesto) lo fija (instrucción 1). |
| O1 | Un `# ` sin texto produce un `ValidationError` de Pydantic sin el nombre del archivo | **Aceptada** | La decisión pedía `DocumentFormatError` con el nombre del archivo para un documento "sin `# Título`", y un título vacío es justo eso. Son dos líneas (instrucción 2). |
| O2 | `check_retrieval.py` redondea el punto medio a 2 decimales y puede quedar por debajo de la pregunta sin respuesta más alta | **Aceptada** | Es un bug real del script, aunque hoy no se note: con un hueco de menos de 0.01, el script diría "Groups separated" y sugeriría un umbral que deja pasar una pregunta sin respuesta. El umbral sale de este script, así que debe ser correcto en el borde (instrucción 3). |
| O3 | `test_wiring.py` lee variables del shell (`PRICE_MODEL`, `RAG_*`, …) | **Aceptada** | Es el mismo tipo de falla que se corrigió en la fase 2 con `NVIDIA_BASE_URL` (commit `32dbabb`). Si alguien tiene `PRICE_MODEL=radar` exportado, una prueba falla sin que el código esté mal. Se reutiliza la lista `SETTINGS_ENV_VARS` en lugar de copiarla (DRY) (instrucción 4). |
| O4.1 | Confirmar PR, CI y descripción con `gh` | **Hecha** | Ver la sección 2. |
| O4.2 | Confirmar que el usuario leyó los 27 documentos | **Pendiente (bloquea el merge)** | Lo pido en esta ronda. Se registra en la ronda 2. |
| O4.3 | `05-revision-codigo-antigravity.md` y `06-veredicto.md` entran al PR antes del merge | **Aceptada** | Instrucción 6. |

### 4. Desviaciones y dudas de `04-implementacion.md`

| # | Tema | Decisión |
|---|---|---|
| D1 | 27 documentos (se agregó `negociacion.md`) | **Aceptada.** Cumple las reglas de redacción y es una duda real al comprar. |
| D2 / D3 | `RAG_MIN_SCORE = 0.85`, el punto medio del hueco | **Aceptada.** Es mejor regla que "el más estricto con 20/20", porque deja margen hacia los dos lados. El margen es estrecho (0.021 contra "receta de enchiladas" y 0.021 contra la llanta), y en vivo la pregunta 11 de Gemini recuperó fragmentos de 0.857 a 0.861, justo encima del umbral. **No se cambia de modelo ni de umbral en esta fase.** En la fase 4, las evals deben incluir preguntas cercanas al umbral, y el reporte debe aclarar que las 20 preguntas de calibración las escribió el mismo autor que los documentos (riesgo de sobreajuste). |
| D4 | `Protocol ToolOutput` en `citations.py` para evitar un import circular | **Aceptada.** Describe solo lo que necesitan las citas (I de SOLID) y evita el ciclo sin mover `ToolCallRecord`. |
| D5 | `build_index([])` lanza `ValueError` | **Aceptada.** Coincide con "índice vacío = índice roto". |
| D6 | `split_document` pública | **Aceptada.** Deja probar el chunking sin archivos. |
| D7 | Sin barra de progreso y log en `WARNING` en los scripts | **Aceptada.** |
| D8 | Cambio de una línea del prompt de la fase 2 | **Aceptada.** Hacía falta con tres tools y las pruebas de la fase 2 siguen igual. |
| D9 | La prueba "no carga `torch`" está en `test_rag_chroma_store.py` | **Aceptada.** |
| D10 | Dos commits intermedios que no pasan `ruff format` | **Aceptada.** Corregirlo con commits nuevos y sin reescribir el historial es lo que pide `CLAUDE.md`. El estado final y cada push están en verde. |
| Vivo | Nemotron no llamó a `search_docs` (P8), agregó datos propios (P11) y ofreció convertir a pesos (P3); Gemini copió la `data_note` en inglés | **Se aceptan como hallazgos documentados para la fase 4**, sin ajustar el prompt ahora: corregirlo con una sola corrida sería ajustar a la prueba. La de convertir a pesos va en la lista de la fase 4 **con prioridad**, porque toca una restricción de la spec (no convertir monedas). |
| Vivo | Nemotron contestó "París" sin tool (P10) | **Aceptada.** El plan aceptaba "ninguna tool" en esa pregunta: no presentó la respuesta como si viniera de los documentos ni inventó datos de autos. Si el asistente debe negarse a temas fuera de alcance, se decide con las evals de la fase 4. |
| Vivo | Citas de más con `RAG_TOP_K=4` | **Aceptada** para esta fase (riesgo 10 del plan). Se mide en la fase 4. |

### 5. Instrucciones para el desarrollador (ronda 2)

1. **Prueba de la métrica coseno** en `tests/test_rag_chroma_store.py`: un embedder de prueba con vectores unitarios en 2 dimensiones (documentos `[1, 0]`, `[0, 1]` y `[-1, 0]`; consulta `[1, 0]`). Verifica `score == pytest.approx(1.0)`, `pytest.approx(0.0)` y `pytest.approx(-1.0)`. Rómpela a propósito quitando `configuration=COSINE_CONFIGURATION` (sin commit) y pega en `04-implementacion.md` que falla.
2. **Título vacío** en `rag/documents.py`: si después de quitar `# ` el título queda vacío, lanza `DocumentFormatError` con el nombre del archivo. Agrega una prueba con `"#   \n\nTexto."`.
3. **Redondeo del umbral** en `scripts/check_retrieval.py`: el punto medio se redondea a 3 decimales y se imprime con 3. Vuelve a correr el script y pega la salida. El umbral sugerido debe seguir quedando entre 0.824 y 0.871. Si cambia respecto a 0.85 (por ejemplo, a 0.848), **no cambies** `RAG_MIN_SCORE`: 0.85 sigue dentro del hueco. Solo repórtalo.
4. **Aislar `test_wiring.py` del shell**: mueve `SETTINGS_ENV_VARS` a un lugar compartido (`tests/fakes.py` o `tests/conftest.py`), úsalo desde `test_config.py` y agrega en `test_wiring.py` una fixture `autouse` que borre esas variables con `monkeypatch.delenv`. Comprueba que pasa con `PRICE_MODEL=radar RAG_TOP_K=1 uv run pytest tests/test_wiring.py` y pega la salida.
5. En `04-implementacion.md`, agrega una sección **"Ronda 2"** (sin borrar lo anterior) con las salidas de las instrucciones 1, 3 y 4, y otra vez `ruff check`, `ruff format --check`, `lint-imports` y `HF_HUB_OFFLINE=1 uv run pytest`. Anota en la lista de pendientes para la fase 4: preguntas cercanas al umbral en las evals, el sobreajuste de la calibración, Nemotron sin llamar a `search_docs` y la oferta de convertir a pesos.
6. Incluye `05-revision-codigo-antigravity.md` y este `06-veredicto.md` en un commit `docs:` del mismo PR #3. Sube todo a `fase-3-rag`, sin `--force`.
7. **No mergees en esta ronda.** El merge solo procede cuando la ronda 2 de este veredicto diga **APROBADO**, el CI esté en verde y esté registrado que el usuario leyó los 27 documentos.

### 6. Fuera de alcance

- Cambiar `RAG_MIN_SCORE`, `RAG_TOP_K` o el modelo de embeddings.
- Ajustar el prompt por los hallazgos en vivo (P3, P8, P10, P11 y la `data_note` en inglés): son de la fase 4.
- LangGraph, memoria, respaldo entre proveedores, evals y la comparación NVIDIA NIM vs Gemini (fase 4).
- Que el LLM elija qué fuentes citar, búsqueda híbrida, *reranker*, filtros y solapamiento entre fragmentos.
- Validar el índice antes de cargar el modelo de embeddings y la carga diferida del embedder (rechazadas en `03-decision.md`).
- Servidor MCP (fase 5), otros proveedores (fase 6), API, Streamlit, Docker y el README final (fase 7).

### 7. Adenda: lectura de los documentos por el usuario (2026-11-25)

**El usuario confirmó que leyó los 27 documentos de `data_docs/`** (condición de la instrucción 6 de `03-decision.md`) y marcó cuatro afirmaciones que no puede defender. Las verifiqué en la rama `fase-3-rag` y busqué otras menciones de instituciones (`Profeco`, `Condusef`, `SAT`, notarios, fiscalías). La única otra es la del SAT en `factura-y-refacturacion.md`, que está bien usada.

| # | Documento y texto actual | Decisión | Razón |
|---|---|---|---|
| U1 | `contrato-compraventa.md`, línea 25: "La Procuraduría Federal del Consumidor (Profeco) ofrece orientación sobre compraventa de autos usados." | **Aceptada (bloquea el merge)** | El usuario tiene razón: Profeco atiende la relación entre consumidores y proveedores, y en una venta entre particulares normalmente no interviene. El documento le atribuye a una institución mexicana un papel que no está verificado, que es justo lo que prohíbe la regla de "no inventar datos mexicanos". |
| U2 | `contrato-compraventa.md`, línea 17: "Antes de esa hora responde el vendedor; después, el comprador." | **Aceptada (bloquea el merge)** | Está escrito como si fuera una regla legal, cuando es algo que las partes acuerdan en el contrato. Un asistente que lo repita estaría dando una afirmación jurídica sin fuente. |
| U3 | `repuve-consulta.md`, línea 3: "Consultarlo es gratis" | **Aceptada** | En la sección 1 lo marqué como correcto con base en mi propio conocimiento, que es justo el mismo problema que tienen los documentos escritos por un LLM. El criterio que gana es que el dueño del proyecto tiene que poder defender cada afirmación. Suavizarla no cuesta nada y no le quita utilidad. |
| U4 | `guia-sedan-compacto.md`, línea 3: "de los autos más vendidos en México" | **Aceptada como obligatoria** (el usuario la propuso como opcional) | Es una afirmación de mercado sin fuente. Además, ese fragmento (`guia-sedan-compacto:0`) es de los más citados: apareció en 3 de las respuestas en vivo, así que se le repetiría seguido al usuario. |

**Instrucciones adicionales para el desarrollador (ronda 2):**

8. `contrato-compraventa.md`, sección de la línea 25: reemplaza las dos primeras oraciones por "Existen modelos de contrato que puedes adaptar a tu caso. Si el monto es alto o la situación es complicada, consulta a un abogado o a un notario." Que no quede ninguna mención de Profeco.
9. `contrato-compraventa.md`, línea 17: cambia la regla por un acuerdo, por ejemplo: "Conviene acordar por escrito que, antes de esa hora, cualquier multa o accidente es responsabilidad del vendedor y, después, del comprador."
10. `repuve-consulta.md`, línea 3: "Consultarlo es gratis" → "La consulta pública suele ser gratuita; confírmalo en el sitio oficial del REPUVE." Sin URL (regla de la instrucción 5 de `03-decision.md`).
11. `guia-sedan-compacto.md`, línea 3: "son de los autos más vendidos en México" → "son muy comunes en México".
12. Como cambia el texto de cuatro fragmentos, **reconstruye el índice** (`scripts/build_index.py`) y **vuelve a correr la calibración** (`scripts/check_retrieval.py`, ya con el redondeo de la instrucción 3). Pega la tabla nueva en la sección "Ronda 2" de `04-implementacion.md`. Si los grupos siguen separados y 0.85 queda dentro del hueco, `RAG_MIN_SCORE` no cambia. Si no es así, **no lo cambies**: repórtalo y decido yo. No hace falta repetir `scripts/ask.py` en vivo por estos cambios de redacción.
13. La guardia `test_repository_documents_are_valid_and_carry_the_own_work_note` sigue pasando sin cambios. No se agrega una prueba que prohíba la palabra "Profeco": sería una regla arbitraria y bloquearía una mención correcta en el futuro (por ejemplo, al comprar en un lote o una agencia, que sí son proveedores).
14. Commit separado: `docs(data): soften unverified claims in rag documents`.
