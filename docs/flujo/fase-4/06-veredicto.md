# Fase 4 — Veredicto del coordinador (código)

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `docs/flujo/fase-4/04-implementacion.md`, `docs/flujo/fase-4/05-revision-codigo-antigravity.md`, `docs/flujo/fase-4/03-decision.md`, `docs/PROYECTO.md`, `CLAUDE.md`, `docs/EVALS.md` y el diff completo del PR (en especial `agent/graph.py`, `agent/copilot.py`, `agent/resilience.py`, `providers/errors.py`, `tools/listings.py`, `scripts/run_evals.py`, `tests/test_providers.py`, `.env.example` y los README).

## Ronda 1 (2026-11-26)

### 1. Veredicto

**CAMBIOS REQUERIDOS**

La implementación es de muy buena calidad y cumple las 21 instrucciones de `03-decision.md`:

- **El grafo:** 4 nodos legibles, con la invariante de memoria escrita en el docstring y probada.
- **El respaldo:** es por llamada, registra cada intento y ya se probó en vivo con un 404 forzado.
- **Las capas:** se respetan. Hay 17 contratos `KEPT` y 3 rotos a propósito que el linter detectó.
- **Costo y seguridad:** costo cero, sin telemetría, sin secretos ni rutas locales.
- **`docs/EVALS.md`:** es honesto como pocos reportes. Lista cada corrección manual, separa lo que mide la regla de lo que no captura y reconoce sus propios límites.

**Por qué no se aprueba todavía.** La evaluación encontró dos **bugs de código**:

- **El nombre de herramienta con espacio.** Gemini pide `" estimate_price"`, con un espacio al inicio, y el agente no lo reconoce. Por eso `precio-cx5-millas` quedó incompleto en 3 de 3 repeticiones y `moneda-huracan-pesos` en 2 de 3.
- **Los acentos en `search_similar_listings`.** "Huracán" no encuentra "Huracan", y por eso salieron 0 anuncios en 5 de 6 turnos.

El primero es grave: con Gemini por defecto, **la función central del producto (estimar un precio) falla en una parte de las preguntas, y el respaldo no la cubre**, porque no hay error de API. No se puede entregar una decisión de proveedor tomada sobre código con ese bug, ni mergear a `main` un valor por defecto que lo arrastra.

El desarrollador hizo bien en **no** arreglarlos por su cuenta después de medir. Pero aquí hay una distinción importante:

- **Lo prohibido:** ajustar el **prompt** (o el medidor) mirando las respuestas a las preguntas del examen. Eso es sobreajuste.
- **Lo permitido:** arreglar un **bug de código genérico** que la evaluación descubrió. Para eso sirve evaluar. La condición es **volver a medir a los dos proveedores en las mismas condiciones** y aplicar la misma regla, sin moverla.

Quitar espacios a un nombre de herramienta y quitar acentos al comparar texto no dependen de ninguna pregunta del examen. Por eso se arreglan en esta fase y se repite la corrida (cuesta cero: ~35 minutos y ~25 % del RPD de Gemini).

El prompt **no** cambia (`SYSTEM_PROMPT_VERSION` sigue en `c261f27c47a9`) y la lista de frases de "no sé" tampoco. El exceso de "fuera de dominio" de NVIDIA y el año inventado siguen como recomendaciones.

### 2. PR, CI y verificación local

| Qué | Resultado |
|---|---|
| PR | **#4** `fase-4-agente` → `main`, abierto, cabeza `54d99af`, 14 commits |
| CI del PR (`gh pr checks 4`) | **Verde**: "Lint and tests" en Python 3.11 y 3.12, `pass` en las dos ejecuciones |
| `HF_HUB_OFFLINE=1 uv run pytest` (local) | **346 passed** |
| `uv run ruff check .` | All checks passed! |
| `uv run ruff format --check .` | 72 files already formatted |
| `uv run lint-imports` | **17 kept, 0 broken** |
| Descripción del PR | Completa (resumen, tecnologías, cómo probarlo, flujo, pruebas y pendientes). Sin rutas locales ni secretos. Le faltan `05` y `06` en "Documentación del flujo" (instrucción 15). |
| Secretos y rutas | `git grep` de `nvapi-`, `AIza`, `C:/Users` y `C:\Users` en la rama: solo aparecen dentro de los informes de verificación de fases anteriores. `.env.example` sin llaves. |
| Archivos protegidos | `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` y `.agents/` sin cambios |

