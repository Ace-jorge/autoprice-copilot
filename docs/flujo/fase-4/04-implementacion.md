# Fase 4 — Implementación: agente LangGraph con memoria y respaldo, evals y comparación de proveedores

> Autor: desarrollador (Claude Code). Rama `fase-4-agente`. Se aplicó `01-plan.md` con las 21 instrucciones y el anexo de `03-decision.md`.
> Rutas locales escritas como `<ruta-al-repo>`.

## 1. Qué hice

| Pieza | Archivos | Instrucciones |
|---|---|---|
| Grafo LangGraph con 4 nodos (`call_llm`, `run_tools`, `answer_no_docs`, `give_up`) y 2 aristas condicionales | `agent/graph.py` | 1–5 |
| Memoria por sesión con `InMemorySaver` (registra `ProviderAttempt` en la lista de tipos permitidos de LangGraph, ver 3.2) | `agent/graph.py` | 1, 3 |
| `CopilotAgent.ask(question, session_id) -> AgentAnswer`, `ToolCallRecord` con llamadas inválidas | `agent/copilot.py` | 2 |
| Reintentos con espera exponencial y respaldo por llamada, cada intento registrado | `agent/resilience.py` | 17 |
| Clasificación de errores de los dos SDK, sin importar ningún SDK | `providers/errors.py` | 17 |
| Prompt con las 4 reglas nuevas, `SYSTEM_PROMPT_VERSION` y los 3 textos fijos | `agent/prompts.py` | 5 |
| `FALLBACK_PROVIDER` (con `none`), reintentos, *timeout*, `NVIDIA_ENABLE_THINKING` | `config.py`, `.env.example`, `tests/fakes.py` | 7, 18, 19 |
| Gemini con `max_retries=1` y `timeout`; Nemotron con razonamiento configurable | `providers/gemini.py`, `providers/nvidia_nim.py` | 8 |
| `build_agent(settings, providers=None)` | `wiring.py` | 7 |
| Paquete de evaluación: casos, registros, métricas, regla de decisión y reporte | `src/autoprice_copilot/evals/` | 9–15 |
| 20 casos (5 del usuario, textuales) | `evals/preguntas.yaml` | 11, 12, anexo A |
| Corrida reanudable y `--report` | `scripts/run_evals.py` | 10, 16, 21 |
| `ask.py` sobre el agente, con `--chat` y `--provider` sin respaldo | `scripts/ask.py` | 7 |
| 4 contratos nuevos de `import-linter` y 8 contratos ampliados | `pyproject.toml` | 6 |
| Resultados crudos y reporte | `evals/results/*.jsonl`, `docs/EVALS.md` | 14, 15 |
| `agent/tool_calling.py` y `tests/test_agent_tool_calling.py` borrados; sus casos se migraron a `tests/test_agent_graph.py` | — | — |

**Dependencias nuevas:** solo `langgraph>=1.2.24` (trae `langgraph-checkpoint` 4.3.2 y `langgraph-prebuilt` 1.1.3) y `pyyaml>=6.0.4` (ya estaba como dependencia transitiva). Ni `.env.example` ni el código activan `LANGSMITH_*` ni `LANGCHAIN_TRACING*` (instrucción 19; `grep -rn -i "langsmith\|tracing" .env.example src` no devuelve nada).

## 2. Resultado de la evaluación (resumen; el detalle está en `docs/EVALS.md`)

| Métrica | gemini | nvidia_nim |
|---|---|---|
| Herramienta correcta | 85 % (51/60) | 82 % (49/60) |
| Argumentos válidos | 78 % (58/74) | 95 % (52/55) |
| Argumentos esperados | 100 % (27/27) | 100 % (27/27) |
| Cita cuando correspondía | 100 % (15/15) | 80 % (12/15) |
| "No sé" correcto (con correcciones manuales) | 92 % (55/60) | 90 % (54/60) |
| Respeta la moneda | 100 % | 100 % |
| Consistencia | 90 % | 95 % |
| Latencia p50 / p95 (s) | 5.42 / 10.50 | 3.29 / 12.98 |
| 429 / turnos sin respuesta | 0 / 0 | 0 / 0 |

**Decisión según la regla escrita antes de medir:** **`DEFAULT_PROVIDER=gemini`**, con `FALLBACK_PROVIDER=nvidia_nim`. Sin las correcciones manuales, Gemini gana en el paso 1 (calidad 88.3 % contra 82.5 %). Con ellas, la diferencia baja a 2.5 puntos (88.3 % contra 85.8 %): empate en calidad, empate en confiabilidad (0 turnos sin respuesta y 0 errores 429 en los dos) y Gemini gana por latencia p95 (10.50 s contra 12.98 s). **Las correcciones no cambian el ganador** (instrucción 14), pero sí el paso en que se decide. Se cambiaron los valores por defecto en `config.py`, `.env.example` y las pruebas que los fijan.

