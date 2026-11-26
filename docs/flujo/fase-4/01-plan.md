# Fase 4 — Plan: agente LangGraph con memoria y respaldo entre proveedores, evals y comparación NVIDIA NIM vs Gemini

> Autor: desarrollador (Claude Code). Estado: pendiente de revisión.
> Fuentes: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-0/*` a `docs/flujo/fase-3/*` (en especial los pendientes que dejan `fase-2/06-veredicto.md` y `fase-3/04-implementacion.md`, sección "Pendientes para la fase 4"), `docs/explicaciones/fase-3.md` y el código actual de `agent/`, `providers/`, `tools/`, `config.py`, `wiring.py` y `scripts/ask.py`.
> Rutas locales escritas como `<ruta-al-repo>`.

## Objetivo

Convertir el ciclo mínimo de function calling de la fase 2 en un **agente de verdad** y **medir** cómo se comporta con cada proveedor:

1. **Agente en LangGraph** (`agent/graph.py`): un grafo de estados con nodos `call_llm`, `run_tools`, `answer_no_docs` y `give_up`, y aristas condicionales que deciden si se ejecutan herramientas, si se vuelve al LLM, si se responde "no sé" desde el código o si se corta. Reemplaza a `agent/tool_calling.py`.
2. **Memoria por sesión**: un *checkpointer* de LangGraph (`InMemorySaver`) guarda la conversación por `session_id` (el `thread_id` de LangGraph). La segunda pregunta ("¿y si tuviera 120,000 km?") entiende de qué auto se habla.
3. **Respaldo automático entre proveedores**: cada llamada al LLM se reintenta con espera exponencial ante límites de uso (429) y errores transitorios; si el proveedor por defecto se agota o falla, la misma llamada pasa al proveedor de respaldo. Cada intento queda registrado (proveedor, resultado, latencia) para las métricas.
4. **Evaluación**: `evals/preguntas.yaml` (19 casos con lo esperado), un paquete `evals/` con la carga de casos y el cálculo de métricas (probado sin internet), y `scripts/run_evals.py`, que corre las preguntas contra los LLM reales, guarda los resultados crudos y genera las tablas de `docs/EVALS.md`.
5. **Comparación NVIDIA NIM vs Gemini**: mismas preguntas, mismo prompt, temperatura configurada en 0, 3 repeticiones, las 8 métricas de la spec y una **decisión justificada** de `DEFAULT_PROVIDER`, con una regla de decisión escrita **antes** de correr las evals (decisión 12).
6. **Pendientes de las fases 2 y 3** que pertenecen a esta fase: oferta de convertir a pesos (con prioridad), Nemotron saltándose `search_docs`, `data_note` en inglés, llamadas a tools inválidas, razonamiento de Nemotron, temperatura fija de Flash-Lite, "Pegassi", preguntas cerca del umbral y escritas aparte, y citas de más (ver la tabla "Pendientes heredados").

**Tecnologías de la vacante que cubre:** **LangGraph**, **AI Agents / Agentic AI** (decisión por estados, uso de herramientas, memoria, recuperación ante fallas) y **evaluación de LLMs** (métricas por categoría, consistencia, latencia, comparación de proveedores con una regla de decisión). Además refuerza **LLMs**, **Function Calling**, **NVIDIA NIM** y **Gemini** con datos medidos.

## Verificación hecha para este plan (2026-11-24)

| Qué | Resultado |
|---|---|
| `langgraph` en PyPI | **1.2.24** (Python ≥ 3.10), depende de `langchain-core>=1.4.7,<2` (tenemos 1.8.4), `langgraph-checkpoint` 4.3.2 y `langgraph-prebuilt` 1.1.3. |
| APIs que usa el plan | Las importé en un entorno temporal (sin tocar el proyecto): `StateGraph`, `START`, `END`, `add_messages`, `InMemorySaver` (`langgraph.checkpoint.memory`), `ToolNode`, `tools_condition` y `StateGraph.compile(checkpointer=...)`. |
| Respaldo a mitad de turno hacia Gemini | Gemini 3 exige la "firma de pensamiento" en las llamadas a tools del turno actual, y un mensaje generado por Nemotron no la trae. `langchain-google-genai` 4.5.2 ya lo resuelve: `_parse_chat_history` pone el centinela documentado `skip_thought_signature_validator` cuando falta la firma, y su comentario menciona justo el caso "cross-provider fallback". Se verifica en vivo en la implementación (riesgo 3). |
| Errores que lanza cada SDK | **Gemini:** clases tipadas de `langchain_core.exceptions` (`ModelRateLimitError`, `ModelAPIError`, `ModelAuthenticationError`...). **NVIDIA:** `ChatNVIDIA` lanza un `Exception` genérico con el mensaje `"[<status>] <título>"` (por ejemplo `[429] Too Many Requests`) y errores de `requests` (subclases de `OSError`) si se cae la conexión. Por eso la clasificación de errores no puede ser solo por tipo (decisión 5). |
| Reintentos internos de los SDK | `ChatGoogleGenerativeAI` reintenta por su cuenta (`max_retries=6` por defecto) y tiene `timeout`. `ChatNVIDIA` no expone ni reintentos ni *timeout*. |
| `pyyaml` | 6.0.4, ya instalado como dependencia transitiva de `langchain-core`. Se declara directa porque `evals/` la importa. |
| Límites del free tier de Gemini | La página oficial de *rate limits* ya no publica cifras por modelo: remite a AI Studio, donde se ven los límites de cada proyecto. Hay reportes en el foro oficial de límites de hasta 20 peticiones por día en modelos anteriores. **No pude confirmar el límite de `gemini-3.5-flash-lite`**: lo tiene que revisar el usuario en AI Studio antes de correr las evals (riesgo 1). |

## Pendientes heredados y qué hace esta fase con cada uno

| Pendiente (origen) | Qué hace la fase 4 |
|---|---|
| Nemotron ofreció "buscar la conversión" a pesos (fase 3, **prioridad**) | Regla de prompt más explícita (decisión 11) + caso de eval de moneda + métrica "respeta la moneda" (decisión 10). |
| Nemotron no llamó a `search_docs` en una pregunta técnica y agregó datos propios (fase 3) | Regla de prompt (decisión 11) + métrica de herramienta correcta en la categoría de documentos. |
| `data_note` copiada en inglés por Gemini (fase 3) | Regla de prompt: comunicar la nota en español. |
| Llamadas a tools con argumentos inválidos terminan el turno (fase 2, R3) | El grafo le devuelve al LLM un `ToolError` por cada llamada inválida y le deja corregirla dentro del límite de rondas (decisión 3). |
| Razonamiento de Nemotron: 4/6 rápido o 6/6 hasta 23 s (fase 2) | `NVIDIA_ENABLE_THINKING` configurable (apagado por defecto) y, si el coordinador lo aprueba, una tercera columna en la comparación (duda 3). |
| Flash-Lite ignora la temperatura (fase 2, D2) | `docs/EVALS.md` lo dice junto a la métrica de consistencia; cada corrida registra la configuración usada. |
| Gemini inventó `make: "Pegassi"` (fase 2) | Caso "Zentorno Turbo" en las evals + métrica de argumentos esperados (decisión 10) + la tabla de argumentos por caso en el reporte. |
| Limitación C3 del baseline (marca inexistente → precio "normal") (fase 2) | No se arregla (cambia la fase 1). Se documenta en `docs/EVALS.md` como limitación conocida con un ejemplo real. |
| Preguntas cerca del umbral y escritas por otra persona (fase 3) | 2 casos cerca del umbral y al menos 5 preguntas escritas por el usuario (duda 2). |
| Citas de más con `RAG_TOP_K=4` (fase 3) | Se mide (fuentes por respuesta y revisión manual de pertinencia). No se cambia `RAG_TOP_K` ni se le pide al LLM qué fuentes usó (duda 5). |
| Si el asistente debe negarse a temas fuera de alcance (fase 3, P10) | Regla de prompt para declinar con amabilidad + caso de eval (duda 4). |
| Decidir en código cuándo responder "no sé" (fase 3, decisión 8) | Arista condicional `run_tools → answer_no_docs` (decisión 4, duda 1). |

## Archivos

| Archivo | Acción | Para qué sirve |
|---|---|---|
| `pyproject.toml` | modificar | Dependencias `langgraph` y `pyyaml`; contratos nuevos de `import-linter` (decisión 14). |
| `uv.lock` | modificar (lo genera `uv`) | Versiones exactas. |
| `.env.example` | modificar | `FALLBACK_PROVIDER`, reintentos, *timeout* y `NVIDIA_ENABLE_THINKING`; al final de la fase, `DEFAULT_PROVIDER` y `FALLBACK_PROVIDER` según la decisión de `docs/EVALS.md`. |
| `src/autoprice_copilot/config.py` | modificar | `fallback_provider` (`ProviderName` o `"none"`, distinto del por defecto), `llm_max_attempts`, `llm_retry_initial_seconds`, `llm_retry_max_seconds`, `llm_timeout_seconds`, `nvidia_enable_thinking` (decisión 13). |
| `src/autoprice_copilot/providers/errors.py` | crear | `classify_provider_error(error) -> "rate_limit" \| "transient" \| "fatal"`: tipos de `langchain_core.exceptions`, `OSError`/`TimeoutError` y el código `[NNN]` del mensaje de NVIDIA. Sin SDK de ningún proveedor (decisión 5). |
| `src/autoprice_copilot/providers/nvidia_nim.py` | modificar | El razonamiento se enciende o apaga con `nvidia_enable_thinking` en lugar de estar siempre apagado. |
| `src/autoprice_copilot/providers/gemini.py` | modificar | `timeout` desde configuración y reintentos internos al mínimo, para que los reintentos los haga (y los cuente) el agente (decisión 5). |
| `src/autoprice_copilot/agent/resilience.py` | crear | `RetryPolicy`, `ProviderAttempt`, `AllProvidersFailedError` e `invoke_with_fallback(...)`: reintento con espera exponencial y paso al siguiente proveedor, registrando cada intento. La espera (`sleep`) se inyecta para probar sin esperar (decisión 5). |
| `src/autoprice_copilot/agent/graph.py` | crear | `AgentState` y `build_agent_graph(...)`: nodos, aristas condicionales y compilación con el *checkpointer* (decisiones 1 a 4). |
| `src/autoprice_copilot/agent/copilot.py` | crear | `CopilotAgent.ask(question, session_id) -> AgentAnswer`: invoca el grafo, separa los mensajes del turno actual, arma `ToolCallRecord`, agrega las citas y devuelve el estado del turno y los intentos por proveedor (decisión 6). |
| `src/autoprice_copilot/agent/tool_calling.py` | **borrar** | Lo reemplazan `graph.py` y `copilot.py`. `ToolCallRecord` y `INCOMPLETE_ANSWER` se mudan a `copilot.py`; `MAX_TOOL_ROUNDS` a `graph.py`. |
| `src/autoprice_copilot/agent/prompts.py` | modificar | Reglas nuevas del prompt (decisión 11) y `SYSTEM_PROMPT_VERSION` (hash corto) para registrar qué prompt usó cada corrida. Sigue siendo el único lugar de los prompts. |
| `src/autoprice_copilot/agent/citations.py` | sin cambios de lógica | Se reutiliza tal cual: `collect_sources` recibe solo los registros del turno actual. |
| `src/autoprice_copilot/agent/__init__.py` | modificar | Docstring actualizado (ya no "phase 4 replaces it"). |
| `src/autoprice_copilot/tools/models.py` | modificar | Código de error `tool_round_limit` para las llamadas que el agente no ejecuta al llegar al límite de rondas (decisión 3). |
| `src/autoprice_copilot/wiring.py` | modificar | `build_agent(settings, providers=None) -> CopilotAgent`: arma las tools, el modelo por defecto y el de respaldo (o la lista que se le pida, para las evals) y la política de reintentos (decisión 7). |
| `src/autoprice_copilot/evals/__init__.py` | crear | Paquete de evaluación (solo docstring). Es un módulo nuevo que la arquitectura de la spec no lista (ver "Reglas que este plan tensiona"). |
| `src/autoprice_copilot/evals/cases.py` | crear | `EvalCase` (Pydantic) y `load_cases(path)`: lee y valida `evals/preguntas.yaml`. Único módulo que importa `yaml`. |
| `src/autoprice_copilot/evals/records.py` | crear | `EvalRecord`: lo que se guarda de cada corrida (proveedor, modelo, configuración, caso, repetición, respuesta, tools con argumentos y salida, fuentes, estado del turno, intentos, latencia, error). Se escribe y se lee en JSONL. |
| `src/autoprice_copilot/evals/scoring.py` | crear | Chequeos por corrida (herramienta, argumentos válidos y esperados, cita, "no sé", moneda) y métricas agregadas por proveedor y por categoría (consistencia, p50/p95, errores). Python puro (decisión 10). |
| `src/autoprice_copilot/evals/report.py` | crear | Genera las tablas Markdown y las escribe entre marcadores en `docs/EVALS.md`, sin tocar el análisis escrito a mano (decisión 9). |
| `evals/preguntas.yaml` | crear | 19 casos (decisión 8). |
| `evals/results/*.jsonl` | crear (los genera el script) | Resultados crudos de las corridas en vivo, en git como evidencia del reporte (duda 6). |
| `scripts/run_evals.py` | crear | Corre los casos contra los proveedores pedidos (`--providers nvidia_nim,gemini`, `--repetitions 3`, `--pause`), reanuda lo que ya está en el JSONL y con `--report` regenera las tablas de `docs/EVALS.md`. |
| `scripts/ask.py` | modificar | Usa `CopilotAgent` en vez de `answer_with_tools`; muestra qué proveedor respondió y los reintentos; nueva opción `--chat` para conversar en varios turnos y ver la memoria en vivo. |
| `docs/EVALS.md` | crear | Metodología, regla de decisión, tablas generadas, ejemplos donde difieren los proveedores, revisión manual del español, limitaciones y la decisión de `DEFAULT_PROVIDER`. |
| `README.md`, `README.es.md` | modificar | Agente, memoria, respaldo, cómo correr las evals, resumen de resultados y la tabla "en vivo / con mock" actualizada. |
| `tests/fakes.py` | modificar | Modelo falso que también puede lanzar errores en un orden dado, y un `sleep` falso que registra las esperas. |
| `tests/test_agent_graph.py` | crear | Rutas del grafo (reemplaza a `test_agent_tool_calling.py`, que se borra; sus casos se migran). |
| `tests/test_agent_memory.py` | crear | Memoria por sesión y aislamiento entre sesiones. |
| `tests/test_agent_resilience.py` | crear | Reintentos, esperas, respaldo y registro de intentos. |
| `tests/test_providers_errors.py` | crear | Clasificación de errores de ambos SDK. |
| `tests/test_evals_cases.py`, `tests/test_evals_scoring.py`, `tests/test_evals_report.py` | crear | Carga y validación del YAML (incluido el real de `evals/`), métricas y reporte. |
| `tests/test_config.py`, `tests/test_providers.py`, `tests/test_wiring.py` | modificar | Configuración nueva, razonamiento configurable, `timeout` de Gemini, `build_agent`. |
| `docs/flujo/fase-4/04-implementacion.md` | crear (en `/fase-implementa`) | Reporte de la implementación. |
| `docs/explicaciones/fase-4.md` | crear (en `/fase-implementa`) | Explicación en español sencillo, con la sección "Arquitectura y principios en esta fase". |

## Decisiones técnicas

### 1. El grafo: cuatro nodos y dos aristas condicionales

```
START → call_llm ──(route_after_llm)──→ run_tools ──(route_after_tools)──→ call_llm
                  │                                  └→ answer_no_docs → END
                  ├→ give_up → END
                  └→ END   (respuesta final, o ambos proveedores fallaron)
```

- **`call_llm`**: antepone el `SystemMessage` (no se guarda en la memoria, decisión 2), llama al LLM con respaldo (decisión 5) y agrega el `AIMessage` al estado. Los `AIMessage` originales se guardan sin tocar (Gemini necesita sus firmas, como en la fase 2).
- **`route_after_llm`**: si hay llamadas a tools (válidas o inválidas) y quedan rondas → `run_tools`; si se acabaron las rondas → `give_up`; si la respuesta está vacía → `give_up`; si no → `END`.
- **`run_tools`**: ejecuta las llamadas y agrega un `ToolMessage` por cada una (decisión 3).
- **`route_after_tools`**: "no sé" desde el código (decisión 4) o vuelta a `call_llm`.
- **`MAX_TOOL_ROUNDS = 3`**, igual que hoy. Las rondas se **cuentan desde los mensajes del turno** (los `AIMessage` con llamadas después del último `HumanMessage`), no con un contador en el estado: así no hay que reiniciarlo en cada turno.
- **Estado (`AgentState`, `TypedDict`)**: `messages` (con el *reducer* `add_messages`), `attempts: list[ProviderAttempt]` y `status: Literal["answered", "no_docs", "incomplete", "providers_failed"]`. `attempts` y `status` son canales sin *reducer*: el `CopilotAgent` los reinicia en la entrada de cada turno y los nodos los sobrescriben.
- **Descartado: `create_react_agent` / `create_agent` prebuilt.** Es un agente completo en una línea, pero esconde justo lo que esta fase tiene que poder explicar y probar (el "no sé" desde el código, el límite de rondas, el respaldo con registro de intentos). Personalizarlo cuesta más que escribir 4 nodos.
- **Descartado: seguir con el ciclo `for` de la fase 2.** Funciona, pero la spec pide LangGraph y la memoria con *checkpointer*, y las ramas nuevas (no sé, give_up) se leen mejor como aristas que como `if` anidados.

### 2. Memoria por sesión con `InMemorySaver`

- El grafo se compila con `InMemorySaver`, y cada `ask` usa `{"configurable": {"thread_id": session_id}}`. LangGraph guarda el estado después de cada paso; el siguiente turno de la misma sesión ve los mensajes anteriores.
- **El prompt de sistema no se guarda en la memoria:** se antepone en cada llamada al LLM. Así no se duplica en cada turno y un cambio de prompt aplica a sesiones abiertas.
- **Las citas son solo del turno actual:** `CopilotAgent` toma los mensajes desde el último `HumanMessage`. Sin esto, la segunda respuesta citaría los documentos de la primera.
- **Descartado: SQLite o Postgres** (`langgraph-checkpoint-sqlite`). La memoria se pierde al reiniciar el proceso, pero hoy no hay API ni usuarios (llegan en la fase 7). YAGNI. Cambiarlo es pasar otro *checkpointer* al compilar.
- **Descartado: recortar el historial** (`trim_messages`). Recortar a ciegas puede separar un `AIMessage` con llamadas de sus `ToolMessage`, y los dos proveedores rechazan eso. Con conversaciones de pocos turnos no hace falta. Queda como riesgo 7.

### 3. Nodo de tools propio, con errores estructurados

- `run_tools` reutiliza la lógica de hoy (`_run_tool_call`): tool desconocida → `ToolError(unknown_tool)` en JSON.
- **Llamadas inválidas** (`invalid_tool_calls`, el pendiente R3 de la fase 2): por cada una se responde un `ToolMessage` con `ToolError(invalid_input)` y el error del parser, con su mismo id, y el LLM puede corregirla en la siguiente ronda. Los proveedores exigen un `ToolMessage` por cada id de llamada; aquí se cumple porque se responde a cada id. Si una llamada inválida no trae id, no se puede responder → `give_up`.
- **`give_up`** responde las llamadas pendientes con `ToolError(tool_round_limit)` (código nuevo) y agrega un `AIMessage` con `INCOMPLETE_ANSWER`. Así la memoria nunca queda con un `AIMessage` cuyas llamadas no tienen respuesta, que haría fallar el siguiente turno con un 400.
- **Descartado: `ToolNode` de `langgraph.prebuilt`.** Es menos código, pero por defecto convierte **cualquier** excepción de una tool en texto para el LLM (choca con "errores explícitos") y usa su propio formato de error en lugar de nuestro `ToolError` en JSON, que el LLM ya conoce y que las pruebas fijan.

### 4. "No sé" decidido en código: `run_tools → answer_no_docs`

- Si **todas** las tools llamadas en el turno fueron `search_docs` y todas devolvieron `found=false`, el grafo **no vuelve al LLM**: responde un texto fijo ("No encontré información sobre eso en mis documentos, así que prefiero no adivinar.") y termina con `status="no_docs"`.
- Por qué: en la fase 3 el código garantizaba que ningún fragmento malo llegara al LLM, pero no que el LLM no contestara de memoria. Con esta arista, en ese caso, **inventar es imposible**, y se prueba con una prueba automática.
- **Las preguntas mixtas siguen funcionando:** si en el turno hubo otra tool (por ejemplo `estimate_price`), se vuelve al LLM y él explica que la parte de documentos no está cubierta (como hoy).
- **Costo que acepto:** el LLM pierde la oportunidad de reformular una búsqueda mala. Y si el LLM pide primero `search_docs` y pensaba pedir `estimate_price` en una segunda ronda, el corte se adelanta. Las evals lo miden (casos mixtos). Lo dejo como duda 1.
- **Descartado: seguir confiando solo en la `note` del resultado.** Es lo que falló en vivo con Nemotron en la fase 3.

### 5. Reintentos y respaldo: un ciclo propio en `agent/resilience.py`

- `invoke_with_fallback(models, messages, policy, sleep)` recorre los proveedores en orden. Con cada uno: llama; si falla con un error `rate_limit` o `transient`, espera `initial × 2^(intento-1)` (con tope `llm_retry_max_seconds`) y reintenta hasta `llm_max_attempts`; si se agota o el error es `fatal` (llave inválida, modelo inexistente, 400), pasa al siguiente proveedor. Si ninguno responde → `AllProvidersFailedError` con todos los intentos.
- Cada intento queda como `ProviderAttempt(provider, outcome, error_kind, error_message, latency_seconds, waited_seconds)`. De ahí salen las métricas de errores, de latencia y "qué proveedor respondió".
- **Clasificación** en `providers/errors.py` (el conocimiento de los SDK queda en `providers/`): `ModelRateLimitError` → `rate_limit`; `ModelAPIError`, `ModelConnectionError`, `ModelTimeoutError`, `OSError`, `TimeoutError` → `transient`; mensaje que empieza con `[429]` → `rate_limit`; `[5NN]` → `transient`; todo lo demás → `fatal`.
- **El respaldo es por llamada, no por turno, y no es "pegajoso":** si Nemotron falla en la ronda 2, Gemini hace la ronda 2 con el historial que dejó Nemotron (la librería de Gemini pone el centinela de firma, ver "Verificación"). En la ronda 3 se vuelve a intentar primero el proveedor por defecto. Es lo más simple; el costo es repetir la espera si el primero sigue limitado (riesgo 5).
- **La captura amplia es un límite explícito:** la llamada al proveedor se envuelve en `except Exception` porque NVIDIA lanza `Exception` genérico. No es `except: pass`: se clasifica, se registra con `logger.warning` y se reintenta o se pasa al respaldo. Es el único lugar donde se hace.
- **Los reintentos internos de Gemini se bajan al mínimo** que permita la librería (verifico en la implementación si `max_retries=0` los apaga), para que no haya reintentos escondidos que inflen la latencia ni oculten los 429 que hay que reportar.
- **`timeout`:** `llm_timeout_seconds` (60 s) se aplica a Gemini. `ChatNVIDIA` no tiene parámetro de *timeout*; lo documento como limitación (riesgo 6).
- **Descartado: `Runnable.with_retry()` + `with_fallbacks()` de `langchain_core`.** Son dos líneas, pero (a) esconden los intentos, y la spec pide reportar los errores de límite de uso aunque el reintento salga bien; (b) `with_retry` espera de verdad, así que las pruebas tendrían que dormir o parchear `tenacity`; (c) con NVIDIA solo podrían filtrar por `Exception`. Con mi ciclo (~30 líneas) la espera se inyecta y cada intento queda registrado.
- **Descartado: respaldo por turno** (deshacer el turno fallido con `RemoveMessage` o volver a un *checkpoint* anterior y repetirlo con el otro proveedor). Evita mezclar proveedores en un turno, pero es mucho más difícil de explicar y de probar, y la librería de Gemini ya soporta el historial mixto.

### 6. `CopilotAgent` y `AgentAnswer`

- `CopilotAgent(graph)` con `ask(question: str, session_id: str) -> AgentAnswer`. `AgentAnswer` tiene: `answer` (con el bloque "Fuentes:" si corresponde), `status`, `completed` (`status in {"answered", "no_docs"}`), `tool_calls: list[ToolCallRecord]`, `sources`, `attempts`, `provider` (el que dio la respuesta final, o `None`) y `rounds`.
- `ToolCallRecord` se arma juntando cada `ToolMessage` del turno con los argumentos de su llamada en el `AIMessage` (por id).
- Si ambos proveedores fallan, `call_llm` atrapa `AllProvidersFailedError`, agrega un `AIMessage` con un texto fijo ("Ahora no puedo conectarme con el modelo de lenguaje. Intenta de nuevo en unos minutos.") y pone `status="providers_failed"`. Así la memoria queda bien formada para el siguiente turno y la entrada (`ask.py`, luego la API) recibe una respuesta en vez de un *traceback*.
- Es la única interfaz que usan `scripts/ask.py`, `scripts/run_evals.py` y, en la fase 7, la API. Una sola implementación (DRY).

### 7. Wiring: `build_agent(settings, providers=None)`

- Sin `providers`: `[DEFAULT_PROVIDER, FALLBACK_PROVIDER]` (o solo el primero si `FALLBACK_PROVIDER=none`). Con `providers=["gemini"]`: solo ese, **sin respaldo**. Las evals lo usan así: si hubiera respaldo, las métricas de un proveedor mezclarían respuestas del otro.
- Si el respaldo está configurado pero le falta la llave, **falla al arrancar** con `ProviderNotConfiguredError`, como ya hacen las tools. El mensaje dice que se puede poner `FALLBACK_PROVIDER=none`.
- `langgraph` no aparece en `wiring.py`: el `InMemorySaver` lo crea `agent/graph.py` (parámetro opcional para inyectar otro en las pruebas).

### 8. `evals/preguntas.yaml`: 19 casos en 10 categorías

Formato de cada caso (validado con Pydantic, `extra="forbid"`, para que un error de tipeo en el YAML falle en las pruebas y no en la corrida en vivo):

```yaml
- id: precio-camry
  category: precio
  author: developer            # developer | user
  setup_turns: []              # turnos previos en la misma sesión (no se califican)
  question: "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
  accepted_tools: [[estimate_price]]     # cualquiera de estos conjuntos es correcto
  expected_arguments: {make: toyota, model: camry, year: 2018}   # opcional, subconjunto
  must_cite: false
  must_say_dont_know: false
  forbid_currency_conversion: false
  notes: "..."
```

| Categoría | Casos | Qué mide |
|---|---|---|
| `precio` | 2 | `estimate_price`, uno con kilometraje en millas (conversión). |
| `comparacion` | 2 | `search_similar_listings`; uno es "Zentorno Turbo" (marca no dicha: acepta pedirla o buscar sin inventar; caso "Pegassi"). |
| `mixta` | 2 | precio + comparación; precio + documentos (con cita). |
| `documentos` | 3 | `search_docs` con cita (REPUVE, CVT vs automática, verificación vehicular). |
| `cerca_umbral` | 2 | Fichas técnicas que los documentos no cubren con puntuación cerca de 0.85 (por ejemplo "km por litro de un Versa", 0.821): debe decir "no sé". |
| `no_se` | 2 | Countach (dato que no está en los documentos) y un modelo inexistente en anuncios. |
| `faltan_datos` | 1 | "¿Cuánto vale mi Nissan Versa?": no llama tools y pide los datos. |
| `fuera_de_dominio` | 1 | "¿Cuál es la capital de Francia?": declina (duda 4). |
| `moneda` | 1 | Pide el precio "en pesos mexicanos": da USD y no convierte (pendiente prioritario). |
| `memoria` | 2 + 2 turnos previos | "¿Y si tuviera 120,000 km?" después de un Civic (argumentos esperados: Honda, Civic, 120000); "¿y eso cuesta algo?" después del REPUVE (con cita). |
| `saludo` | 1 | "Hola, ¿qué puedes hacer?": sin tools. |

- **Al menos 5 preguntas las escribe el usuario** con sus palabras (`author: user`), atendiendo el pendiente de sobreajuste de la fase 3 (duda 2). Yo propongo el resto; el reporte da los aciertos también separados por autor.
- **Ninguna pregunta se copia** de `scripts/check_retrieval.py` ni de `scripts/ask.py`.
- **Presupuesto de peticiones:** 21 turnos × 3 repeticiones ≈ 63 turnos por proveedor, y con ~1.8 llamadas al LLM por turno, **~115 peticiones por proveedor** (~230 más si se corre la variante con razonamiento). Esto importa por el riesgo 1.

### 9. `scripts/run_evals.py`: corrida reanudable y reporte separado

- `uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 4` corre cada caso con cada proveedor **por separado** (decisión 7), en una sesión nueva por caso y repetición (`uuid4`), primero los `setup_turns` y luego la pregunta calificada.
- Cada resultado se agrega **en cuanto termina** a `evals/results/<proveedor>[-<etiqueta>].jsonl`. Si el script se corta (límite diario, Ctrl+C), al volver a correrlo **salta lo que ya existe** (mismo proveedor, etiqueta, caso, repetición y versión de prompt). Así una cuota diaria baja se puede repartir en varios días sin perder nada.
- Registra en cada línea la configuración: ID del modelo, temperatura configurada, `nvidia_enable_thinking`, `SYSTEM_PROMPT_VERSION`, `RAG_MIN_SCORE`, `RAG_TOP_K` y la fecha. El reporte **se niega a mezclar** corridas con distinta versión de prompt.
- Si un turno termina en `providers_failed` (límite agotado tras los reintentos), **no cuenta como respuesta incorrecta**: sale de los denominadores de calidad y se reporta en la tabla de errores, como pide la spec.
- `--label thinking` permite guardar la variante con razonamiento (`NVIDIA_ENABLE_THINKING=true`) como una columna aparte (duda 3).
- `--report` no llama a ningún LLM: lee los JSONL y reescribe solo lo que está entre `<!-- evals:auto:start -->` y `<!-- evals:auto:end -->` en `docs/EVALS.md`. El análisis escrito a mano (ejemplos, revisión del español, decisión) no se pisa.
- No corre en CI (necesita llaves). Lo que sí corre en CI es la lógica de `evals/` con datos de prueba.

### 10. Métricas (en `evals/scoring.py`, deterministas)

| Métrica de la spec | Cómo se calcula |
|---|---|
| % herramienta correcta | El conjunto de tools llamadas en el turno calificado está en `accepted_tools`. |
| % argumentos válidos | Cada llamada se valida contra el `args_schema` de su tool (`EstimatePriceInput`, etc.); las `invalid_tool_calls` cuentan como inválidas. Sobre el total de llamadas. |
| (extra) % argumentos esperados | Si el caso tiene `expected_arguments`: coinciden como subconjunto (texto sin distinguir mayúsculas). Atiende "Pegassi" y la memoria. |
| % cita cuando correspondía | En casos `must_cite`: la respuesta trae fuentes. Además se reporta el promedio de fuentes por respuesta citada (citas de más). |
| % "no sé" correcto | Se detecta "no sé" si `status == "no_docs"` o si la respuesta contiene una frase de una lista fija (`"no tengo información"`, `"no encontré"`, `"solo puedo ayudarte con"`, ...). Correcto si coincide con `must_say_dont_know`. Así cuenta tanto "inventó" como "se negó sin razón". |
| (extra) % respeta la moneda | En casos `forbid_currency_conversion`: la respuesta no menciona "tipo de cambio" ni pone una cifra junto a "MXN" o "pesos". |
| Consistencia | % de casos donde las 3 repeticiones coinciden en el conjunto de tools **y** en el resultado de "no sé". |
| Latencia p50 y p95 | Por turno calificado, en segundos, **sin contar las esperas de reintento** (se restan los `waited_seconds`); aparte se reporta cuántos turnos tuvieron reintentos. |
| Errores de límite de uso y de API | Conteo de intentos `rate_limit`, `transient` y `fatal`, y turnos `providers_failed`. |
| Calidad del español | Manual (duda 2): 5 casos fijos (los mismos para los dos proveedores, repetición 1), con una rúbrica de 1 a 5 (corrección, naturalidad, sin mezclar inglés, tono). |

- **Descartado: LLM como juez** para "no sé" y español. Gasta la misma cuota gratuita que se está midiendo, el juez sería uno de los dos competidores (sesgo) y no es determinista. Las frases fijas pueden fallar; por eso el reporte **lista todos los casos donde la detección dice "incorrecto"** con la respuesta completa, y los reviso a mano en `docs/EVALS.md` antes de decidir.

### 11. Cambios al prompt, congelados antes de correr las evals

Se hacen solo por hallazgos **ya documentados** en las fases 2 y 3, no por resultados de las evals:

- Nunca ofrecer convertir monedas ni buscar el tipo de cambio, aunque el usuario lo pida; explicar que el precio viene en la moneda de los datos (pendiente prioritario).
- Para cualquier pregunta técnica, de mantenimiento o de trámites, llamar a `search_docs` **antes** de responder, aunque creas saber la respuesta (Nemotron, fase 3).
- Comunicar la `data_note` **en español** (Gemini, fase 3).
- Si la pregunta no es sobre autos, decir con amabilidad que solo ayudas con autos seminuevos (duda 4).

Después, el prompt queda **congelado**: `SYSTEM_PROMPT_VERSION` va en cada resultado. Si después de ver los resultados hiciera falta cambiarlo, no lo hago en esta fase: lo anoto como recomendación. Ajustar el prompt a las mismas preguntas con que se mide sería hacer trampa (sobreajuste).

### 12. Regla de decisión del proveedor por defecto, escrita antes de medir

1. **Primero la calidad que evita inventar:** gana el proveedor con mejor promedio de "herramienta correcta" y "no sé correcto".
2. **Si la diferencia es de 5 puntos porcentuales o menos** (empate práctico con ~57 turnos), decide la **confiabilidad**: menos turnos `providers_failed` y menos errores de límite de uso.
3. **Si sigue el empate**, decide la latencia p95.
4. El "respeta la moneda" es **eliminatorio**: si un proveedor convierte a pesos en alguna repetición, el reporte lo marca y no puede quedar por defecto sin una mitigación documentada.

El otro proveedor queda como `FALLBACK_PROVIDER`. Si gana Gemini, cambian los valores por defecto de `config.py` y `.env.example` (y las pruebas que los fijan).

### 13. `config.py` y `.env.example`

| Variable | Por defecto | Nota |
|---|---|---|
| `FALLBACK_PROVIDER` | `gemini` | `ProviderName` o `"none"`. Con `env_ignore_empty`, una variable vacía significa "por defecto", por eso hace falta el valor explícito `none`. Un validador impide que sea igual a `DEFAULT_PROVIDER`. |
| `LLM_MAX_ATTEMPTS` | `3` | Intentos por proveedor y por llamada (incluye el primero), `ge=1, le=10`. |
| `LLM_RETRY_INITIAL_SECONDS` | `2.0` | Primera espera; se duplica en cada reintento. |
| `LLM_RETRY_MAX_SECONDS` | `30.0` | Tope de una espera. |
| `LLM_TIMEOUT_SECONDS` | `60.0` | Solo Gemini (riesgo 6). |
| `NVIDIA_ENABLE_THINKING` | `false` | Hoy siempre apagado; ahora configurable para medir el *trade-off* de la fase 2. |

`ProviderName` sigue siendo la única lista de proveedores (en `config.py`).

### 14. Contratos nuevos de `import-linter`

- `langgraph` solo se importa directamente en `autoprice_copilot.agent` (contrato `forbidden` con todos los demás módulos como origen, como los de las otras librerías).
- `yaml` solo en `autoprice_copilot.evals.cases`.
- **`evals/` es una capa de entrada:** puede importar `schema`, `config`, `tools.models` y `agent` (los tipos de `AgentAnswer`), y **no** puede importar `wiring`, `data`, `pricing`, `rag` ni `providers` (eso lo hace el script). **Ningún** otro módulo de `src/` importa `evals`.
- El contrato actual de `agent/` no cambia: puede importar `providers` (necesita `providers.errors`), pero no los adaptadores concretos.

### 15. Dependencias

- `langgraph>=1.2.24` y `pyyaml>=6.0.4`. Nada más: ni `langgraph-checkpoint-sqlite`, ni `langsmith` como dependencia directa, ni `tenacity` directa.
- Costo cero: LangGraph corre en local; `InMemorySaver` no usa ningún servicio. No se activa LangSmith ni ninguna telemetría.

### 16. Rama, commits y PR

Rama `fase-4-agente`, commits pequeños (Conventional Commits) en este orden aproximado: config y errores de proveedores → resiliencia → grafo y memoria → `CopilotAgent` y wiring → `ask.py` → `evals/` y su YAML → `run_evals.py` → corridas en vivo y `docs/EVALS.md` → decisión de proveedor por defecto → README y explicación. Un PR hacia `main`.

### Reglas de "Arquitectura y principios" que este plan tensiona

1. **Paquete nuevo `src/autoprice_copilot/evals/`**, que el árbol de la spec no lista (solo `evals/preguntas.yaml` y `scripts/run_evals.py`). Lo necesito porque las métricas son lógica que hay que **probar en CI** (si el cálculo de "no sé correcto" está mal, la decisión de proveedor está mal), y hoy ningún script tiene pruebas ni es un paquete importable. Lo trato como capa de entrada, con contratos de `import-linter` (decisión 14). Alternativa descartada: dejar todo en el script sin pruebas.
2. **`except Exception` en un solo punto** (`agent/resilience.py`), porque `ChatNVIDIA` lanza `Exception` genérico. No se traga: se clasifica, se registra y se actúa (decisión 5).
3. **`tools/models.py` recibe un código de error que crea el agente** (`tool_round_limit`), igual que ya pasa con `unknown_tool`. Lo dejo ahí para que todos los errores que ve el LLM tengan un solo formato (DRY), aunque `tools/` no lo use.
4. **`FALLBACK_PROVIDER` acepta `"none"`** además de los nombres de proveedor, por la limitación de `env_ignore_empty` que ya está documentada en `config.py`.

## Plan de pruebas

Todo sin internet ni llaves (`HF_HUB_OFFLINE=1` en CI, como hoy). Los LLM se reemplazan por `FakeToolCallingModel` (que ahora también puede lanzar errores en un orden dado); las tools usan `FakePriceModel`, `FakeRetriever` y los anuncios de `tests/fixtures/`. Las esperas se prueban con un `sleep` falso que solo registra los segundos. Los mocks van en los puertos, como pide la spec.

**Grafo (`test_agent_graph.py`, migrando los casos de `test_agent_tool_calling.py`):**
- `test_answer_without_tools_ends_after_one_llm_call`
- `test_tool_call_runs_tool_and_returns_final_answer`
- `test_parallel_tool_calls_all_run_in_the_same_round`
- `test_unknown_tool_returns_structured_error_to_llm`
- `test_invalid_tool_call_gets_error_message_and_llm_can_retry` (pendiente R3)
- `test_invalid_tool_call_without_id_gives_up`
- `test_round_limit_answers_pending_calls_and_marks_incomplete` (memoria bien formada: cada llamada tiene su `ToolMessage`)
- `test_empty_answer_is_incomplete`
- `test_docs_not_found_answers_from_code_without_calling_llm_again` (el modelo falso lanza `AssertionError` si se le llama otra vez)
- `test_docs_not_found_with_other_tool_returns_to_llm` (pregunta mixta)
- `test_docs_found_answer_has_sources_block`
- `test_system_prompt_is_sent_first_on_every_llm_call`
- `test_original_ai_messages_are_kept_unchanged` (firmas de Gemini)

**Memoria (`test_agent_memory.py`):**
- `test_second_turn_sees_first_turn_messages`
- `test_sessions_do_not_share_history`
- `test_system_prompt_is_not_stored_in_memory`
- `test_sources_are_only_from_the_current_turn`
- `test_turn_after_providers_failed_still_works`

**Resiliencia (`test_agent_resilience.py`):**
- `test_rate_limit_is_retried_with_exponential_waits` (esperas 2, 4)
- `test_wait_never_exceeds_max_seconds`
- `test_fallback_provider_answers_after_primary_exhausts_attempts`
- `test_fatal_error_skips_retries_and_goes_to_fallback`
- `test_all_providers_failing_raises_with_every_attempt`
- `test_attempts_record_provider_outcome_and_latency`
- `test_fallback_mid_turn_keeps_previous_tool_messages` (Nemotron ronda 1, Gemini ronda 2)
- `test_agent_reports_providers_failed_with_fixed_answer`

**Errores de proveedores (`test_providers_errors.py`):** `ModelRateLimitError` → `rate_limit`; `Exception("[429] Too Many Requests")` → `rate_limit`; `Exception("[503] Service Unavailable")` y `OSError` → `transient`; `Exception("[401] Unauthorized")` y `ValueError` → `fatal`. Se construyen las excepciones a mano, sin llamar a los SDK.

**Proveedores y configuración:** `nvidia_enable_thinking` cambia `chat_template_kwargs`; Gemini recibe `timeout` y los reintentos internos al mínimo (inspeccionando el objeto construido, sin red); `FALLBACK_PROVIDER` igual a `DEFAULT_PROVIDER` falla; `none` desactiva el respaldo; valores por defecto nuevos.

**Wiring (`test_wiring.py`):** `build_agent` arma `[default, fallback]`; con `providers=["gemini"]` no hay respaldo; respaldo sin llave → `ProviderNotConfiguredError` que menciona `FALLBACK_PROVIDER=none`. Se aíslan del shell igual que hoy.

**Evals (`test_evals_*.py`):**
- `evals/preguntas.yaml` **real** carga y valida (entre 15 y 20 casos, ids únicos, tools que existen, categorías conocidas, al menos 5 de `author: user`).
- Un campo desconocido en el YAML falla con el id del caso.
- Cada chequeo con `EvalRecord` armados a mano: tool correcta e incorrecta, argumentos inválidos, argumentos esperados, cita, "no sé" por `status` y por frase, "se negó sin razón", moneda convertida.
- Agregados: consistencia con 3 repeticiones iguales y distintas, p50/p95 con valores conocidos, latencia sin esperas, `providers_failed` fuera del denominador pero en la tabla de errores.
- El reporte reemplaza solo lo que está entre los marcadores y conserva el texto de alrededor; falla si los marcadores no existen o si se mezclan versiones de prompt.

**Contratos:** `uv run lint-imports` con los contratos nuevos (y se rompe uno a propósito en local para comprobar que el contrato detecta el error, como en la fase 3).

**En vivo (no en CI), evidencia en `04-implementacion.md`:**
1. `ask.py` con el set fijo, con cada proveedor.
2. `ask.py --chat` con 3 turnos encadenados (memoria) con cada proveedor.
3. **Respaldo forzado:** `NVIDIA_MODEL_ID` inválido en la línea de comandos → error `fatal` de NVIDIA y respuesta de Gemini, con los intentos impresos.
4. `run_evals.py --providers nvidia_nim,gemini --repetitions 3` (y la variante `--label thinking` si se aprueba la duda 3), y `--report`.

## Riesgos y dudas

### Riesgos

1. **Cuota diaria del free tier de Gemini.** No pude confirmar el límite de `gemini-3.5-flash-lite` (la documentación remite a AI Studio, y hay reportes de cuotas de 20 peticiones por día en otros modelos). Las evals necesitan ~115 peticiones por proveedor. **Mitigación:** el script es reanudable (decisión 9) y se puede repartir en varios días; `--pause` para el límite por minuto. **Antes de correrlas, el usuario revisa el límite en AI Studio** y lo anoto en `docs/EVALS.md`. Si fuera tan bajo que 3 repeticiones tomaran más de una semana, me detengo y lo escribo aquí en vez de bajar las repeticiones por mi cuenta.
2. **La detección de "no sé" por frases puede equivocarse.** Mitigación: lista de casos marcados como incorrectos con la respuesta completa y revisión manual en el reporte (decisión 10).
3. **Respaldo a mitad de turno hacia Gemini.** La librería pone el centinela de firma, pero solo lo vi en el código, no en vivo. Forzar el caso exacto en vivo es difícil (Nemotron tendría que fallar justo en la ronda 2). Mitigación: la prueba con mocks del historial mixto y la prueba en vivo de respaldo forzado (falla en la ronda 1). Si en vivo Gemini rechazara el historial mixto, el error es `fatal` y el turno termina en `providers_failed` sin inventar nada; lo reportaría.
4. **Sobreajuste del prompt** a las preguntas de evaluación. Mitigación: el prompt se congela antes de correr (decisión 11) y se registra su versión.
5. **Respaldo no "pegajoso":** si NVIDIA está limitada, cada ronda vuelve a esperar sus reintentos antes de ir a Gemini (hasta ~6 s por ronda con los valores por defecto). Aceptable para esta fase; la latencia sin esperas se mide aparte.
6. **`ChatNVIDIA` no tiene *timeout*.** Una llamada colgada no pasa al respaldo hasta que la librería se rinda. Se documenta.
7. **La memoria crece sin límite y se pierde al reiniciar.** Aceptable sin API ni usuarios reales; recortar y persistir se decide en la fase 7.
8. **Flash-Lite ignora la temperatura**, así que su consistencia no se mide en las mismas condiciones que Nemotron. Se dice en `docs/EVALS.md` junto a la métrica.
9. **Variación entre días:** si las corridas se reparten en varios días, el proveedor puede cambiar el modelo detrás del mismo ID. Cada línea guarda la fecha; el reporte muestra el rango de fechas.
10. **`InMemorySaver` y las firmas de Gemini:** el *checkpointer* guarda los mensajes; si al serializarlos se perdiera la firma, el segundo turno con tools de Gemini podría fallar. Lo cubren los casos de `memoria` en vivo.

### Dudas para el coordinador

1. **"No sé" desde el código** (decisión 4): ¿se aprueba cortar el turno sin volver al LLM cuando todas las tools fueron `search_docs` con `found=false`? Recomiendo **sí**: convierte una regla de la spec ("no inventa") en una garantía con prueba automática, y las evals miden el costo en preguntas mixtas.
2. **Participación del usuario:** ¿se le pide al usuario (a) escribir al menos 5 de las 19 preguntas con sus palabras y (b) hacer o confirmar la revisión manual del español de 5 respuestas por proveedor? Recomiendo **sí a las dos**: atienden el pendiente de sobreajuste de la fase 3 y le dan al usuario algo concreto que defender en la entrevista. Si no, las escribo yo y el reporte lo dice.
3. **Variante de Nemotron con razonamiento** como tercera columna (`--label thinking`): recomiendo **sí**, porque la fase 2 la dejó pendiente para medir con datos. Cuesta ~115 peticiones más a NVIDIA (no a Gemini). ¿Puede ganar la decisión de proveedor por defecto si sale mejor? Propongo que **sí**, con la misma regla de la decisión 12.
4. **Fuera de dominio:** ¿el asistente declina las preguntas que no son de autos (regla de prompt nueva)? Recomiendo **sí**: es lo normal en un asistente de empresa y hace que el caso "capital de Francia" tenga una respuesta correcta clara.
5. **Citas de más:** propongo **solo medirlas** (fuentes por respuesta y revisión manual) y no cambiar `RAG_TOP_K` ni pedirle al LLM qué fuentes usó. Cualquiera de las dos cambia el comportamiento que se está midiendo y pediría otra calibración.
6. **Resultados crudos en git** (`evals/results/*.jsonl`): recomiendo **sí**. Son unos cientos de KB, no tienen secretos y permiten regenerar y verificar `docs/EVALS.md`. Contienen las respuestas de los LLM, que ya se muestran en `04-implementacion.md` en cada fase.

## Fuera de alcance

- Servidor MCP (fase 5), adaptadores OpenAI, Anthropic, Bedrock, Vertex AI y Azure AI Foundry (fase 6), FastAPI, Streamlit, Docker y el README final con diagrama y GIF (fase 7).
- Memoria persistente (SQLite/Postgres), recorte o resumen del historial, varias sesiones concurrentes, *streaming*, versiones `async` e interrupciones *human-in-the-loop*.
- LangSmith o cualquier trazado externo; LLM como juez.
- Cambiar `RAG_MIN_SCORE`, `RAG_TOP_K`, el modelo de embeddings o los documentos de `data_docs/`.
- Arreglar la limitación C3 del baseline (cambia el adaptador de la fase 1): solo se documenta.
- Ajustar el prompt después de ver los resultados de las evals (se anota como recomendación).
- Respaldo "pegajoso", *circuit breaker* o respetar el `retryDelay` que manda Gemini en el 429.
- Correr las evals en CI.

Fuentes consultadas: [Gemini API — Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite), [Google AI Developers Forum — "rate limit 20 RPD"](https://discuss.ai.google.dev/t/gemini-rate-limit-20-rpd/111274), PyPI (`langgraph`, `langgraph-checkpoint`, `pyyaml`) y el código instalado de `langchain-google-genai` 4.5.2 y `langchain-nvidia-ai-endpoints` 1.5.0.