Verifiqué también:

- `providers/errors.py`: en `langchain_core`, `ModelAuthenticationError` y `ModelNotFoundError` son **hermanas** de `ModelAPIError`, no subclases. Por eso una llave inválida de Gemini es `fatal` y no se reintenta. Correcto.
- `route_after_tools`: solo responde "no sé" desde el código con `SearchDocsResult(found=False)` en todas las salidas del turno. Correcto.
- `give_up`: cumple la invariante de memoria en los dos caminos. Correcto.
- `tools/listings.py`: `_TOKEN = re.compile(r"[a-z0-9]+")` confirma el bug de acentos.
- `scripts/run_evals.py`: el reporte lee solo `evals/results/*.jsonl`, sin subcarpetas. Eso permite archivar la corrida 1 (instrucción 4).

### 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| R1 | `tests/test_providers.py` (y `test_evals_records.py`) fallan con `DEFAULT_PROVIDER=nvidia_nim` exportada | **Aceptada** | Es probable justo porque `nvidia_nim` era el valor anterior: cualquiera con un `.env` viejo cargado en la terminal vería 12 pruebas en rojo. Se reutiliza `SETTINGS_ENV_VARS` (DRY), como en `test_config.py` y `test_wiring.py`. |
| R2 | El reporte no impide comparar columnas con distinta versión de prompt | **Aceptada** | La spec exige "el mismo prompt de sistema" para los dos proveedores, y el plan prometió que el reporte se negaría a mezclar versiones. Hoy coincide por suerte, no porque el código lo garantice. |
| R3 | `parse_error=None` en una llamada inválida sin `id` contaría como válida | **Aceptada** | Inconsistencia real entre `graph.py` (que ya pone `"invalid JSON"`) y `copilot.py`. Se resuelve con **una constante compartida** para no repetir el texto (instrucción 8). |
| R4 | Conteos de "Correcciones manuales" (16 vs 15) y "once" en los README | **Aceptada** | El usuario va a defender estas cifras en una entrevista y tienen que cuadrar con las tablas. Igual se reescriben con la corrida 2 (instrucción 6): ahí se cuidan los conteos. |
| O1 | Espacio final sobrante en `normalize` | **Aceptada** | Una línea. Contradice su propio docstring. |
| O2 | `build_agent(providers=[])` cae al valor por defecto en silencio | **Aceptada** | `if providers is not None` + `ValueError` es igual de simple y falla explícito, como pide la sección de clean code. |
| O3 | El docstring de `AgentState` dice "overwrite" cuando `attempts` se acumula | **Aceptada** | El docstring tiene que decir lo que hace el código: se acumula dentro del turno y se reinicia en el siguiente. |
| O4 | Pendientes para el coordinador (PR/CI, español, hallazgos de la sección 8, incluir 05 y 06) | **Atendida** | PR y CI verificados arriba. La revisión del español va en la instrucción 7. Sobre los hallazgos, **discrepo en parte** del revisor y del desarrollador: los dos bugs de código se arreglan **en esta fase** con una corrida nueva completa (instrucciones 1 a 5), y lo del prompt queda para después. 05 y 06 van en el PR (instrucción 15). |

### 4. Instrucciones para el desarrollador

**Los dos bugs (con prueba de regresión cada uno)**

1. **Nombre de herramienta con espacios.**
   - En `agent/graph.py`, `_run_tool_call` busca la herramienta con `call["name"].strip()`.
   - El `ToolMessage` conserva el nombre **original** de la llamada, porque Gemini empareja la respuesta con su propia llamada.
   - El `ToolCallRecord` guarda el nombre tal como lo mandó el LLM, y `evals/scoring.py` compara contra `accepted_tools` con `.strip()`.
   - Pruebas:
     - Una llamada a `" estimate_price"` ejecuta la tool y no devuelve `unknown_tool`.
     - Un nombre que sigue sin existir después de quitar espacios sigue devolviendo `unknown_tool`.
     - En `scoring`, `" estimate_price"` cuenta como `estimate_price`.
