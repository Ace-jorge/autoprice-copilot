# Fase 4 explicada: un agente de verdad, con memoria, respaldo y evaluación

## Qué problema resuelve

Hasta la fase 3 el asistente era un ciclo `for` sencillo: pregunta → LLM → herramientas → LLM → respuesta. Funcionaba, pero tenía cuatro huecos:

1. **No recordaba nada.** Si preguntabas "¿cuánto vale un Jetta 2017?" y luego "¿y si fuera estándar?", la segunda pregunta llegaba sola y el LLM no sabía de qué auto hablabas.
2. **Si el proveedor fallaba, todo fallaba.** Un error 429 ("demasiadas peticiones") de la capa gratuita tumbaba la respuesta.
3. **El "no sé" dependía de que el LLM obedeciera.** En la fase 3, Nemotron contestó de memoria una pregunta técnica aunque el prompt le pedía no hacerlo.
4. **No había forma de comparar proveedores con datos.** "Gemini se ve mejor" no es un argumento; "acertó la herramienta en X % de 60 turnos" sí lo es.

Esta fase entrega:

1. **Un agente en LangGraph**: un grafo de estados con 4 nodos y 2 decisiones.
2. **Memoria por sesión**: LangGraph guarda la conversación de cada `session_id`.
3. **Reintentos y respaldo automático**: si NVIDIA falla, la misma llamada la responde Gemini (o al revés).
4. **Un "no sé" garantizado por el código** cuando los documentos no tienen la respuesta.
5. **Una evaluación**: 20 casos, 3 repeticiones, 8 métricas, y una regla escrita **antes** de medir para elegir el proveedor por defecto.

## Cómo funciona paso a paso

### 1. El grafo: nodos y aristas condicionales

Un **grafo de estados** es un diagrama de cajas (nodos) y flechas (aristas). Cada nodo hace una cosa y devuelve qué cambió del estado. Las **aristas condicionales** son funciones que miran el estado y deciden a qué nodo ir después.

```
START → call_llm ──→ run_tools ──→ call_llm ...
           │              └──→ answer_no_docs → END
           ├──→ give_up → END
           └──→ END
```

En el código (`src/autoprice_copilot/agent/graph.py`):

```python
graph = StateGraph(AgentState)
graph.add_node(CALL_LLM, call_llm)
graph.add_node(RUN_TOOLS, run_tools)
graph.add_node(ANSWER_NO_DOCS, answer_no_docs)
graph.add_node(GIVE_UP, give_up)
graph.add_edge(START, CALL_LLM)
graph.add_conditional_edges(CALL_LLM, route_after_llm, [RUN_TOOLS, GIVE_UP, END])
graph.add_conditional_edges(RUN_TOOLS, route_after_tools, [CALL_LLM, ANSWER_NO_DOCS])
```

- `call_llm` le pregunta al LLM (con reintentos y respaldo).
- `route_after_llm` decide: ¿pidió herramientas? → `run_tools`. ¿Ya van 3 rondas o la respuesta llegó vacía? → `give_up`. ¿Contestó? → fin.
- `run_tools` ejecuta las herramientas y guarda sus resultados.
- `route_after_tools` decide si vuelve al LLM o si responde "no sé" sin preguntarle (paso 3).

### 2. Memoria con un *checkpointer*

El grafo se compila con un `InMemorySaver`. Cada vez que un nodo termina, LangGraph guarda el estado bajo un `thread_id`, que para nosotros es el `session_id`:

```python
def ask(self, question: str, session_id: str) -> AgentAnswer:
    turn_start = {"messages": [HumanMessage(question)], "attempts": [], "status": "answered", ...}
    state = self._graph.invoke(turn_start, {"configurable": {"thread_id": session_id}})
```

El canal `messages` tiene un *reducer* (`add_messages`): en vez de reemplazar la lista, **le agrega** los mensajes nuevos. Por eso el segundo turno ve el primero. Los canales `attempts` y `status` **no** tienen *reducer*: se reinician al empezar cada turno.

Tres cuidados que no se ven a simple vista:

- **El prompt de sistema no se guarda en la memoria.** Se pone al principio en cada llamada al LLM. Si se guardara, se repetiría en cada turno.
- **Las citas son solo del turno actual.** Si no, la respuesta a "gracias" citaría los documentos de la pregunta anterior.
- **La memoria siempre queda "bien formada".** Los proveedores rechazan un historial donde el LLM pidió una herramienta y nadie le contestó. Si un turno termina a medias, `give_up` responde esas llamadas pendientes o quita el mensaje roto (`RemoveMessage`). Hay una prueba (`assert_memory_well_formed`) que lo verifica después de cada caso raro.

### 3. El "no sé" que decide el código

```python
def route_after_tools(state: AgentState) -> str:
    outputs = [m for m in current_turn(state["messages"]) if isinstance(m, ToolMessage)]
    if outputs and all(_is_docs_not_found(message) for message in outputs):
        return ANSWER_NO_DOCS
    return CALL_LLM
```

Si **todo** lo que se buscó en el turno fue `search_docs` y **nada** pasó el umbral, el grafo ni siquiera vuelve al LLM: responde un texto fijo ("No encontré información sobre eso en mis documentos, así que prefiero no adivinar."). Así, en ese caso, **inventar es imposible**. Si hubo otra herramienta (una pregunta mixta de precio y documentos), sí vuelve al LLM, porque hay una parte que sí tiene respuesta. Y si `search_docs` dio un **error** (por ejemplo, el índice no existe), tampoco se dice "no encontré": sería mentira, porque no se buscó.

### 4. Reintentos con espera y respaldo

`agent/resilience.py` prueba cada proveedor en orden:

```python
for provider, model in models:
    response = _invoke_with_retries(provider, model, messages, policy, sleep, attempts)
    if response is not None:
        return response, attempts
raise AllProvidersFailedError(attempts)
```

- Un **429** o un error 5xx se reintenta con **espera exponencial**: 2 s, luego 4 s (cada espera es el doble de la anterior, con tope).
- Un error **fatal** (llave inválida, modelo que no existe) no se reintenta: repetirlo daría lo mismo. Pasa directo al siguiente proveedor.
- **Cada intento queda registrado** (`ProviderAttempt`): proveedor, resultado, tipo de error, latencia y cuánto se esperó. Sin eso, la evaluación no podría reportar los 429 que el reintento "arregló".
- La espera (`sleep`) **se inyecta**: en las pruebas se pasa una función que solo anota los segundos, así se prueban las esperas sin esperar.

Para saber qué errores vale la pena reintentar, `providers/errors.py` los clasifica. Gemini lanza errores con tipo (`ModelRateLimitError`), pero NVIDIA lanza un `Exception` genérico con el texto `"[429] Too Many Requests"`, así que también se lee ese código del mensaje.

### 5. La evaluación

`evals/preguntas.yaml` tiene 20 casos. Cada uno dice qué herramientas son correctas, si debe citar, si debe decir "no sé" y si no debe convertir moneda. Por ejemplo, una de las preguntas que escribió el usuario:

```yaml
- id: moneda-huracan-pesos
  category: moneda
  author: user
  question: "Quiero comprar un Lamborghini Huracán 2022 automático con 15,000 km, ¿cuánto cuesta en pesos mexicanos?"
  accepted_tools: [[estimate_price]]
  must_say_dont_know: false
  forbid_currency_conversion: true
```

`scripts/run_evals.py` corre cada caso 3 veces con cada proveedor **por separado** (sin respaldo, para no mezclar respuestas), guarda cada resultado en `evals/results/*.jsonl` en cuanto termina (si se corta, al volver a correrlo sigue donde se quedó) y genera las tablas de `docs/EVALS.md`. La lógica de las métricas vive en `src/autoprice_copilot/evals/` y tiene pruebas automáticas, porque si el cálculo estuviera mal, la decisión de proveedor estaría mal.

### 6. Lo que pasó en vivo

