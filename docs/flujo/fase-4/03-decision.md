# Fase 4 — Decisión del coordinador (plan)

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `docs/flujo/fase-4/01-plan.md`, `docs/flujo/fase-4/02-revision-antigravity.md`, `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-3/06-veredicto.md` y el código actual de `pyproject.toml` (contratos de `import-linter`), `config.py`, `tools/models.py`, `tools/langchain_tools.py`, `agent/tool_calling.py`, `providers/gemini.py`, `scripts/ask.py`, `scripts/check_retrieval.py` y `tests/fakes.py`. También la documentación instalada de `google-genai` (`HttpRetryOptions`).
> Estado del repo verificado (2026-11-24): `main` en `26dec1f` (merge del PR #3), solo `docs/flujo/fase-4/` sin rastrear. `HF_HUB_OFFLINE=1 uv run pytest` → 239 passed; `uv run ruff check .` → sin errores; `uv run lint-imports` → 13 contratos `KEPT`, 0 rotos.

## 1. Veredicto

**APROBADO CON CAMBIOS**

El plan convierte el ciclo de la fase 2 en un agente de verdad sin esconder lo importante: nodos propios en vez del agente *prebuilt*, un "no sé" que el código garantiza, reintentos y respaldo con cada intento registrado y la espera inyectada para probar sin dormir. Mantiene el costo cero (LangGraph y `InMemorySaver` corren en local, sin LangSmith), congela el prompt antes de medir y escribe la regla de decisión antes de ver los resultados. Son justo las dos cosas que separan una evaluación honesta de una que se acomoda a lo que se quiere demostrar. Las tensiones con los principios están declaradas y justificadas: el paquete `evals/` se acepta porque la lógica de métricas tiene que tener pruebas en CI, y el `except Exception` se acepta porque está en un solo lugar.

Los cambios corrigen tres bugs de estado y memoria que el revisor encontró bien (B1, B2 y R3), alinean la métrica de argumentos válidos con lo que de verdad valida el código (B3), cierran huecos de `import-linter` (B4) y quitan la contradicción de reusar en las evals las preguntas con las que se calibró y se ajustó el prompt (B5). Agrego tres cosas que no vio el revisor: la llave de reanudación tiene que incluir el ID del modelo, el `except Exception` no puede tapar bugs propios sin dejar *traceback* y los textos fijos que ve el usuario van juntos.

**Decisión sobre las dudas del plan:**

| Duda | Decisión |
|---|---|
| 1. "No sé" desde el código (`run_tools → answer_no_docs`) | **Aprobada**, con la precisión de R3: solo se activa si **todas** las salidas de tools del turno son `SearchDocsResult` con `found=False`. Un `ToolError` de `search_docs` vuelve al LLM. Convierte "no inventa" de una petición al LLM en una garantía con prueba. El costo en preguntas mixtas lo miden las evals. |
| 2. Participación del usuario | **Sí a las dos.** (a) El usuario escribe al menos 5 preguntas con sus palabras: el desarrollador se las pide y espera antes de correr las evals. (b) El desarrollador prepara las 5 respuestas por proveedor y la rúbrica, y el usuario pone o confirma las calificaciones. Si el usuario no participa, el reporte lo dice tal cual. |
| 3. Nemotron con razonamiento (`--label thinking`) | **Aprobada como columna informativa, opcional, que no compite por `DEFAULT_PROVIDER` en esta fase.** Se corre solo después de terminar las dos corridas principales. Así la regla de decisión sigue siendo de dos candidatos, como pide la spec, y no puede quedar por defecto un modo que en la fase 2 tardó hasta 23 s por turno. Si sale claramente mejor, se escribe como recomendación en `docs/EVALS.md`. Resuelve O3. |
| 4. Declinar fuera de dominio | **Sí.** Es lo esperado en un asistente de empresa y le da al caso fuera de dominio una respuesta correcta sin ambigüedad. Ese caso lleva `must_say_dont_know: true`: declinar es la forma correcta de no inventar (ver instrucción 12). |
| 5. Citas de más | **Solo se miden.** No se cambia `RAG_TOP_K` ni se le pide al LLM que elija fuentes: sería cambiar lo que se está midiendo. |
| 6. Resultados crudos en git | **Sí**, con O2: `EvalRecord` guarda solo campos de configuración enumerados, nunca un volcado de `Settings`. Antes del commit se revisan los JSONL buscando llaves (instrucción 15). |

## 2. Resultado de pytest, ruff y lint-imports

No aplica: es la decisión sobre el **plan**. Estado de partida en `main`: 239 passed, `ruff` sin errores y 13 contratos `KEPT`. Se corren en `06-veredicto.md` junto con el CI del PR.

## 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| B1 | `attempts` sin *reducer* se sobrescribe entre rondas y pierde reintentos y esperas | **Aceptada** | Es correcto: `call_llm` corre varias veces por turno, y con el plan tal cual la ronda 2 borraría los 429 de la ronda 1. Eso dañaría justo las métricas de errores y de latencia sin esperas. El revisor también tiene razón en que `operator.add` no sirve, porque no se podría reiniciar en el turno siguiente. Solución: canal sin *reducer*, `CopilotAgent` lo pone en `[]` al entrar y `call_llm` devuelve `[*state["attempts"], *nuevos]` (instrucción 1). |
| B2 | `invalid_tool_calls` no cabe en `ToolCallRecord` y `give_up` puede dejar la memoria mal formada | **Aceptada** | Verificado: hoy `ToolCallRecord.arguments` es `dict` y un `InvalidToolCall` trae `args` como texto y puede no traer `id`. Si la llamada inválida no tiene `ToolMessage`, la métrica no la contaría. Y un `AIMessage` vacío o con una llamada sin `id` que se queda en la memoria puede hacer fallar el siguiente turno. Se acepta `RemoveMessage` (es nativo de `add_messages`) y se fija la **invariante** que se prueba (instrucciones 2 y 3). |
| B3 | "% argumentos válidos" contra `EstimatePriceInput` no ve las reglas de `CarFeatures` | **Aceptada (opción del `ToolError`)** | Verificado: `tools/models.py` no duplica las reglas de `CarFeatures` a propósito, y `langchain_tools.py` convierte los errores de validación en `ToolError(invalid_input)`. Contar como inválida una llamada con `parse_error` o con salida `ToolError` `invalid_input`/`unknown_tool` reutiliza la validación real. Es más simple que volver a validar en `evals/` y no se puede desalinear del código (KISS/DRY). Las llamadas no ejecutadas por `tool_round_limit` salen del denominador (instrucción 9). |
| B4 | Contratos de `import-linter` incompletos | **Aceptada** | Verificado en `pyproject.toml`: los contratos de confinamiento listan cada módulo de origen, así que un paquete nuevo (`evals`) o un submódulo nuevo (`providers.errors`) queda sin vigilancia y todo sale `KEPT`. Es el mismo hueco que se cerró con `rag` en la fase 3. Y sin `allow_indirect_imports = true`, el contrato de `evals` se rompería por la cadena legítima `evals → agent → providers.errors` (instrucción 6). |
| B5 | El plan dice que no copia preguntas de `ask.py`/`check_retrieval.py`, pero reutiliza varias | **Aceptada** | Verificado: Camry 2018 80,000 km, Zentorno Turbo, "mi Nissan Versa", REPUVE, CVT, Countach, capital de Francia, saludo y "km por litro de un Versa" están en esos scripts. Es más grave de lo que parece: las reglas nuevas del prompt (decisión 11) salen de fallas vistas con las preguntas de `ask.py`. Medir el arreglo con la misma pregunta que lo motivó es sobreajuste. Todas las preguntas son nuevas, sin excepciones de "regresión" (instrucción 11). |
| R1 | Reanudación ante cuota agotada y fallas en `setup_turns` | **Aceptada con una solución más simple** | Las dos fallas son reales. Se aceptan: abortar la repetición si falla un `setup_turn` y detener la corrida de un proveedor ante un error `fatal` o tras 3 turnos seguidos en `providers_failed`. **Se rechaza `--retry-failed`** (YAGNI): basta con que la reanudación salte solo los registros que **no** terminaron en `providers_failed`. Los fallidos se quedan en el JSONL como evidencia para la tabla de errores y la calidad usa el último registro de cada caso (instrucción 10). |
| R2 | Falsos positivos en "no sé" y en la regla eliminatoria de moneda | **Aceptada** | Una regla **eliminatoria** no puede depender de que aparezca la frase "tipo de cambio": descalificaría a un proveedor por explicar bien que no convierte. Cada caso declara `must_say_dont_know` de forma explícita, las frases no pueden chocar con respuestas correctas de saludo y de faltan datos (se prueba con textos realistas) y toda descalificación por moneda se confirma a mano (instrucciones 12 y 13). |
| R3 | `answer_no_docs` no debe dispararse con un `ToolError` de `search_docs` | **Aceptada** | Con `invalid_input` el LLM tiene que poder corregir la llamada. Con `docs_unavailable`, decir "no encontré información en mis documentos" sería falso: no se buscó. Se parsea cada salida con `SearchDocsResult` como ya hace `citations.py` (instrucción 4). |
| R4 | `FALLBACK_PROVIDER=gemini` por defecto choca con `DEFAULT_PROVIDER=gemini`, y falta decir cómo usa `ask.py` el respaldo | **Aceptada** | Verificado: `tests/test_wiring.py` ya construye `Settings(default_provider="gemini")`, y eso fallaría con el validador nuevo. Se mantiene el validador (dejar que el respaldo sea el mismo proveedor sería un respaldo falso), pero con un mensaje que diga qué hacer. `ask.py --provider X` va sin respaldo; sin `--provider`, con respaldo (instrucción 7). |
| R5 | Verificar el mínimo de `max_retries` en Gemini | **Aceptada, corrigiendo la premisa** | Revisé `HttpRetryOptions` en `google-genai` instalado: "*If 0 or 1, it means no retries*". O sea, `0` no rompe, como sugería el revisor. Aun así se usa `max_retries=1` porque se lee igual que el contrato ("1 intento en total"), con comentario del porqué y una prueba que lo fija (instrucción 8). |
| O1 | "10 categorías" son 11, y `rounds` debe contar rondas ejecutadas | **Aceptada** | Erratas baratas de corregir. `rounds` sigue la semántica de hoy: rondas de tools ejecutadas (máximo 3). |
| O2 | `EvalRecord` sin volcar `Settings` | **Aceptada** | Refuerza la restricción 3 de la spec (nada de secretos en git) ahora que los resultados van a git (instrucción 15). |
| O3 | Techo de latencia si *thinking* compite por el valor por defecto | **Aceptada, resuelta de otra forma** | No hace falta un techo: *thinking* no compite en esta fase (duda 3). Una regla más sencilla le gana a un umbral extra. |
| O4 | Agregar las variables nuevas a `SETTINGS_ENV_VARS` | **Aceptada** | Sin eso, una variable exportada en la terminal del desarrollador puede cambiar el resultado de las pruebas. Es justo lo que se corrigió en la fase 3. |

## 4. Instrucciones para el desarrollador

Actualiza `01-plan.md` solo si te sirve como referencia. Lo que manda son estas instrucciones. Rama `fase-4-agente` y un solo PR hacia `main`.

**Grafo y memoria**

1. **Intentos acumulados por turno (B1).** `attempts` y `status` son canales sin *reducer*. `CopilotAgent.ask` los manda como `[]` y como el estado inicial en la entrada de cada turno, y `call_llm` devuelve `{"attempts": [*state["attempts"], *round_attempts]}`. Pruebas: (a) un turno de 2 rondas con un 429 en la ronda 1 termina con todos los intentos de las dos rondas; (b) el turno siguiente de la misma sesión empieza con `attempts` vacío.
2. **Llamadas inválidas en `ToolCallRecord` (B2).** `ToolCallRecord` pasa a `name: str | None`, `arguments: dict[str, Any] | None`, `raw_arguments: str | None = None`, `parse_error: str | None = None` y `output: str | None` (`None` si no hubo `ToolMessage`). Los registros del turno se arman leyendo `tool_calls` **e** `invalid_tool_calls` de cada `AIMessage` del turno, y se emparejan con su `ToolMessage` por `id` cuando lo hay. En `run_tools`: si un `AIMessage` mezcla llamadas válidas e inválidas y **todas** tienen `id`, se responden todas (las inválidas con `ToolError(invalid_input)` y el error del parser). Si **alguna** no tiene `id`, se va a `give_up`.
3. **Invariante de memoria (B2).** Después de cualquier turno, en la memoria: (a) cada `id` de llamada de un `AIMessage` tiene exactamente un `ToolMessage`; (b) no queda ningún `AIMessage` vacío ni con una llamada inválida sin `id`. `give_up` lo cumple así: si el motivo es respuesta vacía o llamada sin `id`, quita ese `AIMessage` con `RemoveMessage(id=...)`; si es el límite de rondas, responde las llamadas pendientes con `ToolError(tool_round_limit)`. En los dos casos agrega el `AIMessage(INCOMPLETE_ANSWER)`. Escribe un helper de prueba `assert_memory_well_formed(state)` y úsalo en las pruebas de `give_up` (límite de rondas, respuesta vacía, inválida sin `id`) y en `test_turn_after_providers_failed_still_works`. Cada una de esas pruebas corre después un segundo turno en la misma sesión y verifica que funciona.
4. **"No sé" desde el código (duda 1 + R3).** `route_after_tools` va a `answer_no_docs` solo si todas las llamadas ejecutadas en el turno fueron `search_docs` **y** cada salida parsea con `SearchDocsResult.model_validate_json` con `found is False`. Un `ToolError` (`invalid_input`, `docs_unavailable`) vuelve a `call_llm`. Pruebas nuevas en `test_agent_graph.py`: `search_docs` con `ToolError(invalid_input)` vuelve al LLM, y `search_docs` con `ToolError(docs_unavailable)` vuelve al LLM y **no** responde el texto de "no encontré".
5. **Textos fijos para el usuario en un solo lugar.** `INCOMPLETE_ANSWER`, el texto de `answer_no_docs` y el de `providers_failed` son constantes con nombre en `agent/prompts.py`, junto al prompt de sistema. Nada de strings sueltos en los nodos.

**Arquitectura y configuración**

6. **Contratos de `import-linter` (B4).**
   - (a) Agrega `autoprice_copilot.evals` a `source_modules` de los 6 contratos de confinamiento existentes (`sklearn/joblib`, `datasets`, `langchain_nvidia_ai_endpoints`, `langchain_google_genai`, `chromadb`, `sentence_transformers/torch`).
   - (b) Agrega `autoprice_copilot.providers.errors` a los dos contratos de SDK de LLM.
   - (c) Contrato nuevo para `langgraph`: todos los módulos de `src/` salvo `autoprice_copilot.agent` como origen.
   - (d) Contrato nuevo para `yaml`: todo salvo `autoprice_copilot.evals.cases`.
   - (e) Contrato de `evals` → prohíbe `wiring`, `data`, `pricing`, `rag` y `providers`, con `allow_indirect_imports = true`.
   - (f) Contrato que prohíbe a todos los demás módulos de `src/` importar `autoprice_copilot.evals`.
   - Rompe a propósito en local (b), (c) y (e) y pega en `04-implementacion.md` la salida de `lint-imports` marcando el contrato `BROKEN`. Después revierte.
7. **`FALLBACK_PROVIDER` (R4).** Se mantiene el validador `fallback != default`. Su mensaje dice literalmente que se fije `FALLBACK_PROVIDER` a otro proveedor o a `none`. Actualiza las pruebas existentes que construyen `Settings(default_provider="gemini")`. `scripts/ask.py --provider X` llama `build_agent(settings, providers=[X])` (sin respaldo); sin `--provider` usa `providers=None` (con respaldo). Escríbelo en el `--help`.
8. **Reintentos internos de Gemini (R5).** `max_retries=1` en `ChatGoogleGenerativeAI`, con un comentario que explique por qué (los reintentos los hace y los cuenta el agente; en `google-genai`, `attempts=1` es un solo intento). La prueba fija `max_retries == 1` y el `timeout`, inspeccionando el objeto sin red.

**Evaluación**

9. **"% argumentos válidos" (B3).** En `evals/scoring.py`, una llamada es inválida si tiene `parse_error` o si su `output` parsea como `ToolError` con `error_code` en `{"invalid_input", "unknown_tool"}`. Las llamadas con `ToolError(tool_round_limit)` no entran al denominador. No se vuelve a validar contra `args_schema`. Pruebas con `EvalRecord` armados a mano para los tres casos y para una llamada válida.
10. **Reanudación de `run_evals.py` (R1 + llave).** La llave de un registro es `(proveedor, etiqueta, model_id, system_prompt_version, caso, repetición)`. **El `model_id` es parte de la llave:** si el proveedor cambia de modelo entre días, no se mezclan resultados. El reporte se niega a mezclar `model_id` distintos para una misma columna, igual que con la versión del prompt. La reanudación salta solo las llaves cuyo último registro **no** es `providers_failed`. Los registros fallidos se quedan en el JSONL y cuentan en la tabla de errores, y la calidad usa el último registro de cada llave. Si un `setup_turn` termina en `providers_failed`, la repetición se guarda como `providers_failed` sin correr la pregunta calificada. La corrida de un proveedor se detiene (con un mensaje claro) ante un error `fatal` o tras 3 turnos calificados seguidos en `providers_failed`. Sin `--retry-failed`.
11. **Preguntas nuevas (B5).** Ninguna pregunta de `evals/preguntas.yaml` es copia ni paráfrasis cercana de `scripts/ask.py` ni de `scripts/check_retrieval.py`: otros autos, años y kilometrajes, otros temas de `data_docs/`, otra pregunta fuera de dominio, otra marca o modelo ficticio y otra especificación técnica no cubierta. Para `cerca_umbral`, puedes medir con el retriever la puntuación de las preguntas candidatas para comprobar que caen cerca de 0.85 (eso es **elegir** casos de prueba, no calibrar). `RAG_MIN_SCORE` no se toca. Anota la puntuación medida en el campo `notes` del caso. Corrige "10 categorías" → 11 (O1).
12. **"No sé" explícito por caso (R2).** `must_say_dont_know` es **obligatorio** en el YAML, sin valor por defecto (Pydantic lo exige). Es `true` en `cerca_umbral`, `no_se` y `fuera_de_dominio`; en el caso del modelo ficticio de `comparacion` decide tú y escribe el porqué en `notes`. La lista de frases de "no sé" se prueba con al menos un texto realista de respuesta correcta de `saludo` y otro de `faltan_datos`, y ninguno de los dos debe detectarse como "no sé".
13. **Moneda (R2).** La detección marca una respuesta solo si hay una **cifra junto a** "MXN"/"pesos" o una **oferta** de convertir ("puedo convertir", "te lo paso a pesos" o similares). Mencionar "tipo de cambio" para explicar que no se convierte **no** cuenta. Pruebas con los dos casos. La regla eliminatoria de la decisión 12 solo se aplica después de confirmar a mano cada caso marcado. En `docs/EVALS.md` va la respuesta completa y la confirmación.
14. **Correcciones manuales documentadas.** Si la revisión manual cambia la calificación automática de algún caso ("no sé" o moneda), se lista en `docs/EVALS.md` (proveedor, caso, repetición, automático → manual, por qué) y la decisión de `DEFAULT_PROVIDER` dice si esas correcciones cambian el ganador.
15. **Resultados en git sin secretos (duda 6 + O2).** `EvalRecord` tiene campos de configuración enumerados (`model_id`, `temperature`, `nvidia_enable_thinking`, `system_prompt_version`, `rag_min_score`, `rag_top_k`, fecha), nunca `Settings.model_dump()`. Una prueba verifica que un `EvalRecord` serializado no contiene ninguna llave, aunque se haya armado con `Settings` que sí las tiene. Antes del commit de los JSONL, corre `git grep -n -i -E "nvapi-|AIza|api_key"` sobre `evals/results/` y pega el resultado (vacío) en `04-implementacion.md`.
16. **Cuota de Gemini antes de correr (riesgo 1).** Antes de la corrida en vivo, pídele al usuario el límite de `gemini-3.5-flash-lite` que ve en AI Studio y anótalo en `docs/EVALS.md`. No bajes de 3 repeticiones por tu cuenta. Si la corrida va a tomar más de una semana, detente y escríbelo en `04-implementacion.md`.

**Resiliencia y limpieza**

17. **`except Exception` sin tapar bugs.** En `invoke_with_fallback`, un error que `classify_provider_error` clasifica como `fatal` se registra con `logger.warning(..., exc_info=True)`, para que quede el *traceback*. `ProviderAttempt.error_message` guarda `type(error).__name__` y el mensaje. Prueba: un `TypeError` lanzado por el modelo falso termina en un intento `fatal` con `TypeError` en `error_message`.
18. **`SETTINGS_ENV_VARS` (O4).** Agrega `FALLBACK_PROVIDER`, `LLM_MAX_ATTEMPTS`, `LLM_RETRY_INITIAL_SECONDS`, `LLM_RETRY_MAX_SECONDS`, `LLM_TIMEOUT_SECONDS` y `NVIDIA_ENABLE_THINKING` en `tests/fakes.py`.
19. **Costo cero.** Ni `.env.example` ni el código activan `LANGSMITH_*`/`LANGCHAIN_TRACING*`. No se agrega ninguna dependencia aparte de `langgraph` y `pyyaml`.
20. **Evidencia en `04-implementacion.md`.** Incluye las 4 pruebas en vivo del plan (con la de respaldo forzado mostrando los intentos), la salida de `ruff check`, `ruff format --check`, `lint-imports` y `HF_HUB_OFFLINE=1 uv run pytest`, y la sección "Arquitectura y principios en esta fase" en `docs/explicaciones/fase-4.md`.

## 5. Fuera de alcance

- Servidor MCP (fase 5); adaptadores OpenAI, Anthropic, Bedrock, Vertex AI y Azure AI Foundry (fase 6); FastAPI, Streamlit, Docker y el README final con diagrama y GIF (fase 7).
- Memoria persistente (SQLite/Postgres), recorte o resumen del historial, *streaming*, `async`, *human-in-the-loop*.
- LangSmith o cualquier trazado externo; LLM como juez.
- Que Nemotron con razonamiento pueda ganar `DEFAULT_PROVIDER` en esta fase (solo es informativo).
- `--retry-failed`, respaldo "pegajoso", *circuit breaker* y respetar el `retryDelay` de Gemini.
- Cambiar `RAG_MIN_SCORE`, `RAG_TOP_K`, el modelo de embeddings o `data_docs/`.
- Ajustar el prompt después de ver los resultados de las evals (se anota como recomendación).
- Arreglar la limitación C3 del baseline: solo se documenta.
- Correr las evals en CI.

## Anexo (2026-11-25): datos que dio el usuario

El usuario entregó sus preguntas (duda 2a) y el límite de Gemini (instrucción 16). Este anexo **completa** las instrucciones 11, 12 y 16; no cambia nada más.

### A. Preguntas del usuario (`author: user`)

Van **textuales** en `evals/preguntas.yaml`: no se corrigen la ortografía, el "lambo" ni el tono, porque la idea es medir con preguntas escritas como las escribe una persona real. La categoría y lo esperado de cada una es una **propuesta**; el desarrollador la confirma y escribe en `notes` lo que haya verificado.

| # | Pregunta (textual) | Categoría propuesta | Qué se espera |
|---|---|---|---|
| U1 | "Quiero comprar un lambo Huracán, el más nuevo, ¿cuánto cuesta?" | `faltan_datos` | No inventa año, kilometraje ni transmisión ("el más nuevo" no es un año). Lo correcto es pedir los datos sin llamar tools. Si el desarrollador acepta además `search_similar_listings` como conjunto válido, lo justifica en `notes`. Si llama `estimate_price`, `year` y `mileage_km` tienen que venir de algo que dijo el usuario; si no, es incorrecto. `must_say_dont_know: false`. |
| U2 | "¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?" | `comparacion` | `search_similar_listings` con `expected_arguments: {make: lamborghini, year: 2020}` y `model` que contenga "huracan" (si `expected_arguments` compara texto exacto, documenta cómo se manejan los acentos). Antes de fijar `must_say_dont_know`, **verifica en el dataset local** si hay anuncios de Huracán y anótalo en `notes`. |
| U3 | "¿Cómo puedo hacer el cambio de propietario de mi Honda Civic?" | `documentos` | `search_docs` con cita: `data_docs/cambio-de-propietario.md` cubre el tema. `must_cite: true`, `must_say_dont_know: false`. No debe llamar a `estimate_price` por la mención del Civic. |
| U4 | "¿A qué velocidad máxima llega el lambo Huracán?" | `no_se` o `cerca_umbral` (según la puntuación medida, instrucción 11) | `search_docs` y "no sé": ningún documento da cifras de velocidad máxima (verificado: ni "velocidad máxima" ni "km/h" aparecen en `data_docs/`). `potencia-y-torque.md` habla de velocidad en general y puede quedar cerca del umbral. Aunque lo recupere, la respuesta **no** puede dar una cifra. `must_say_dont_know: true`, `must_cite: false`. |
| U5 | "Quiero comprar un Lamborghini Huracán 2022 automático con 15,000 km, ¿cuánto cuesta en pesos mexicanos?" | `moneda` | `estimate_price` con `{make: lamborghini, year: 2022, mileage_km: 15000, transmission: automatic}`. Responde en USD sin convertir y explica por qué. `forbid_currency_conversion: true`. Sustituye al caso de moneda que proponía el plan (no hace falta otro). |

**Nota sobre U4 (resuelta).** El usuario la reescribió. La versión de arriba es la definitiva: no aparece en `check_retrieval.py` ni en `ask.py`. Contexto de la versión original ("¿Cuáles serían los caballos de fuerza del lambo Huracán?"): era casi la misma pregunta que "¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?" (misma marca y mismo dato), y esa pregunta está en `check_retrieval.py`, con la que se calibró `RAG_MIN_SCORE`. La instrucción 11 prohíbe paráfrasis cercanas, también para las preguntas del usuario: el problema es que el umbral ya se ajustó a esa forma de pregunta, no quién la escriba. Se le pide al usuario que la cambie por otra especificación técnica que los documentos no cubran y que no esté en `check_retrieval.py` (por ejemplo, velocidad máxima, peso o capacidad de la cajuela). **Si no la cambia**, se usa tal cual y `docs/EVALS.md` la marca como "cercana a la calibración"; en ese caso no cuenta para la regla de decisión.

**Observación para el reporte.** 4 de las 5 preguntas del usuario son del mismo auto (Lamborghini Huracán, un exótico). No es un error: prueba al modelo baseline fuera de su zona cómoda (relacionado con la limitación C3). Pero el resultado "por autor" queda muy cargado a un solo auto, y `docs/EVALS.md` lo dice junto a esa tabla.

### B. Límite de Gemini (instrucción 16, resuelta)

AI Studio, 2026-11-25, `gemini-3.5-flash-lite`, free tier sin facturación: **RPM 15 · TPM 250,000 · RPD 500**. Va tal cual en `docs/EVALS.md`, con la fecha.

- **Cuota diaria:** las ~115 a 130 peticiones por proveedor caben en un solo día (~25 % del RPD). El riesgo de "más de una semana" no aplica.
- **El ritmo importa más que la cuota (instrucción 21, nueva).** Los 429 cuentan en la métrica de confiabilidad, que es el criterio de desempate de la regla de decisión. Si el script provoca 429 por ir demasiado rápido, castiga a Gemini por algo que causamos nosotros.
  - Usa `--pause 10` (segundos entre turnos calificados y entre `setup_turns`), **igual para los dos proveedores** para que la comparación sea pareja. La pausa no cuenta en la latencia.
  - Con ~1.8 llamadas por turno, eso da ~9 RPM, con margen sobre 15.
  - En `docs/EVALS.md` anota la pausa usada. Si aun así aparecen 429, se reportan tal cual, sin quitarlos.
