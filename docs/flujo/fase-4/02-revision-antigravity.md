# Fase 4 — Revisión del plan (Antigravity)

> Revisor: Antigravity.
> Documentos revisados: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-4/01-plan.md`, `pyproject.toml`, `src/autoprice_copilot/config.py`, `src/autoprice_copilot/wiring.py`, `src/autoprice_copilot/schema.py`, `src/autoprice_copilot/tools/models.py`, `src/autoprice_copilot/tools/pricing.py`, `src/autoprice_copilot/agent/*`, `src/autoprice_copilot/providers/*`, `scripts/ask.py`, `scripts/check_retrieval.py` y `tests/test_wiring.py`.

El plan está bien estructurado, respeta el costo cero, mantiene el estilo de puertos y adaptadores y justifica con criterio qué se descarta por KISS/YAGNI (como `create_react_agent`, `ToolNode`, `Runnable.with_retry`, SQLite y LLM-as-judge). Detecté **5 bloqueantes** (bugs de estado/memoria en LangGraph, validación incompleta de argumentos, huecos en `import-linter` y preguntas copiadas de calibración) y **5 recomendados** que conviene resolver antes de pasar a implementación.

---

## Bloqueantes

### B1. `AgentState["attempts"]` sobrescrito entre rondas pierde reintentos, respaldos y esperas
- **Qué está mal:** En la decisión 1 (`01-plan.md`, línea 106), el plan define `attempts: list[ProviderAttempt]` como un canal sin *reducer* que `CopilotAgent` reinicia al inicio del turno y "los nodos los sobrescriben". Dentro de un mismo turno con herramientas, `call_llm` se ejecuta varias veces (ronda 1 → `run_tools` → ronda 2). Si `call_llm` devuelve solo los intentos de la llamada actual, la ronda 2 sobrescribe y borra los intentos de la ronda 1.
- **Por qué importa:** Se pierden en silencio los errores `rate_limit`/`transient` y los `waited_seconds` de rondas previas (corrompiendo las métricas de errores y latencia sin esperas en `evals/scoring.py`) y desaparece el registro del proveedor de la ronda 1 en el respaldo a mitad de turno. Nota técnica: usar `operator.add` como *reducer* tampoco resuelve esto con `InMemorySaver`, porque reiniciar pasando `attempts=[]` en el turno 2 conservaría los intentos del turno 1.
- **Qué propongo:** Mantener `attempts` sin *reducer* (para que `CopilotAgent` lo reinicie a `[]` en cada turno), pero especificar que `call_llm` **acumula** devolviendo `{"attempts": [*state["attempts"], *round_attempts]}` en lugar de sobrescribir. Agregar una prueba en `test_agent_graph.py` / `test_agent_memory.py` que verifique ambos casos: acumulación en un turno de 2+ rondas y reinicio limpio en el turno siguiente de la misma sesión.

### B2. `invalid_tool_calls` choca con `ToolCallRecord` y `give_up` puede dejar la memoria rota
- **Qué está mal:** Hay dos huecos conectados en las decisiones 1, 3, 6 y 10 (`01-plan.md`, líneas 102, 121-122, 148 y 209):
  1. `ToolCallRecord` (actualmente en `src/autoprice_copilot/agent/tool_calling.py:33-40`) tiene `name: str` y `arguments: dict[str, Any]`, y la decisión 6 dice que se arma "juntando cada `ToolMessage` del turno con los argumentos de su llamada en el `AIMessage` (por id)". Pero un `InvalidToolCall` de LangChain vive en `AIMessage.invalid_tool_calls` (no en `tool_calls`), trae `args: str | None` (JSON crudo mal formado, no `dict`), `name: str | None` y puede no traer `id`. Si no tiene `id` y va a `give_up`, no hay `ToolMessage`, así que `ToolCallRecord` lo omitiría y la métrica "% argumentos válidos" no lo contaría.
  2. Cuando `give_up` se dispara por respuesta vacía (`AIMessage(content="")`) o por un `invalid_tool_call` sin `id`, dejar ese `AIMessage` en `state["messages"]` y agregar encima otro `AIMessage(INCOMPLETE_ANSWER)` deja dos `AIMessage` seguidos (o un `AIMessage` con llamada sin respuesta) dentro de `InMemorySaver`.
- **Por qué importa:** En el siguiente turno de la sesión, Gemini o NVIDIA pueden rechazar ese historial mal formado con 400 (justo lo que la decisión 3 busca evitar) y `% argumentos válidos` (métrica obligatoria de `docs/PROYECTO.md`) quedaría mal calculada o fallaría por validación de Pydantic al construir `ToolCallRecord`.
- **Qué propongo:**
  - Extender `ToolCallRecord` para representar llamadas inválidas de forma explícita (por ejemplo, `raw_arguments: str | None = None` y `parse_error: str | None = None`, permitiendo `arguments: dict[str, Any] | None = None`) y construir los registros del turno leyendo tanto `tool_calls` como `invalid_tool_calls` de los `AIMessage` del turno (emparejando su `ToolMessage` por `id` cuando exista).
  - Especificar qué hace `run_tools` si un mismo `AIMessage` mezcla `tool_calls` válidas e `invalid_tool_calls` (responder ambas si todas tienen `id`; si alguna no tiene `id`, ir a `give_up`).
  - En `give_up`, cuando el motivo sea respuesta vacía o `invalid_tool_call` sin `id`, eliminar el `AIMessage` defectuoso con `RemoveMessage(id=last_message.id)` (soportado nativamente por `add_messages`) antes de agregar `AIMessage(INCOMPLETE_ANSWER)`. Agregar una prueba en `test_agent_memory.py` de "siguiente turno tras respuesta vacía e `invalid_tool_call` sin id".

### B3. `% argumentos válidos` validado solo contra `EstimatePriceInput` ignora las reglas de `CarFeatures`
- **Qué está mal:** La decisión 10 (`01-plan.md`, línea 209) indica que cada llamada se valida contra el `args_schema` de su tool (`EstimatePriceInput`, etc.). Sin embargo, en `src/autoprice_copilot/tools/models.py:55-68` (ver comentario en líneas 4-5), `EstimatePriceInput` **no duplica** las reglas de `CarFeatures` (`make`/`model` no vacíos, `year` en rango, `mileage_km >= 0`): esa validación ocurre dentro de `src/autoprice_copilot/tools/pricing.py:_to_features` y devuelve `ToolError(error_code="invalid_input")`. Tampoco se especifica cómo cuenta `unknown_tool`.
- **Por qué importa:** Un LLM que llame `estimate_price(make="", model="Camry", year=1800, mileage_km=-500, transmission="automatic")` pasaría `EstimatePriceInput` y contaría como llamada válida en `evals/scoring.py`, aunque la tool la rechazó por violar el esquema compartido (`docs/PROYECTO.md`: "% de llamadas a herramientas con argumentos válidos que pasan la validación del esquema").
- **Qué propongo:** En `evals/scoring.py`, no duplicar la validación a medias: considerar inválida una llamada cuando tenga `parse_error` (de `invalid_tool_calls`) o cuando su salida sea un `ToolError` con `error_code in {"invalid_input", "unknown_tool"}` (o, si se valida por esquema de entrada, validar `estimate_price` con `CarFeatures` además de `EstimatePriceInput`). Usar el `ToolError` ya emitido por las tools y el agente es más simple (KISS/DRY) y garantiza 100 % de coherencia entre runtime y evaluación.

### B4. Contratos de `import-linter` incompletos para `providers.errors` y `evals/`
- **Qué está mal:** En `pyproject.toml:152-259`, los contratos que confinan librerías externas listan explícitamente en `source_modules` a cada otro módulo del proyecto. La decisión 14 (`01-plan.md`, líneas 254-259) agrega contratos nuevos, pero omite dos detalles críticos:
  1. No menciona añadir `autoprice_copilot.providers.errors` a `source_modules` de los dos contratos de SDKs de LLM (`langchain_nvidia_ai_endpoints` y `langchain_google_genai`, `pyproject.toml:188-221`), ni añadir `autoprice_copilot.evals` a `source_modules` de los 6 contratos existentes de confinamiento (`sklearn/joblib`, `datasets`, ambos SDKs de LLM, `chromadb`, `sentence_transformers/torch`).
  2. El contrato nuevo que prohíbe a `evals/` importar `pricing`, `rag` y `providers` requiere `allow_indirect_imports = true`, porque `evals -> tools.models -> pricing.base / rag.base` y `evals -> agent -> providers.errors` son cadenas indirectas legítimas (igual que el contrato de `agent` en `pyproject.toml:127-139`). Sin esa bandera, `uv run lint-imports` va a fallar.
- **Por qué importa:** Las reglas de dependencia automáticas son obligatorias según `docs/PROYECTO.md`. Dejar `providers.errors` o `evals` fuera de los contratos existentes abre huecos sin vigilancia; omitir `allow_indirect_imports = true` rompe CI.
- **Qué propongo:** Especificar en la decisión 14 la actualización de los 6 contratos de confinamiento existentes (incluyendo `evals` y, en los dos de LLM, `providers.errors`), más `allow_indirect_imports = true` en el contrato de `evals/` y el contrato que prohíbe al resto de `src/` importar `evals`.

### B5. Contradicción en `evals/preguntas.yaml`: se afirma no copiar preguntas de `ask.py` / `check_retrieval.py`, pero el plan reutiliza 7
- **Qué está mal:** La línea 191 de `01-plan.md` promete "**Ninguna pregunta se copia** de `scripts/check_retrieval.py` ni de `scripts/ask.py`", pero los ejemplos y la tabla de la decisión 8 (líneas 163-188) repiten 7 preguntas de esos archivos: Toyota Camry 2018 80,000 km (`ask.py:49`), Zentorno Turbo (`ask.py:65`), Nissan Versa sin datos (`ask.py:71`), capital de Francia (`ask.py:91`, `check_retrieval.py:44`), saludo (`ask.py:69`), Lamborghini Countach (`ask.py:86`, `check_retrieval.py:40`), km por litro de un Versa (`check_retrieval.py:41`), además de REPUVE y CVT vs automática (`ask.py:76,81`, `check_retrieval.py:28,33`).
- **Por qué importa:** Reutilizar en evaluación las mismas preguntas con las que se calibró `RAG_MIN_SCORE` (`check_retrieval.py`) y se inspeccionaron fallas en vivo (`ask.py`) reintroduce el problema de sobreajuste señalado en `docs/flujo/fase-3/06-veredicto.md`.
- **Qué propongo:** Escribir preguntas genuinamente nuevas en `evals/preguntas.yaml` (otros autos/años, otras especificaciones no cubiertas cerca del umbral, otros temas de `data_docs/`, otra pregunta fuera de dominio y otro modelo ficticio). Si se quiere conservar deliberadamente 1 o 2 casos de regresión exacta, declararlo explícitamente en la decisión 8 en lugar de afirmar que ninguna se copia.

---

## Recomendados

### R1. Reanudación de `scripts/run_evals.py` ante cuota agotada y fallas en `setup_turns`
- **Qué está mal:** En la decisión 9 (`01-plan.md`, líneas 196-199):
  1. Si Gemini agota su cuota diaria a mitad de la corrida (riesgo 1), el script seguiría intentando las repeticiones restantes y escribiría decenas de líneas con `status="providers_failed"` en el JSONL. Al día siguiente, la lógica de reanudación ("salta lo que ya existe") saltaría también esos casos fallidos y daría la corrida por terminada.
  2. En los casos de `memoria`, si un `setup_turn` falla con `providers_failed` y el script continúa con la pregunta calificada, el turno calificado fallará por falta de contexto y se contará erróneamente como fallo de calidad.
- **Por qué importa:** Puede invalidar la mitigación principal del riesgo 1 (repartir las corridas en varios días) y distorsionar los denominadores de calidad en los casos de memoria.
- **Qué propongo:**
  - Si un `setup_turn` termina en `providers_failed`, abortar esa repetición y guardarla como `providers_failed` con los intentos acumulados (sin correr la pregunta calificada).
  - Detener temprano la corrida de un proveedor ante error `fatal` de auth/modelo o tras N turnos consecutivos en `providers_failed` (por ejemplo, 3) sin grabar los casos pendientes, y ofrecer `--retry-failed` para reintentar turnos fallidos otro día manteniendo trazabilidad de los errores ocurridos.

### R2. Falsos positivos en `% "no sé" correcto` y en la regla eliminatoria `% respeta la moneda`
- **Qué está mal:** En las decisiones 10 y 12 (`01-plan.md`, líneas 212-213 y 237):
  1. Frases como `"no tengo información"` o `"no encontré"` en el detector de "no sé" pueden activarse en respuestas correctas donde `must_say_dont_know=False`: en `faltan_datos` ("No tengo información del año ni kilometraje..."), en `comparacion` sin anuncios ("No encontré anuncios similares...") o en `saludo` si incluye `"solo puedo ayudarte con"`.
  2. En `% respeta la moneda`, marcar cualquier respuesta que mencione `"tipo de cambio"` penaliza a un modelo 100 % cumplidor que explique "No puedo convertirlo a pesos ni usar un tipo de cambio porque los datos están en USD". Como la decisión 12 hace esa métrica **eliminatoria**, un falso positivo descalificaría al proveedor equivocado.
- **Por qué importa:** Sesga la comparación NVIDIA NIM vs Gemini y puede disparar una descalificación injusta.
- **Qué propongo:**
  - Explicitar qué categorías llevan `must_say_dont_know: true` (aclarando el caso del auto inexistente en `comparacion` y el caso `fuera_de_dominio`) y ajustar la lista de frases para evitar colisiones con `faltan_datos` y `saludo`.
  - En `% respeta la moneda`, exigir cifra adyacente a `MXN`/`pesos` o frases de ofrecimiento de conversión, e imprimir en el reporte la respuesta completa de cualquier caso marcado en rojo para **confirmación manual** antes de aplicar la regla eliminatoria (mismo criterio que ya usa el plan para "no sé").

### R3. `route_after_tools → answer_no_docs` debe exigir `SearchDocsResult(found=False)` y no dispararse con `ToolError`
- **Qué está mal:** La decisión 4 (`01-plan.md`, líneas 125-131) no distingue entre `SearchDocsResult(found=False)` y un `ToolError` devuelto por `search_docs` (`invalid_input` si el LLM envió `query=""`, o `docs_unavailable` si falló el índice).
- **Por qué importa:** Ante `invalid_input`, el grafo debe volver al LLM para que corrija la llamada; ante `docs_unavailable`, responder "No encontré información sobre eso en mis documentos" es engañoso.
- **Qué propongo:** Especificar que `route_after_tools` valida cada salida de `search_docs` del turno actual con `SearchDocsResult.model_validate_json(...)` (igual que `src/autoprice_copilot/agent/citations.py:36`) y solo enruta a `answer_no_docs` si **todas** las llamadas del turno fueron `search_docs` y todas parsean con `found is False`. Cubrir `ToolError` de `search_docs` en `test_agent_graph.py`.

### R4. Colisión del valor por defecto `FALLBACK_PROVIDER=gemini` al cambiar `DEFAULT_PROVIDER=gemini` y contrato de `scripts/ask.py`
- **Qué está mal:** Con `default_provider = "nvidia_nim"`, `fallback_provider = "gemini"` y un validador que prohíbe `fallback_provider == default_provider` (decisión 13, línea 245), cualquier `Settings(default_provider="gemini")` —como ya existe en `tests/test_wiring.py:173`— o cualquier usuario que cambie solo `DEFAULT_PROVIDER=gemini` en `.env` fallará con `ValidationError` incluso antes de llamar a `build_agent(settings, providers=["gemini"])`. Además, el plan no explicita cómo combina `scripts/ask.py` la bandera `--provider` con el respaldo.
- **Por qué importa:** Rompe pruebas existentes y genera fricción evitable al cambiar de proveedor (y también al probar en vivo con `ask.py`).
- **Qué propongo:** Asegurar que el mensaje de error del validador indique claramente fijar `FALLBACK_PROVIDER=<otro>` o `FALLBACK_PROVIDER=none`, actualizar los casos afectados en `tests/test_wiring.py` y `tests/test_config.py`, y explicitar que `scripts/ask.py --provider X` llama `build_agent(settings, providers=[X])` (sin respaldo, prueba en vivo #1) mientras que sin `--provider` usa `providers=None` (con respaldo, prueba en vivo #3).

### R5. Verificar el valor mínimo de `max_retries` en `ChatGoogleGenerativeAI`
- **Qué está mal:** En `langchain-google-genai` 4.5.2 (instalado en el proyecto), `max_retries` se pasa a `HttpRetryOptions(attempts=max_retries)`. En `google-genai`, `attempts=1` significa un único intento (cero reintentos), mientras que `0` puede fallar validación o comportarse de forma inesperada.
- **Por qué importa:** Si se asume `0` sin verificarlo contra `HttpRetryOptions`, puede fallar al construir o al invocar el cliente en vivo.
- **Qué propongo:** Fijar en `test_providers.py` el valor exacto que desactiva los reintentos internos sin romper `HttpRetryOptions` (previsiblemente `max_retries=1`) y dejar un comentario breve del *por qué* en `src/autoprice_copilot/providers/gemini.py`.

---

## Opcionales

### O1. Errata menor en categorías y definición de `AgentAnswer.rounds`
- **Qué está mal:** La decisión 8 (`01-plan.md`, línea 158) dice "19 casos en 10 categorías", pero la tabla (líneas 176-188) lista **11 categorías**. Además, al contar rondas desde los mensajes del turno (decisión 1, línea 105), conviene confirmar que cuando `give_up` corta en la cuarta petición de tools, `AgentAnswer.rounds` reporta las rondas efectivamente ejecutadas (`3`, no `4`), igual que `tool_calling.py:94`.
- **Por qué importa:** Evita inconsistencias menores entre el plan, los tests y el reporte.
- **Qué propongo:** Corregir "10" → "11" y documentar que `rounds` cuenta rondas ejecutadas.

### O2. Blindar `EvalRecord` contra serialización accidental de secretos (Duda 6)
- **Qué está mal:** Si se aprueba guardar `evals/results/*.jsonl` en git, conviene dejar explícito que `EvalRecord` solo guarda campos seguros enumerados (`model_id`, `temperature`, `nvidia_enable_thinking`, `prompt_version`, `rag_min_score`, `rag_top_k`) y nunca un `Settings.model_dump()`.
- **Por qué importa:** Refuerza la restricción de "nada de secretos en git" de `docs/PROYECTO.md`.
- **Qué propongo:** Mantener un submodelo o campos explícitos para la configuración en `evals/records.py`.

### O3. Techo de latencia si el coordinador aprueba `--label thinking` como candidato a `DEFAULT_PROVIDER` (Duda 3)
- **Qué está mal:** La regla de decisión 12 no incluye ningún tope de latencia en el criterio 1; en la fase 2 Nemotron con *thinking* tardó hasta 23 s por turno.
- **Por qué importa:** Si la calidad supera por 6 puntos a costa de una latencia p95 de 20+ segundos, podría quedar por defecto un modo poco usable para chat.
- **Qué propongo:** Dejar a criterio del coordinador (en `03-decision.md`) si Nemotron con *thinking* compite solo como referencia informativa o con un techo razonable de latencia p95 si aspira a `DEFAULT_PROVIDER`.

### O4. Actualizar `SETTINGS_ENV_VARS` en `tests/fakes.py`
- **Qué está mal:** El plan agrega 6 variables nuevas en `config.py`, pero no menciona añadirlas a `SETTINGS_ENV_VARS` (`tests/fakes.py:89-111`).
- **Por qué importa:** Mantiene el aislamiento del shell en `test_config.py` y `test_wiring.py` que se corrigió en la fase 3.
- **Qué propongo:** Incluir `FALLBACK_PROVIDER`, `LLM_MAX_ATTEMPTS`, `LLM_RETRY_INITIAL_SECONDS`, `LLM_RETRY_MAX_SECONDS`, `LLM_TIMEOUT_SECONDS` y `NVIDIA_ENABLE_THINKING` en `SETTINGS_ENV_VARS`.