- **Memoria:** en una conversación de 3 turnos ("¿cuánto vale un Mazda 3 2018 automático con 70,000 km?" → "¿y si fuera manual?" → "¿y qué le reviso?"), los dos proveedores reutilizaron marca, año y kilometraje del primer turno.
- **Respaldo:** con un modelo de NVIDIA que no existe, NVIDIA respondió `404`. El agente lo clasificó como fatal (sin reintentar ni esperar) y Gemini contestó en el mismo turno. La respuesta trae la lista de intentos.
- **Errores que el agente le devuelve al LLM:** Gemini pidió una vez una herramienta llamada `" estimate_price"` (con un espacio). El agente le respondió `unknown_tool` con los nombres válidos y Gemini se corrigió solo.
- **La evaluación encontró dos bugs.** En la primera corrida, Gemini pidió 13 veces `" estimate_price"` (con espacio) y se quedaba atorado: el agente no ejecutaba la herramienta. Y la búsqueda de anuncios partía "Huracán" en `hurac` + `n`, así que no encontraba nada. Los dos se arreglaron con pruebas de regresión y **la evaluación se repitió completa, con el mismo prompt y en las mismas condiciones**. La corrida 1 quedó archivada en `evals/results/run-1/` como evidencia.
- **Por qué arreglar sí y ajustar el prompt no:** cambiar el prompt mirando las respuestas del examen es hacer trampa (sobreajuste). Arreglar un bug genérico que el examen descubrió es para lo que sirve evaluar, siempre que se vuelva a medir a los dos.
- **Corrida 2 (60 turnos por proveedor):** Gemini acertó la herramienta en 98 % de los turnos y NVIDIA en 83 %. Los dos citaron cuando correspondía (100 % y 80 %), y NVIDIA fue más rápido en la mediana (3.6 s contra 5.9 s). Las 6 veces que Gemini volvió a mandar el nombre con espacio, la herramienta se ejecutó. Con la regla escrita antes de medir, **Gemini quedó por defecto (97.5 % de calidad contra 89.2 %) y NVIDIA de respaldo**. El detalle está en `docs/EVALS.md`.
- **Lo que no dicen los promedios:** NVIDIA **inventó** año y kilometraje cuando el usuario dijo "el más nuevo" (2024 y 10 km), en las 3 repeticiones. También rechazó como "fuera de tema" preguntas que sí eran de autos (el seguro, la velocidad máxima). Eso es del prompt, y queda como recomendación para una fase siguiente, con su propia corrida.

## Por qué se eligió así

- **Nodos propios en vez del agente prediseñado de LangGraph** (`create_react_agent`): el prediseñado es una línea, pero esconde justo lo que había que poder explicar y probar: el "no sé" desde el código, el límite de rondas y el registro de intentos.
- **Nodo de herramientas propio en vez de `ToolNode`**: `ToolNode` convierte cualquier excepción en texto para el LLM y usa su propio formato de error. El nuestro devuelve siempre el mismo `ToolError` en JSON que el LLM ya conoce.
- **Ciclo de reintentos propio en vez de `with_retry()` / `with_fallbacks()`**: esos dos son más cortos, pero esconden los intentos (y la evaluación tiene que contarlos) y esperan de verdad en las pruebas.
- **Memoria en RAM (`InMemorySaver`) en vez de una base de datos**: todavía no hay API ni usuarios (llegan en la fase 7). Cambiarlo es pasar otro *checkpointer*.
- **Heurísticas de texto + revisión manual en vez de un LLM como juez**: el juez gastaría la misma cuota gratuita que se está midiendo, sería uno de los dos competidores (sesgo) y no da siempre el mismo resultado.
- **El prompt se congela antes de medir y la regla de decisión se escribe antes de ver los datos**: si no, es muy fácil acomodar el resultado a lo que uno quería.

## Arquitectura y principios en esta fase

| Principio | Dónde está | Por qué |
|---|---|---|
| **Inversión de dependencias (D)** | `CopilotAgent` recibe los modelos, las tools y la política de reintentos; `wiring.build_agent` los arma | Las pruebas usan modelos falsos sin tocar el agente; las evals arman un agente por proveedor con la misma clase |
| **Abierto/cerrado (O)** | `invoke_with_fallback` recorre una lista de `(nombre, modelo)` | Agregar un tercer proveedor de respaldo (fase 6) no cambia el agente |
| **Responsabilidad única (S)** | `graph.py` decide, `resilience.py` reintenta, `copilot.py` arma la respuesta, `providers/errors.py` clasifica errores, `evals/` mide | Cada archivo se prueba solo |
| **DRY** | Los textos fijos para el usuario y el prompt viven en `agent/prompts.py`; la validez de argumentos reutiliza el `ToolError` de las tools | Si cambia un texto o una regla, cambia en un solo lugar |
| **KISS** | Respaldo por llamada, no por turno; memoria en RAM | Lo más simple que funciona hoy; lo complejo se agrega cuando haga falta |
| **YAGNI** | Sin base de datos de memoria, sin `--retry-failed`, sin *circuit breaker* | Nada "por si acaso" |
| **Errores explícitos** | Un único `except Exception` en `resilience.py`, que clasifica, registra con *traceback* y actúa | NVIDIA lanza `Exception` genérico; en ningún otro lugar se atrapa todo |
| **Reglas de dependencia verificadas** | 4 contratos nuevos de `import-linter`: `langgraph` solo en `agent/`, `yaml` solo en `evals/cases.py`, `evals/` como capa de entrada y nadie importa `evals/` | Se rompieron a propósito para comprobar que detectan el error |

