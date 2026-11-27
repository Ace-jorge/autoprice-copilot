# Fase 2 — Veredicto del coordinador (código)

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `docs/flujo/fase-2/04-implementacion.md`, `docs/flujo/fase-2/05-revision-codigo-antigravity.md`, `docs/flujo/fase-2/03-decision.md` (incluido el Anexo A), `docs/PROYECTO.md` y `CLAUDE.md`.
> Código revisado: diff completo `main...fase-2-function-calling` (`d77d54a..3a3a7a7`, 18 commits, 36 archivos), con lectura completa de `src/`, `scripts/ask.py` y `.env.example`.

---

## Ronda 1 (2026-11-25)

### 1. Veredicto

**CAMBIOS REQUERIDOS** (pocos y acotados)

La implementación es buena y fiel a la fase:

- Las tools se implementan una vez y su lógica no depende de LangChain.
- La factory carga cada SDK solo cuando se pide.
- Las llaves son `SecretStr` y no hay ningún ID de modelo fijo en el código.
- Los 11 contratos cubren la tabla de reglas de dependencia y está demostrado que cada uno falla si se rompe.
- La prueba en vivo con los dos proveedores está documentada con honestidad, incluido el 4/6 de Nemotron y el cambio de prompt hecho entre las dos rondas.

Apagar la telemetría de `ChatNVIDIA` (D4) fue buen criterio.

Pido cambios porque el revisor encontró **dos bugs reales** y los reproduje en memoria. Los dos rompen la regla de "no sé antes que inventar":

- **`search_similar_listings` con un modelo sin letras ni números** (`"---"`, `"?"`) coincide con **todos** los anuncios de la marca, y si la marca tampoco tiene letras ni números, con todo el dataset. El LLM recibiría una mediana de autos que no tienen nada que ver con la pregunta.
  - Reproducido: `model="---"` → 1 coincidencia de 1 Toyota; `make="?", model="?"` → 2 de 2 anuncios.
- **El ciclo de function calling devuelve `completed=True` con una respuesta vacía** cuando el LLM manda argumentos con JSON roto.
  - Reproducido: un `AIMessage` con `invalid_tool_calls` tiene `tool_calls == []` y `text == ""`.

Los dos se arreglan con pocas líneas. No apruebo el merge mientras sigan ahí.

### 2. PR, CI y verificación local

| Verificación | Resultado |
|---|---|
| PR | **#2** "Fase 2: tools con function calling (NVIDIA NIM y Gemini)", `OPEN`, `fase-2-function-calling` → `main`, head `3a3a7a7` (igual al local y a `origin`) |
| CI del PR (`gh pr checks 2`) | **Verde**: "Lint and tests" en Python 3.11 y 3.12 `pass` (2 corridas) |
| Descripción del PR | Completa, sin rutas locales ni secretos. Faltan en la lista de documentos `02-revision-antigravity.md`, `05-…` y `06-…` (instrucción 7) |
| `uv run pytest` | **179 passed** |
| `uv run ruff check .` | All checks passed! |
| `uv run ruff format --check .` | 41 files already formatted |
| `uv run lint-imports` | **11 kept, 0 broken** |
| Secretos | `.env.example` sin llaves; el revisor buscó `nvapi-`, `AIza` y `sk-` en el diff y en los commits, sin coincidencias |
| Archivos protegidos | `docs/PROYECTO.md` solo cambia en `9bd8cd2`, con el cambio del usuario tal cual (A3.2). `CLAUDE.md`, `.claude/` y `.agents/` sin cambios |
| `05-revision-codigo-antigravity.md` | **Sin rastrear** en git: tiene que entrar al PR (instrucción 6) |