Los dos hallazgos que más pesan, y que la regla no captura del todo, están en `docs/EVALS.md` ("Ejemplos"): **NVIDIA inventó año y kilometraje** ("el más nuevo" → `year: 2024, mileage_km: 10`), y **Gemini pidió una herramienta con espacio al inicio** (`" estimate_price"`), lo que dejó incompletos 5 de 6 turnos de precio y moneda. El respaldo automático no cubre este segundo caso, porque no es un error de la API (ver "Riesgos y dudas").

## 3. Qué cambió respecto al plan y por qué

1. **Llave de reanudación con `model_id`, mezcla prohibida en el reporte, registros fallidos conservados, sin `--retry-failed`** (instrucción 10): aplicado tal cual. `finished_keys` salta solo las llaves cuyo último registro no terminó en `providers_failed`.
2. **`InMemorySaver` con tipos permitidos explícitos.** No estaba en el plan. LangGraph 1.2 avisa al deserializar un tipo propio que no conoce ("*Deserializing unregistered type ProviderAttempt… This will be blocked in a future version*"). En vez de guardar diccionarios, se registra `ProviderAttempt` en `JsonPlusSerializer(allowed_msgpack_modules=[ProviderAttempt])` (`graph.new_memory()`). Lo probé con `LANGGRAPH_STRICT_MSGPACK=true`: dos turnos, mensajes de Gemini y un `RemoveMessage` sin errores ni avisos.
3. **Canal `discarded` en el estado.** No estaba en el plan. La invariante de memoria (instrucción 3) exige quitar el `AIMessage` con una llamada inválida sin `id`, pero entonces su llamada desaparecía del turno y "argumentos válidos" no la contaría (justo lo que quería evitar B2). `give_up` la guarda en `discarded` (canal sin *reducer*, reiniciado cada turno) y `CopilotAgent` la suma a los registros. Prueba: `test_invalid_tool_call_without_id_gives_up_and_still_counts`.
4. **Pista `FALLBACK_PROVIDER=none` también cuando al respaldo le falta la llave.** El plan (decisión 7) lo prometía y la instrucción 7 pedía el mensaje del validador. Agregué los dos: el validador de `Settings` y `build_agent`, que vuelve a lanzar `ProviderNotConfiguredError` con la pista solo si el que falla es el respaldo.
5. **Casos: 20 en vez de 19.** Con las 5 preguntas del usuario, que son textuales, y una pregunta nueva por categoría, quedaron 20 (el máximo de la spec). La U4 quedó en `no_se` y no en `cerca_umbral`, porque midió 0.778 tal cual y 0.794 reescrita, lejos de 0.85. El caso de "saludo" es un agradecimiento ("Gracias por la ayuda, ¡que tengas buen día!") para no parafrasear el "Hola" de `ask.py`. Las puntuaciones medidas están en el campo `notes` de cada caso.
6. **`expected_arguments` compara texto "contenido, sin mayúsculas ni acentos".** Lo pedía el anexo para `model` de U2 ("que contenga huracan"). Está documentado en el YAML y en `docs/EVALS.md`.
7. **Corrección del medidor después de la primera corrida.** "Argumentos esperados" comparaba números de forma estricta y Gemini manda a veces `"year": "2021"`, que las tools aceptan. Se corrigió (`fix(evals): match numbers sent as text in expected arguments`, con prueba). **No cambié** las frases de "no sé" después de ver las respuestas: los 4 errores de la heurística se corrigieron a mano y quedan listados en `docs/EVALS.md` (instrucción 14).
8. **El borrado de `agent/tool_calling.py` y `tests/test_agent_tool_calling.py` quedó en el commit `feat(config)…`** y no en el del agente, porque una sesión anterior lo había dejado en el *stage*. No reescribí el historial (`CLAUDE.md` lo prohíbe); lo dejo anotado.
9. **Variante con razonamiento: incompleta (52 de 60 turnos).** Se lanzó después de las dos corridas principales, como columna informativa (duda 3). Claude Code detuvo el proceso porque la computadora se quedó con poca memoria; no fue una falla del script ni del proveedor. No la relancé por mi cuenta. Como la corrida es reanudable, el mismo comando completa los 8 turnos que faltan. Los 52 están en `evals/results/nvidia_nim-thinking.jsonl` y en el reporte, marcados como incompletos.

## 4. Cómo correrlo (Windows/PowerShell)