2. **Acentos en `search_similar_listings`.**
   - En `tools/listings.py`, `_tokens` quita los acentos antes del regex: `unicodedata.normalize("NFKD", ...)` y descartar los caracteres combinantes. Se aplica igual a la petición y a los anuncios.
   - Pruebas: "Huracán" encuentra un anuncio "Huracan" y al revés, y "F-150" sigue encontrando "F 150".
3. **"Respeta la moneda" sin turnos vacíos.** En la corrida 1, Gemini sacó 100 % (3/3) aunque dos de esas respuestas fueron "No pude completar la respuesta": no convirtió porque no respondió. A partir de ahora, la métrica solo cuenta los turnos con `status` en `{"answered", "no_docs"}`, y el reporte muestra aparte cuántos quedaron sin respuesta. Se documenta como **corrección del medidor**, igual que la de los números como texto. Aplica a todas las columnas por igual. Prueba con un registro `incomplete` que no entra al denominador.

**Corrida 2 y decisión**

4. **Archivar la corrida 1.**
   - Mueve los tres JSONL actuales a `evals/results/run-1/` con `git mv`. Se quedan en git como evidencia de los bugs, y el reporte deja de leerlos porque no están en `evals/results/*.jsonl`.
   - Sin esto, la reanudación los saltaría: la llave no cambia, porque ni el prompt ni el modelo cambiaron.
   - Agrega en `evals/results/run-1/` un `README.md` de 3 o 4 líneas: qué es esa corrida, con qué commit se hizo (`54d99af`) y por qué se repitió.
5. **Repetir la corrida en las mismas condiciones.**
   - Mismo comando que en `04-implementacion.md` (`--providers nvidia_nim,gemini --repetitions 3 --pause 10`), con el prompt `c261f27c47a9` sin tocar. Verifica en los JSONL nuevos que esa sea la versión.
   - Después corre la variante `thinking` completa (60/60), también informativa. Si vuelve a fallar por recursos de la computadora, **quítala del reporte** y dilo. No mezcles turnos de la corrida 1 con código distinto.
6. **`docs/EVALS.md` con la corrida 2.**
   - La sección automática se regenera con `--report`.
   - Agrega una sección escrita a mano, **"Corrida 1 (antes de los arreglos)"**, con una tabla corta de las métricas principales de la corrida 1 (copiadas de este documento), los dos bugs que encontró y la ruta `evals/results/run-1/`.
   - Rehaz "Correcciones manuales" sobre la corrida 2, con conteos que cuadren con las tablas (R4). Usa la misma lista de frases, sin ampliarla.
   - Vuelve a aplicar la regla de decisión, tal como está escrita, a la corrida 2 con sus correcciones. Actualiza "Ejemplos donde difieren" y "Lo que la regla no captura".
   - **Si cambia el ganador**, cambia `DEFAULT_PROVIDER`/`FALLBACK_PROVIDER` en `config.py`, `.env.example`, las pruebas que los fijan y los README. Si no cambia, dilo explícitamente.
   - Cuenta en los JSONL nuevos cuántas llamadas traen un nombre con espacios y si esos turnos terminaron bien. Escríbelo en `docs/EVALS.md`: es la evidencia de que el arreglo funciona en vivo.
7. **Español confirmado por el usuario (duda 2b).** Con la corrida 2 (repetición 1, los mismos 5 casos), prepara las 10 respuestas y tus calificaciones propuestas, **pídele al usuario que las confirme o las cambie y espera su respuesta**. En `docs/EVALS.md` queda "confirmado por el usuario" o las calificaciones que él ponga.

**Correcciones del revisor**