### 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| R1 | Entradas sin letras ni números coinciden con todo | **Aceptada (bloquea el merge)** | La reproduje. `set() <= cualquier_conjunto` siempre es `True`. El dataset original usa `–` como "sin dato", así que un LLM puede mandar algo así. Se arregla con un `if` (instrucción 1). |
| R2 | La prueba de "bloques no textuales" solo tiene un bloque de texto | **Aceptada** | El nombre de la prueba promete algo que no verifica. Comprobé que `AIMessage.text` de `langchain-core` 1.8.4 devuelve `"Hola"` con bloques `thinking` y `reasoning` delante, así que el cambio pasará y sí protege contra una regresión si cambia la librería. |
| R3 | `invalid_tool_calls` termina como respuesta vacía con `completed=True` | **Aceptada con ajuste (bloquea el merge)** | La reproduje. **Ajuste:** no se le devuelve al LLM un `ToolError` para que reintente. Los proveedores exigen un `ToolMessage` por cada id de llamada, y armar eso para llamadas inválidas es justo la lógica de reintentos de la fase 4. Lo simple y honesto es cortar con `completed=False`. La misma condición cubre una respuesta final **vacía** sin tools, que también llegaría al usuario como un texto en blanco (instrucción 2). |
| O1 | Aislar `NVIDIA_BASE_URL` en `test_providers.py` | **Aceptada** | Una línea. Es la misma lección de la fase 1: las pruebas no deben depender del shell de quien las corre. |
| O2 | Ratificar D1 y la opción (a) sobre el razonamiento de Nemotron | **Aceptada** | Ver la tabla de desviaciones. |
| O3 | Confirmar el CI y la descripción del PR | **Hecho** | El CI está verde y la descripción está limpia (sección 2). |

### 4. Desviaciones y dudas de `04-implementacion.md`

| # | Decisión | Razón |
|---|---|---|
| D1 `gemini-3.5-flash-lite` | **Ratificada** | `gemini-3.8-flash` dio 503 o *timeout* en 4 intentos. Flash-Lite era la alternativa prevista en el plan y en la duda 4 de la decisión. Es gratis y tiene tool calling, y el cambio es solo de configuración. |
| D2 Flash-Lite ignora la temperatura | **Aceptada, se lleva a la fase 4** | Aquí no se puede arreglar. `docs/EVALS.md` de la fase 4 tiene que decir que Gemini corre con su muestreo fijo, porque la spec pide "misma temperatura (0)" y la consistencia entre repeticiones depende de eso. |
| D3 Cambio de prompt entre rondas | **Aceptada** | La regla nueva ("nunca conviertas monedas") la exige la spec. Se documentaron las dos rondas y no se siguió ajustando el prompt para que Nemotron "pasara", que es lo que pedí. |
| D4 Telemetría de `ChatNVIDIA` apagada | **Aceptada** | No mandar datos extra a terceros es lo correcto, y queda en una constante con nombre. |
| D5 `listings: list[CarListing]` | **Aceptada** | DRY. Los tres campos en `null` cuestan pocos tokens. |
| D6 `PriceEstimateResult` hereda de `PriceEstimate` | **Aceptada** | La regla del rango sigue en un solo lugar. `pricing.base` es el puerto, así que `tools` puede importarlo. |
| D7, D8, D9 | **Aceptadas** | Quitar el historial que nadie usaba es YAGNI bien aplicado. `required_setting` evita repetir cuatro veces el mismo `if`. |
| Duda 2: Nemotron 4/6 sin razonamiento | **Opción (a)** | El razonamiento se queda apagado. Las dos fallas no inventan nada: el modelo pide datos de más. Tardar 23 s por pregunta para corregirlas no compensa, y medir ese *trade-off* con datos es justo el trabajo de las evals de la fase 4. |
| Duda 4: Gemini inventó `make: "Pegassi"` | **A la fase 4** | Es un caso perfecto para `evals/`: "argumento inventado". Esta vez no tuvo efecto (0 resultados y una respuesta correcta). |
| Dudas 5 y 6 (anuncios repetidos, rango amplio) | **Sin acción** | Fuera de alcance. El rango es honesto (fase 1). |

**Observaciones propias del coordinador:**