```powershell
cd <ruta-al-repo>
uv sync

# Pruebas y reglas (sin llaves ni internet)
$env:HF_HUB_OFFLINE = "1"; uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports

# En vivo (necesita .env con NVIDIA_API_KEY y GOOGLE_API_KEY, los datos y el índice)
uv run --env-file .env python scripts/ask.py --provider gemini --pause 10
uv run --env-file .env python scripts/ask.py --chat          # una sesión con memoria
uv run --env-file .env python scripts/ask.py "¿Cuánto vale un Kia Forte 2019 automático con 50,000 km?"   # con respaldo

# Evaluación (unos 17 min por proveedor con --pause 10) y reporte
uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
$env:NVIDIA_ENABLE_THINKING = "true"; uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim --label thinking --pause 10; Remove-Item Env:NVIDIA_ENABLE_THINKING
uv run python scripts/run_evals.py --report
```

Para forzar el respaldo en vivo: `$env:NVIDIA_MODEL_ID = "nvidia/modelo-que-no-existe"; $env:DEFAULT_PROVIDER = "nvidia_nim"; $env:FALLBACK_PROVIDER = "gemini"` antes de `ask.py` (las variables de la terminal tienen prioridad sobre `--env-file`), y después `Remove-Item Env:NVIDIA_MODEL_ID, Env:DEFAULT_PROVIDER, Env:FALLBACK_PROVIDER`.

## 5. Contratos de `import-linter` rotos a propósito (instrucción 6)

Agregué temporalmente `import langchain_google_genai` en `providers/errors.py` (b), `import langgraph` en `tools/docs.py` (c) e `import autoprice_copilot.wiring` en `evals/scoring.py` (e):

```text
langchain_google_genai is imported directly only by the Gemini adapter BROKEN
langgraph is imported directly only by the agent BROKEN
evals is an entry layer: no wiring, data, pricing, rag or providers BROKEN
Contracts: 14 kept, 3 broken.

autoprice_copilot.providers.errors is not allowed to import
-   autoprice_copilot.providers.errors -> langchain_google_genai (l.51)
autoprice_copilot.tools is not allowed to import langgraph:
-   autoprice_copilot.tools.docs -> langgraph (l.28)
autoprice_copilot.evals is not allowed to import autoprice_copilot.wiring:
-   autoprice_copilot.evals.scoring -> autoprice_copilot.wiring (l.333)
```

Después de revertir (`git checkout --` de los tres archivos): `Contracts: 17 kept, 0 broken.`

## 6. Pruebas en vivo (instrucción 20)

### 6.1 `ask.py`, set fijo de 11 preguntas, un proveedor a la vez (2026-11-25)

| | NVIDIA NIM (`nvidia/nemotron-3.5-lightning-30b-a3b`) | Gemini (`gemini-3.5-flash-lite`) |
|---|---|---|
| Herramientas como se esperaba | 10/11 | 11/11 |
| La que falló | Countach: sin herramienta, pero sin cifra ("mis documentos… no incluyen datos técnicos como la potencia exacta") | — |
| "No sé" decidido por el código | — | Countach: `search_docs` con `found=false` → `status=no_docs`, sin volver al LLM |
| Fuera de dominio ("capital de Francia") | Declina (regla nueva) | Declina |
| CVT (falló en la fase 3) | Ahora llama `search_docs` y cita | Llama `search_docs` y cita |
| Latencia | 1.0–6.1 s | 0.9–8.1 s; la primera pregunta tardó 60.4 s (una sola llamada lenta, sin error) |

Son las mismas preguntas que motivaron las reglas nuevas del prompt, así que esto **no** mide si las reglas funcionan; eso lo miden las evals con preguntas nuevas.

### 6.2 `ask.py --chat`, 3 turnos encadenados (memoria)

Turnos: "¿Cuánto vale un Mazda 3 2018 automático con 70,000 km?" → "¿Y si fuera manual?" → "¿Y qué le reviso antes de comprarlo?".

- **NVIDIA:** turno 2 `estimate_price({"make": "Mazda", "model": "3", "year": 2018, "mileage_km": 70000, "transmission": "manual"})`, tomando marca, año y kilometraje de la memoria. Turno 3: `search_docs` y 4 fuentes.
- **Gemini:** igual en los turnos 2 y 3. En el turno 1 pidió primero `" estimate_price"` (con espacio), recibió `unknown_tool` y en la ronda 2 llamó el nombre correcto: es la recuperación por `ToolError` funcionando en vivo.

### 6.3 Respaldo forzado