8. **R3:** una constante con nombre (por ejemplo `UNPARSED_ARGUMENTS_ERROR = "invalid JSON"`) en un solo módulo de `agent/`, usada en `graph.py` y en `copilot.py` (`parse_error=call.get("error") or UNPARSED_ARGUMENTS_ERROR`). Prueba de `tool_call_records` con una llamada inválida con `error=None`.
9. **R1:** fixture `autouse` que borra `SETTINGS_ENV_VARS` en `tests/test_providers.py` y `tests/test_evals_records.py`. Pega en `04-implementacion.md` la salida de `$env:DEFAULT_PROVIDER = "nvidia_nim"; uv run pytest tests/test_providers.py tests/test_evals_records.py` en verde, y después `Remove-Item Env:DEFAULT_PROVIDER`.
10. **R2:** `render_report` lanza `ReportError` si entre **todas** las columnas hay más de un `system_prompt_version`. Prueba con dos columnas y versiones distintas.
11. **O1, O2 y O3:**
    - Quita `+ " "` de `normalize` y el `.strip()` que lo compensaba.
    - En `build_agent`, usa `if providers is not None` y lanza `ValueError` si la lista está vacía (con prueba).
    - Corrige el docstring de `AgentState`.
12. **README (R4):** los resultados y la decisión salen de la corrida 2. Lo de Nemotron inventando datos se dice con su conteo real ("en un caso, en las 3 repeticiones", si se repite). Quita la frase de que Gemini "no se recupera" de `" estimate_price"`, porque ya no aplica, y menciona en una línea que la corrida 1 encontró ese bug y se arregló.

**Entrega**

13. Commits pequeños (Conventional Commits) en la misma rama, sin reescribir el historial: `fix(agent): …`, `fix(tools): …`, `fix(evals): …`, `test: …`, `chore(evals): archive run 1`, `docs(evals): …`.
14. En `04-implementacion.md`, agrega una sección **"Ronda 2"** sin borrar la ronda 1. Incluye la salida de cada instrucción, la tabla resumen de la corrida 2 y otra vez `ruff check`, `ruff format --check`, `lint-imports` y `HF_HUB_OFFLINE=1 uv run pytest`.
15. Actualiza la descripción del PR #4: agrega `05-revision-codigo-antigravity.md` y `06-veredicto.md` a "Documentación del flujo", resume la ronda 2 y actualiza los resultados. Sin rutas locales.

### 5. Fuera de alcance

- **Cambiar el prompt**, incluida la regla de "fuera de dominio" que hace declinar de más a NVIDIA, y una regla nueva contra inventar el año. Quedan como recomendaciones en `docs/EVALS.md` para una fase siguiente, con su propia corrida.
- Ampliar la lista de frases de "no sé" ("no he encontrado", "no está relacionada"). Los errores de la heurística se siguen corrigiendo a mano.
- Que la variante con razonamiento compita por `DEFAULT_PROVIDER`, o activarla en el respaldo.
- Advertir en `estimate_price` cuando la marca o el modelo no están en los datos (limitación C3 del baseline).
- Cambiar `RAG_MIN_SCORE`, `RAG_TOP_K`, el modelo de embeddings o `data_docs/`.
- MCP (fase 5), otros proveedores (fase 6), API, Streamlit y Docker (fase 7).

## Ronda 2 (2026-11-26)

### 1. Veredicto

**APROBADO**

Se cumplieron las 15 instrucciones de la ronda 1, con commits pequeños y sin reescribir el historial. Lo más importante:

- **Los dos bugs están arreglados con pruebas de regresión** y se comprobaron **en vivo**. Las 6 llamadas `" estimate_price"` de Gemini en la corrida 2 se ejecutaron y sus 6 turnos terminaron en `answered`. Lo verifiqué contando en `evals/results/gemini.jsonl`. `comparacion-huracan-2020` encontró anuncios en los 6 turnos.
- **El desarrollador hizo bien en extender el arreglo de espacios** a los otros dos lugares que comparan el nombre (`_is_docs_not_found` y `collect_sources`). Era la misma corrección, y sin ella un `" search_docs"` se habría ejecutado sin citar sus fuentes ni pasar por el "no sé" del código. Es la lectura correcta de la instrucción, no alcance nuevo.
- **La corrida se repitió en las mismas condiciones.** Los 120 registros tienen el prompt `c261f27c47a9` (verificado con `grep`). La corrida 1 está archivada con su `README.md`, el reporte ya no la lee y la variante `thinking` incompleta se quitó del reporte en vez de mezclarse.
- **La decisión se tomó con la misma regla, sin moverla:** Gemini 97.5 % contra NVIDIA 89.2 % en el paso 1. Las correcciones manuales no cambian ni el ganador ni el paso. Gemini queda por defecto y NVIDIA de respaldo.
- **El español lo confirmó el usuario**, como pedía la duda 2b.