| # | Observación | Decisión |
|---|---|---|
| C1 | `INCOMPLETE_ANSWER` dice "se alcanzó el límite de consultas". Con R3 se usará también para otros motivos, y ese texto sería falso. | El texto pasa a ser genérico y el motivo va al log (instrucción 2). |
| C2 | `scripts/ask.py` usa `except Exception` e imprime el error. | Se acepta: es un script de verificación en vivo, no `src/`. Reporta el error y sigue con la siguiente pregunta, no lo silencia. |
| C3 | La limitación del baseline con marcas inexistentes está documentada en los README y con evidencia real (46,476 USD para un "Zentorno Turbo"). | Correcto, tal como se pidió. Sigue pendiente para la fase 4. |

### 5. Instrucciones para el desarrollador (ronda 2)

1. **`tools/listings.py`:** si `make_tokens` o `model_tokens` quedan vacíos, devuelve de inmediato `SimilarListingsResult(total_matches=0, median_price=None, currency=None, listings=[])`. Pruebas en `test_tools_listings.py`: `model="---"` con una marca que sí existe → `total_matches == 0`, y `make="?"`, `model="?"` → `total_matches == 0`.
2. **`agent/tool_calling.py`:** cuando la respuesta no trae `tool_calls`, si trae `invalid_tool_calls` **o** `response.text.strip()` está vacío, registra un `logger.warning` con el motivo y devuelve `completed=False` con `answer=INCOMPLETE_ANSWER`. Cambia `INCOMPLETE_ANSWER` a un texto genérico, por ejemplo: "No pude completar la respuesta. Intenta de nuevo o reformula la pregunta." Pruebas:
   - con `invalid_tool_calls` → `completed is False` y el modelo se llamó **1** vez;
   - con `content=""` y sin tools → `completed is False`;
   - la prueba de `MAX_TOOL_ROUNDS` sigue pasando (4 llamadas).
3. **`test_answer_text_ignores_non_text_content_blocks`:** `blocks = [{"type": "thinking", "thinking": "internal"}, {"type": "text", "text": "Hola"}]`, con `assert result.answer == "Hola"`.
4. **`tests/test_providers.py`:** la fixture `fake_sdks` hace `monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)`.
5. Nada más cambia en `src/`. No hace falta repetir la prueba en vivo: los cambios solo tocan casos de borde que el set de 6 preguntas no ejercita.
6. **Commit de docs:** agrega al PR `docs/flujo/fase-2/05-revision-codigo-antigravity.md` y este `06-veredicto.md` (como en la fase 1).
7. **Descripción del PR:** agrega `02-revision-antigravity.md`, `05-…` y `06-…` a "Documentación del flujo" y un resumen breve de la ronda 2.
8. **`04-implementacion.md`:** agrega una sección "Ronda 2" con lo que cambió y la salida de `pytest`, `ruff check`, `ruff format --check` y `lint-imports`.
9. CI del PR en verde en 3.11 y 3.12 antes de pedir la revisión de la ronda 2.

### 6. Fuera de alcance

- Reintentar o devolverle al LLM un error cuando manda llamadas inválidas, reintentos con espera y respaldo automático entre proveedores (fase 4).
- Hacer configurable o activar el razonamiento de Nemotron (se mide en la fase 4).
- Detectar argumentos inventados como `"Pegassi"` (va a `evals/` de la fase 4).
- La temperatura fija de Flash-Lite (D2): se documenta en `docs/EVALS.md` de la fase 4.
- Volver a probar `gemini-3.8-flash`, la limitación C3 del baseline, los anuncios repetidos y el rango amplio.
- Cualquier cosa de la fase 3 en adelante: RAG, Chroma, `search_docs`, LangGraph, MCP, API.

**Pendientes que se llevan a la fase 4:** D2 (temperatura de Flash-Lite), el *trade-off* de Nemotron con razonamiento (4/6 a 0.6 s frente a 6/6 a hasta 23 s), el argumento inventado "Pegassi" y la limitación C3.

---

## Ronda 2 (2026-11-25)

### 1. Veredicto

**APROBADO**

Las 4 instrucciones de código de la ronda 1 se cumplieron tal como se pidieron, sin tocar nada fuera de alcance. En `src/` solo cambiaron `tools/listings.py` y `agent/tool_calling.py`:

- **Búsqueda (R1):** un `if` con un comentario que explica el **por qué** ("un conjunto vacío es subconjunto de cualquier conjunto").
- **Ciclo (R3 y C1):** dos salidas tempranas con `logger.warning` y un helper `_incomplete` que junta las tres salidas incompletas en un solo lugar (DRY sin forzarlo). `INCOMPLETE_ANSWER` ahora es genérico y el motivo va al log.
- **Pruebas (R2 y O1):** la de bloques ahora sí tiene un bloque `thinking`, y las de proveedores ya no dependen del shell.

Destaco que el desarrollador comprobó que **las 4 pruebas nuevas fallan con el código de la ronda 1** (`4 failed, 20 passed`) y pasan con el actual. Así se demuestra que una prueba protege de verdad contra el bug.

La fase 2 puede entrar a `main`.

### 2. PR, CI y verificación local

| Verificación | Resultado |
|---|---|
| PR | **#2**, `OPEN`, head `4f3d698` (igual al local y a `origin/fase-2-function-calling`) |
| CI del PR (`gh pr checks 2`) | **Verde**: "Lint and tests" en Python 3.11 y 3.12 `pass` (2 corridas sobre `4f3d698`) |
| Descripción del PR | Actualizada: lista `01` a `06` y la explicación, con un resumen de la ronda 2. Sin rutas locales ni secretos (búsqueda de `C:\`, `Users`, `nvapi`, `AIza` y `sk-` sin coincidencias) |
| `uv run pytest` | **183 passed** (179 → 183) |
| `uv run ruff check .` | All checks passed! |
| `uv run ruff format --check .` | 41 files already formatted |
| `uv run lint-imports` | **11 kept, 0 broken** |
| Diff de la ronda (`3a3a7a7..4f3d698`) | 4 commits; en `src/` solo los dos archivos pedidos |
| Pendiente en git | La sección "Ronda 2" de `05-revision-codigo-antigravity.md` y esta ronda de `06-veredicto.md` todavía no están en el PR (instrucción 1) |

### 3. Observaciones del revisor (ronda 2)

| # | Observación | Decisión | Razón |
|---|---|---|---|
| — | Sin bloqueantes, recomendados ni opcionales; pide confirmar el CI y la descripción del PR | **Aceptada / hecho** | Confirmé el CI en verde sobre `4f3d698` y que la descripción está completa (sección 2). Además, revisé el diff de la ronda línea por línea y coincido con las 5 confirmaciones del revisor. |

### 4. Instrucciones para el desarrollador (`/fase-corrige 2`)

1. Agrega al PR, en un commit de docs, la sección "Ronda 2" de `docs/flujo/fase-2/05-revision-codigo-antigravity.md` y esta ronda de `06-veredicto.md`, sin editarlas. Por ejemplo: `docs: add phase 2 round 2 review and approval`.
2. Espera a que el CI de ese commit esté en verde en 3.11 y 3.12.
3. Mergea el PR #2 con **merge commit** y borra la rama con `gh pr merge 2 --merge --delete-branch`. Nada de *squash*, *rebase* ni `--force`.
4. Después del merge, `main` local actualizado (`git switch main` y `git pull`) y `uv run pytest` en verde sobre `main`.

### 5. Fuera de alcance

- Lo mismo que en la ronda 1: reintentos cuando el LLM manda llamadas inválidas, respaldo entre proveedores, configurar el razonamiento de Nemotron, detectar argumentos inventados ("Pegassi"), la temperatura fija de Flash-Lite, volver a probar `gemini-3.8-flash`, la limitación C3 del baseline, los anuncios repetidos y el rango amplio.
- Cualquier cosa de la fase 3 en adelante. La fase 3 (RAG con citas y "no sé") empieza con `/fase-plan 3`.

**Pendientes que se llevan a la fase 4** (sin cambios): D2 (temperatura de Flash-Lite), el *trade-off* de Nemotron con razonamiento (4/6 a 0.6 s frente a 6/6 a hasta 23 s), el argumento inventado "Pegassi" y la limitación C3.