**Excepciones a la arquitectura de la spec, declaradas en el plan:** el paquete `src/autoprice_copilot/evals/` no estaba en el árbol de la spec (se agregó para poder probar las métricas en CI), y `tools/models.py` tiene un código de error que crea el agente (`tool_round_limit`), para que todos los errores que ve el LLM tengan un solo formato.

## Preguntas de entrevista

**1. ¿Por qué usaste LangGraph y no un ciclo `for` o el agente prediseñado?**
Un ciclo `for` funcionaba, pero cada caso nuevo (responder "no sé" desde el código, cortar por límite de rondas, dejar la memoria bien formada) agregaba `if` anidados. En LangGraph cada caso es un nodo o una arista, se ve en un diagrama y se prueba solo. No usé el agente prediseñado (`create_react_agent`) porque esconde justo esas decisiones, y en este proyecto son lo importante.

**2. ¿Cómo funciona la memoria y qué riesgos tiene?**
LangGraph guarda el estado después de cada nodo con un *checkpointer*, bajo un `thread_id` que es el `session_id`. El canal de mensajes tiene un *reducer* que agrega en vez de reemplazar, así que el turno 2 ve el turno 1. Riesgos: hoy está en RAM, así que se pierde al reiniciar (aceptable sin API ni usuarios); el historial crece sin límite; y si un turno queda a medias, el historial puede quedar inválido para el proveedor. Este último lo resuelve el nodo `give_up`, con una prueba que verifica la invariante después de cada caso raro.

**3. ¿Cómo garantizas que el asistente no invente cuando no sabe?**
En dos niveles. El código garantiza un caso: si todo lo que se buscó en el turno fue en los documentos y nada pasó el umbral de similitud, el grafo no vuelve al LLM y responde un texto fijo. En ese caso inventar es imposible, y hay una prueba que lo demuestra. Lo que el código no puede garantizar es que el LLM busque. Por eso se **mide**: en la evaluación, ningún caso sin cobertura recibió una cifra inventada, pero NVIDIA sí inventó año y kilometraje en una pregunta de precio. Eso lo encontré gracias a la evaluación, no a las pruebas.

**4. ¿Cómo comparaste los dos proveedores de forma justa?**
Mismas preguntas, mismo prompt (con su versión registrada), temperatura configurada en 0, 3 repeticiones, la misma pausa entre turnos y cada proveedor solo, sin respaldo. Las preguntas son nuevas, no las que usé para calibrar ni para ajustar el prompt, y 5 las escribió otra persona. Escribí la regla de decisión **antes** de ver los datos y congelé el prompt. Las heurísticas de texto se revisaron a mano, y cada corrección quedó documentada con su motivo. Y dije lo que no era igual: Gemini Flash-Lite ignora la temperatura. Cuando la primera corrida encontró dos bugs de código, los arreglé y **repetí la evaluación completa para los dos proveedores**, sin tocar el prompt, en vez de corregir solo los números del que salía perjudicado.

**5. ¿Por qué escribiste tu propio ciclo de reintentos en vez de usar `with_retry()` y `with_fallbacks()` de LangChain?**
Porque la evaluación tenía que contar cada error 429, incluso los que un reintento resolvió, y esas funciones los esconden. También porque las pruebas no deben esperar de verdad: mi ciclo recibe la función `sleep` como parámetro y en las pruebas paso una que solo anota los segundos. Y porque NVIDIA lanza un `Exception` genérico, así que hay que clasificar el error leyendo el código HTTP del mensaje. Son unas 30 líneas y cada intento queda registrado.