Una decisión que acepto: la normalización de acentos (3 líneas con `unicodedata`) queda repetida en `tools/listings.py` y `evals/scoring.py`. Juntarlas obligaría a crear un módulo compartido entre `tools/` y `evals/` para 3 líneas. La spec lo dice claro: "duplicar 3 líneas es mejor que una abstracción confusa".

### 2. PR, CI y verificación local

| Qué | Resultado |
|---|---|
| PR | **#4** `fase-4-agente` → `main`, abierto, cabeza `025b848` (10 commits nuevos sobre `54d99af`) |
| CI del PR (`gh pr checks 4`) | **Verde**: "Lint and tests" en Python 3.11 y 3.12, `pass` en las dos ejecuciones |
| `HF_HUB_OFFLINE=1 uv run pytest` (local) | **358 passed** |
| `uv run ruff check .` | All checks passed! |
| `uv run ruff format --check .` | 72 files already formatted |
| `uv run lint-imports` | **17 kept, 0 broken** |
| Descripción del PR | Actualizada con la sección "Ronda 2", los resultados de la corrida 2, el aviso del `.env` viejo y `05`/`06` en "Documentación del flujo". Sin rutas locales ni secretos. Detalle menor: no lista `02-revision-antigravity.md` (instrucción 2). |
| Resultados en git | `evals/results/{gemini,nvidia_nim}.jsonl` (corrida 2) y `evals/results/run-1/` (corrida 1 + `README.md`). El JSONL parcial de `thinking` de la corrida 2 no está en git. |
| Pendiente en la rama | `05-revision-codigo-antigravity.md` (ronda 2) y este `06-veredicto.md` (ronda 2) todavía no tienen commit (instrucción 1) |

### 3. Observaciones del revisor (ronda 2)

| # | Observación | Decisión | Razón |
|---|---|---|---|
| — | Sin bloqueantes, sin recomendados y sin opcionales en el código | **Aceptada** | Coincido. Revisé el diff de `src/` de la ronda 2 línea por línea y lo que reporta el revisor (reporte reproducible, aritmética de las correcciones, 6 llamadas con espacio) cuadra con lo que verifiqué. |
| — | Confirmar la descripción del PR, el CI y que la ronda 2 de `05` y `06` entre al PR | **Atendida** | Descripción y CI verificados arriba. La entrada de `05` y `06` va en la instrucción 1. |

### 4. Instrucciones para el desarrollador

1. Haz commit en la rama de `docs/flujo/fase-4/05-revision-codigo-antigravity.md` (ronda 2) y de este `06-veredicto.md` (ronda 2), por ejemplo con `docs: add phase 4 round 2 review and approval`, y súbelos al PR #4.
2. En la descripción del PR, agrega `docs/flujo/fase-4/02-revision-antigravity.md` a "Documentación del flujo".
3. Espera a que el CI del último commit esté en verde en Python 3.11 y 3.12. **No mergees con el CI en rojo o pendiente.**
4. Mergea con **merge commit** y borra la rama: `gh pr merge 4 --merge --delete-branch`. Después confirma que `main` quedó con el merge y que `uv run pytest` sigue en verde.
5. En el mensaje final al usuario, recuérdale que actualice su `.env` local. Hoy dice `DEFAULT_PROVIDER=nvidia_nim` y no define `FALLBACK_PROVIDER`, así que la app no arranca. Tiene dos opciones: copiar los valores de `.env.example` (`DEFAULT_PROVIDER=gemini`, `FALLBACK_PROVIDER=nvidia_nim`) o agregar `FALLBACK_PROVIDER=gemini` si quiere seguir con NVIDIA por defecto. Tú no lees ni editas el `.env`.

### 5. Fuera de alcance

- Cambios al prompt: la regla de "fuera de dominio" que hace declinar de más a NVIDIA y una regla contra inventar el año. Van en una fase siguiente, con su propia corrida.
- Ampliar la lista de frases de "no sé".
- Completar la variante `thinking` o activarla en el respaldo.
- La advertencia C3 de `estimate_price` (marca o modelo que no está en los datos).
- MCP (fase 5), otros proveedores (fase 6), API, Streamlit y Docker (fase 7).