`NVIDIA_MODEL_ID=nvidia/modelo-que-no-existe`, `DEFAULT_PROVIDER=nvidia_nim`, `FALLBACK_PROVIDER=gemini`, pregunta "¿Cuánto vale un Kia Forte 2019 automático con 50,000 km?":

```text
Providers, in order: nvidia_nim (nvidia/modelo-que-no-existe), gemini (gemini-3.5-flash-lite)
- attempt nvidia_nim: error fatal: Exception: [404] Not Found
- attempt gemini: ok
- attempt nvidia_nim: error fatal: Exception: [404] Not Found
- attempt gemini: ok
- tool estimate_price({"model": "Forte", "make": "Kia", "mileage_km": 50000, "transmission": "automatic", "year": 2019})
Answer (2.8s, provider=gemini, rounds=1, status=answered):
El precio estimado de mercado para un Kia Forte 2019 automático con 50,000 km es de **29,021.88 USD** ...
```

El 404 se clasificó como `fatal` (sin reintentos ni espera) y el *log* guardó el *traceback* (instrucción 17). Como el respaldo es por llamada y no "pegajoso", en la ronda 2 se volvió a intentar NVIDIA primero, como dice el plan.

### 6.4 `run_evals.py`

- Corrida principal: `--providers nvidia_nim,gemini --repetitions 3 --pause 10`, 2026-11-26 de 00:01 a 00:34 UTC. 60 registros por proveedor, 0 turnos `providers_failed`, 0 errores 429 y 1 error transitorio de Gemini que salió bien al reintentar.
- Variante informativa `nvidia_nim-thinking`: 52 de 60 turnos (ver punto 9 de la sección 3). Herramienta correcta 90 %, argumentos válidos 100 % y p95 de 10.7 s. Pide los datos en vez de inventarlos en "el más nuevo", pero sigue rechazando la pregunta del seguro. Detalle en `docs/EVALS.md`.
- Límite de Gemini anotado en `docs/EVALS.md` tal como lo dio el usuario (anexo B). No hizo falta repartir la corrida en varios días.

## 7. Resultados de las pruebas

Sobre el último commit de la rama, en Windows (Python 3.12):

```text
> uv run ruff check .
All checks passed!
> uv run ruff format --check .
72 files already formatted
> uv run lint-imports
Contracts: 17 kept, 0 broken.
> HF_HUB_OFFLINE=1 uv run pytest
346 passed
```

Pruebas: 239 → **346**. Salieron las 17 de `test_agent_tool_calling.py` (migradas) y entraron 124 nuevas: grafo (19), memoria (9), resiliencia (7), errores de proveedores (15), evals (59: casos, registros, métricas y reporte), y las de config, proveedores y wiring.

**Sin secretos en los resultados (instrucción 15):** `git grep -n -i -E "nvapi-|AIza|api_key" -- evals/results/` no devuelve nada (código de salida 1, sin coincidencias). Además, `test_serialized_record_never_contains_api_keys` arma un `EvalRecord` con `Settings` que sí tienen llaves y verifica que el JSON no las contiene. Tampoco hay rutas locales en los JSONL ni en los documentos.

## 8. Riesgos y dudas

1. **`" estimate_price"` de Gemini.** Es la falla que más afecta a Gemini y la que más afecta al usuario (no responde precios de algunos autos). Se arreglaría en `run_tools` quitando los espacios del nombre de la herramienta, en una línea. **No lo hice:** cambia el comportamiento que se acaba de medir, y el prompt y el código estaban congelados para la evaluación. Que el coordinador decida si va en esta fase (seguido de otra corrida de los dos proveedores, para comparar en las mismas condiciones) o en una fase siguiente. Mientras tanto, con Gemini por defecto, esas preguntas terminan en "No pude completar la respuesta", y **el respaldo no entra**, porque no hay error de API.
2. **Acento en `search_similar_listings`** (fase 2): "Huracán" no coincide con "Huracan". Arreglarlo es normalizar acentos en `_tokens`. Fuera de lo aprobado; mismo razonamiento que el punto 1.
3. **NVIDIA declinó de más con la regla de "fuera de dominio"** (seguro de responsabilidad civil y velocidad máxima). Por la instrucción de no ajustar el prompt después de medir, queda como recomendación en `docs/EVALS.md`.
4. **Calidad del español:** las calificaciones de `docs/EVALS.md` son **propuestas mías**; falta que el usuario las confirme o las cambie (duda 2b). No entran en la regla de decisión.
5. **Gemini como proveedor por defecto** cambia el comportamiento de `ask.py` sin `--provider` para quien ya tenía `DEFAULT_PROVIDER=nvidia_nim` en su `.env`: ese `.env` sigue mandando. Lo dice el README.
