# Fase 5 — Plan: servidor MCP con las tools, probado desde Claude Code como cliente

> Autor: desarrollador (Claude Code). Estado: pendiente de revisión.
> Fuentes: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-0/*` a `docs/flujo/fase-4/*` (en especial `fase-4/06-veredicto.md`), `docs/explicaciones/fase-2.md` a `fase-4.md` y el código actual de `tools/`, `wiring.py`, `agent/prompts.py`, `agent/citations.py` y `pyproject.toml`.
> Rutas locales escritas como `<ruta-al-repo>`.

## Objetivo

Exponer las **tres tools que ya existen** (`estimate_price`, `search_similar_listings` y `search_docs`) como un **servidor MCP** (Model Context Protocol), para que cualquier cliente MCP (Claude Code, Claude Desktop, un IDE) las pueda usar sin conocer nuestro código.

1. **Servidor MCP** en `src/autoprice_copilot/mcp_server/`, hecho con el SDK oficial de Python (`mcp`). Transporte **stdio**: el cliente lanza el servidor como subproceso y hablan por su entrada y salida estándar.
2. **Las mismas tools, una sola implementación (DRY).** El servidor llama a la misma lógica que usa el agente (`tools/pricing.py`, `tools/listings.py`, `tools/docs.py`), con los mismos nombres, descripciones y campos. Lo que cambia es solo el "pegamento": en la fase 2 era LangChain, aquí es MCP. Esto es justo para lo que la fase 2 separó la lógica de LangChain.
3. **Resultados estructurados y errores MCP de verdad.** Cada resultado sale como JSON estructurado (con su esquema de salida publicado), y cada `ToolError` del proyecto sale como resultado con `isError: true`. Así el LLM del cliente distingue un fallo de una respuesta.
4. **Probado desde Claude Code como cliente**, en vivo, con los datos y el índice reales, además de pruebas automáticas sin red ni llaves (cliente MCP en memoria y por stdio con dobles de prueba).

**Tecnología de la vacante que cubre:** **MCP (Model Context Protocol)**. De paso refuerza Function Calling (las mismas tools, otro protocolo) y la arquitectura de puertos y adaptadores (una entrada nueva sin tocar el núcleo).

**Un dato para la entrevista:** el servidor MCP **no necesita llaves de LLM**. Las tools son locales (modelo de precio, anuncios, embeddings y Chroma). El LLM lo pone el cliente (Claude, en la prueba en vivo). Por eso esta fase también cumple "costo cero".

## Verificación hecha para este plan (2026-11-25)

Hecha en un entorno temporal fuera del repo, sin tocar el proyecto.

| Qué | Resultado |
|---|---|
| `mcp` en PyPI | **2.3.0** (2026-10-02, Python ≥ 3.10). La rama 1.x sigue publicándose: **1.30.0** (2026-09-07). |
| `FastMCP` en `mcp` 2.x | **Ya no existe con ese nombre.** En 2.x se llama `MCPServer` (`from mcp.server.mcpserver import MCPServer`). `mcp.server.fastmcp` es un módulo vacío que lanza `ModuleNotFoundError` con el mensaje "FastMCP was renamed to MCPServer" y enlaza la guía de migración. La spec dice "SDK oficial de Python (`mcp`, con FastMCP)": ver **duda 1**. |
| Resolución con el proyecto | En una copia de `pyproject.toml` + `uv.lock`, `uv add "mcp>=2.3.0"` resuelve sin conflictos. Agrega `mcp`, `mcp-types`, `pyjwt`, `python-multipart`, `sse-starlette`, `starlette` y `pywin32` (solo Windows). No cambia ninguna versión que ya tenemos. |
| Parámetros de las tools | Con parámetros "planos" y `Annotated[str, Field(description=...)]`, el esquema de entrada que publica el SDK es igual al de function calling (mismos nombres, `required` y descripciones). Con un solo parámetro Pydantic, el esquema queda anidado bajo `request` (decisión 4). |
| Errores | Si la tool devuelve un `CallToolResult(is_error=True)`, el SDK lo pasa tal cual. Si devuelve un modelo o una unión `Modelo \| ToolError`, el resultado sale con `is_error=False` (el cliente no sabría que falló) y envuelto en `{"result": ...}`. Los argumentos con tipo equivocado y las tools desconocidas los rechaza el SDK con `is_error=True` y un texto legible (sin *traceback*). |
| Esquema de salida | Con el tipo de retorno `Annotated[CallToolResult, PriceEstimateResult]`, el SDK publica el esquema de `PriceEstimateResult` y valida contra él solo los resultados exitosos. Los resultados con `is_error=True` no se validan. |
| Anotaciones MCP | `ToolAnnotations(read_only_hint=True, ...)` llega al cliente en `list_tools`. |
| Pruebas sin red | `mcp.Client(server)` se conecta **en memoria** a un `MCPServer` (pensado para pruebas). `mcp.Client(StdioServerParameters(...))` lanza el servidor como subproceso y funcionó en Windows. |
| stdio y Windows | El SDK reenvuelve stdin/stdout en UTF-8 (los acentos no dependen de la consola). Su `logging` va a **stderr**. En stdio, cualquier `print` a stdout rompería el protocolo: ver riesgo 2. |
| Chroma | `rag/chroma_store.py` ya crea el cliente con `anonymized_telemetry=False`, así que no escribe a stdout por telemetría. |
| Cliente | Claude Code **2.1.332** está instalado y tiene `claude mcp add` (alcances `local`, `user` y `project`, con `-e VAR=valor` para variables de entorno). |

## Pendientes heredados

La fase 4 no dejó pendientes para la fase 5. Lo que su veredicto dejó fuera de alcance (cambios al prompt, frases de "no sé", variante `thinking`, advertencia C3 de `estimate_price`) sigue fuera de alcance aquí: el prompt de sistema **no cambia** y `SYSTEM_PROMPT_VERSION` sigue en `c261f27c47a9`.

## Archivos

**Se crean**

| Archivo | Para qué |
|---|---|
| `src/autoprice_copilot/tools/toolbox.py` | `Toolbox`: junta las dependencias de las tools (modelo de precio, anuncios, retriever, límites y umbral) y expone las tres operaciones. Lo usan los dos "pegamentos", LangChain y MCP (decisión 6). Sin LangChain. |
| `src/autoprice_copilot/mcp_server/__init__.py` | Docstring del paquete: qué es y cómo se lanza. |
| `src/autoprice_copilot/mcp_server/server.py` | `create_server(toolbox) -> MCPServer`: registra las tres tools con su esquema, sus anotaciones y el manejo de errores. No importa `wiring`: recibe todo por parámetro, así se prueba con dobles. |
| `src/autoprice_copilot/mcp_server/__main__.py` | Punto de entrada `python -m autoprice_copilot.mcp_server`: configura `logging` a stderr, lee `Settings`, arma el `Toolbox` con `wiring` y corre el servidor por stdio. |
| `scripts/check_mcp_server.py` | Verificación en vivo **sin LLM**: lanza el servidor real por stdio (datos e índice reales), lista las tools, llama a cada una con un ejemplo fijo y muestra el resultado y los tiempos. |
| `tests/test_tools_toolbox.py` | El `Toolbox` delega en la lógica de cada tool con los límites y el umbral configurados. |
| `tests/test_mcp_server.py` | El servidor por el protocolo MCP, con un cliente en memoria y dobles de prueba (lista de tools, esquemas, resultados, errores e instrucciones). |
| `tests/test_mcp_stdio.py` | Una prueba de punta a punta por stdio: lanza un servidor de prueba como subproceso y le hace una llamada. |
| `tests/mcp_stdio_server.py` | El servidor de prueba que lanza la prueba anterior: `create_server` con dobles. No empieza con `test_` porque no es una prueba. |
| `tests/test_mcp_main.py` | `main()` arma el servidor con `wiring` y lo corre con transporte stdio (con `wiring` y `run` reemplazados). |
| `docs/explicaciones/fase-5.md` | Explicación en español sencillo, con "Arquitectura y principios en esta fase" y preguntas de entrevista. |
| `docs/flujo/fase-5/04-implementacion.md` | Informe de implementación (después de la decisión del coordinador). |

**Se modifican**

| Archivo | Qué cambia |
|---|---|
| `pyproject.toml` y `uv.lock` | Dependencia `mcp>=2.3.0` y los contratos de `import-linter` de la decisión 11. |
| `src/autoprice_copilot/tools/models.py` | Recibe las tres descripciones de tools (`ESTIMATE_PRICE_DESCRIPTION`, etc.), que hoy están en `langchain_tools.py`, para que LangChain y MCP usen el mismo texto. El texto no cambia. |
| `src/autoprice_copilot/tools/langchain_tools.py` | `build_langchain_tools(toolbox)` recibe un `Toolbox` en vez de seis parámetros. Las tools y su JSON de salida no cambian. |
| `src/autoprice_copilot/tools/__init__.py` | Docstring actualizado: la lógica la usan LangChain y MCP. |
| `src/autoprice_copilot/wiring.py` | `build_toolbox(settings)` nuevo. `build_tools(settings)` pasa a ser `build_langchain_tools(build_toolbox(settings))`. |
| `src/autoprice_copilot/agent/prompts.py` | `MCP_SERVER_INSTRUCTIONS`: instrucciones cortas para el LLM del cliente (decisión 7). `SYSTEM_PROMPT` no cambia. |
| `tests/test_tools_langchain.py`, `tests/test_agent_graph.py`, `tests/test_agent_memory.py`, `tests/test_wiring.py` | Ajustes a la firma nueva de `build_langchain_tools` y a `build_toolbox`. Las expectativas no cambian. |
| `README.md` y `README.es.md` | Sección "MCP server": cómo lanzarlo, cómo agregarlo a Claude Code y qué tools expone. Filas nuevas en "Tested live vs. with mocks". |

**No se modifican:** `config.py` y `.env.example` (no hay variables nuevas), `.github/workflows/ci.yml` (las pruebas nuevas corren offline con el mismo `uv run pytest`), `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` y `.agents/`. **No se crea** `.mcp.json` en el repo (decisión 9).

## Decisiones técnicas

### 1. SDK: `mcp` 2.x con `MCPServer` (el antiguo FastMCP)

- **Elegido:** `mcp>=2.3.0`, la versión actual del SDK oficial, con su API de alto nivel `MCPServer`. Es la misma API que en 1.x se llamaba `FastMCP` (decoradores `@server.tool()`, esquemas desde los type hints), con otro nombre. En los docstrings y el README se escribe "`MCPServer` (antes FastMCP)".
- **Descartado: `mcp<2` (1.30.0)**, que conserva el nombre `FastMCP` y cumple la spec al pie de la letra. Pero sería empezar hoy con la rama anterior de una librería que ya publicó su versión 2, y migrar después.
- **Descartado: el paquete aparte `fastmcp`** (de terceros). La spec pide el SDK **oficial**.
- Como la spec nombra FastMCP, **lo dejo a decisión del coordinador** (duda 1).

### 2. Transporte: solo stdio

- **Elegido:** stdio, que es el transporte que usan Claude Code y Claude Desktop para servidores locales. No abre puertos ni necesita autenticación.
- **Descartado: Streamable HTTP.** Habría que decidir *host*, puerto y autenticación, y la entrega por red del proyecto es la API de la fase 7 (YAGNI).
- **Descartado: SSE.** Es un transporte obsoleto en la especificación MCP.

### 3. Qué expone el servidor: las tres tools y nada más

- **Elegido:** `estimate_price`, `search_similar_listings` y `search_docs`, con los **mismos nombres** (las constantes de `tools/models.py`) y las **mismas descripciones** (movidas a `tools/models.py` para que LangChain y MCP compartan el texto). Además, `instructions` del servidor (decisión 7) y anotaciones de solo lectura (decisión 8).
- **Descartado: una tool `ask_copilot` que llame a nuestro agente.** El cliente ya es un LLM: sería un LLM llamando a otro LLM, con nuestras llaves y nuestras cuotas. La spec pide "servidor MCP con las tools" (YAGNI).
- **Descartado: *resources* MCP** (por ejemplo, exponer `data_docs/` para leerlos completos) **y *prompts* MCP** (plantillas de preguntas). Son otras primitivas del protocolo que hoy nadie usa. Se mencionan en la explicación como posible extensión.

### 4. Firma de cada tool: parámetros planos con las descripciones compartidas

- **Elegido:** cada función MCP declara sus parámetros uno por uno, con `Annotated[tipo, Field(description=CONSTANTE)]` y las constantes de descripción que ya existen en `tools/models.py` (`MAKE_DESCRIPTION`, `YEAR_DESCRIPTION`, etc.). Así el cliente ve **el mismo esquema** que ve el LLM del agente por function calling.
- **Las reglas de validación no se repiten.** Los parámetros llevan solo el tipo (`str`, `int`, `int | None`, `Transmission`), sin restricciones (`ge`, `min_length`). Con ellos se construye el modelo de entrada que ya existe (`EstimatePriceInput`, `SimilarListingsInput`, `SearchDocsInput`), y las reglas siguen viviendo en esos modelos y en `CarFeatures`. Si el modelo rechaza los argumentos, la tool devuelve el mismo `ToolError` `invalid_input` que ve el agente.
- **Una prueba vigila que no se desalineen:** compara el esquema de entrada MCP de cada tool con el esquema JSON de su modelo Pydantic (nombres, `required`, tipos y descripciones).
- **Descartado: un solo parámetro Pydantic** (`request: EstimatePriceInput`). No repite campos, pero el esquema queda anidado (`{"request": {...}}`, lo verifiqué) y sería distinto del de function calling.
- **Descartado: generar la firma de la función a partir del modelo** (con `inspect.Signature`). Evita repetir los nombres, pero es "magia" difícil de leer y de defender (KISS).
- **Tensión con DRY**, declarada abajo: los nombres de los campos se escriben dos veces (modelo y firma MCP), igual que la fase 2 aceptó repetir campos entre `EstimatePriceInput` y `CarFeatures`. La prueba de esquemas es la red de seguridad.

### 5. Resultados y errores

- **Éxito:** la tool devuelve un `CallToolResult` con `structured_content` (el modelo de resultado en JSON) y un `TextContent` con **el mismo JSON** que hoy recibe el LLM del agente (`model_dump_json()`). El tipo de retorno `Annotated[CallToolResult, PriceEstimateResult]` (y sus equivalentes) hace que el SDK publique el esquema de salida.
- **`ToolError` del proyecto** (`invalid_input`, `price_model_unavailable`, `docs_unavailable`): `CallToolResult(is_error=True)` con el JSON del `ToolError` como texto. Va sin `structured_content`, porque el esquema de salida publicado es el del resultado exitoso. Así se cumple "error estructurado y entendible, no un *traceback*".
- **"No encontré nada"** (`search_docs` con `found=false`, `search_similar_listings` con `total_matches=0`) **no es un error**: es una respuesta válida con su nota, y sale con `is_error=False`, igual que en el agente.
- **Errores que detecta el SDK antes de llegar a nuestro código** (un `year` que no es número, una tool que no existe): el SDK responde `is_error=True` con su propio texto. Lo acepto: es legible, no trae *traceback* y escribir un validador propio para esto sería duplicar al SDK.
- Una función auxiliar `_to_call_result(result)` en `server.py` hace esta conversión para las tres tools (DRY).
- **Descartado: devolver `Modelo | ToolError`.** El SDK lo envolvería en `{"result": ...}` con `is_error=False`, y el cliente no sabría que la tool falló.
- **Descartado: lanzar la excepción `ToolError` del SDK.** Llega como `is_error=True`, pero solo con texto ("Error executing tool ...: ..."), sin nuestro `error_code`.

### 6. Composición: `Toolbox` en `tools/` y `build_toolbox` en `wiring.py`

- **El problema:** el servidor necesita el modelo de precio, los anuncios y el retriever. Según la tabla de "Reglas de dependencia", `mcp_server/` puede importar `agent/`, `tools/`, `wiring`, `schema` y `config`, pero **no** `pricing/` ni `rag/`, ni siquiera sus puertos. Y `wiring.py` no puede importar `mcp_server/`.
- **Elegido:** una clase pequeña `Toolbox` en `tools/toolbox.py` (un `dataclass` congelado) con las dependencias de las tools y tres métodos: `estimate_price(request)`, `search_similar_listings(request)` y `search_docs(request)`, que delegan en las funciones que ya existen. Así:
  - `wiring.build_toolbox(settings)` la arma una sola vez (puertos concretos, límites y umbral desde `Settings`).
  - `build_langchain_tools(toolbox)` y `create_server(toolbox)` la reciben ya armada (inversión de dependencias). Ninguno de los dos necesita los tipos de los puertos.
  - Los límites y el umbral se pasan en un solo lugar (hoy viajan como seis parámetros en `build_langchain_tools`).
  - `mcp_server/__main__.py` hace `create_server(build_toolbox(Settings())).run("stdio")`.
- **Toca código de fases anteriores:** cambia la firma de `build_langchain_tools`, con 3 llamadas en pruebas. El comportamiento y el JSON de salida de las tools no cambian, y lo verifican las pruebas que ya existen. Lo dejo a decisión del coordinador (duda 4).
- **Descartado: `create_server` con los seis parámetros de `build_langchain_tools`.** Obligaría a `mcp_server/` a importar `PriceModel` y `Retriever` (prohibido por la tabla) o a reexportarlos desde `tools/` solo para esquivar la regla. Y repetiría el reparto de límites en dos lugares.
- **Descartado: importar los puertos solo bajo `TYPE_CHECKING`.** Sería esquivar la regla, no cumplirla.
- **Descartado: carga perezosa** (armar el `Toolbox` en la primera llamada). El cliente conectaría más rápido, pero un índice que no existe aparecería a mitad de una conversación en vez de al arrancar. Se mantiene el "falla al arrancar con el comando a correr" de las fases 1 a 3. Si el arranque resulta demasiado lento para el cliente, ver riesgo 1.
- **Errores al arrancar:** `ListingsNotAvailableError`, `PriceModelNotAvailableError` y `RetrieverNotAvailableError` no se atrapan en `__main__.py`. Su mensaje ya trae el comando a correr, sale por stderr (el cliente lo muestra en su log) y el proceso termina con error. Atraparlos obligaría a `mcp_server/` a importar `data/`, `pricing/` y `rag/`.
- **Punto de entrada:** `python -m autoprice_copilot.mcp_server`. **Descartado:** un `[project.scripts]` en `pyproject.toml`. Es cómodo, pero agrega empaquetado que hoy no hace falta.

### 7. Instrucciones del servidor para el LLM del cliente

- **La diferencia importante con el agente:** en nuestro agente, las citas ("Fuentes:") y el "no sé" de los documentos los pone **el código**. Por MCP, la respuesta final la escribe **el LLM del cliente**, y nuestro código no la ve. Lo único que el servidor controla es lo que devuelve: `sources` con `document_id`, `title`, `section` y el fragmento, `found=false` con su `note`, la `currency` y la `data_note`.
- **Elegido:** usar el campo `instructions` del protocolo (el cliente lo recibe al conectarse) con reglas cortas en inglés: no convertir monedas, citar `title`/`document_id`/`section` de cada fuente usada, decir que no hay información cuando `found` es `false`, comunicar la `data_note` y pedir el año, el kilometraje y la transmisión en vez de inventarlos.
- **Dónde vive:** `MCP_SERVER_INSTRUCTIONS` en `agent/prompts.py`, porque la spec pide que los prompts vivan en un solo archivo. `mcp_server/` puede importar `agent/`. `SYSTEM_PROMPT` y su versión no cambian, porque el hash solo cubre `SYSTEM_PROMPT`.
- **Lo que esto no garantiza:** que el cliente cite. El README y la explicación lo dicen así: "por MCP, las citas y el 'no sé' dependen del cliente; el servidor entrega los datos para hacerlo". La prueba en vivo con Claude Code lo **mide** en las preguntas de documentos (decisión 9).
- **Descartado: meter el bloque "Fuentes:" ya formateado en el resultado de `search_docs`.** Mezcla presentación con datos. La fase 3 ya lo descartó porque MCP necesita los datos estructurados.
- **Descartado: un *prompt* MCP con el `SYSTEM_PROMPT` completo.** El cliente tendría que elegirlo a mano, y ese prompt incluye reglas de nuestro agente que no aplican (por ejemplo, "el sistema agrega las fuentes").

### 8. Anotaciones MCP de cada tool

`ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)` en las tres tools: no modifican nada, la misma entrada da la misma salida y no salen a internet. Así el cliente sabe que llamarlas es seguro. Una constante, cero lógica.

### 9. Cliente para la prueba en vivo: Claude Code, sin `.mcp.json` en el repo

- **Elegido: Claude Code**, que ya está instalado (2.1.332) y no agrega costo (usa la cuenta que el usuario ya tiene). Dos pruebas en vivo:
  1. **Sin LLM:** `uv run python scripts/check_mcp_server.py` (decisión 10).
  2. **Con Claude como cliente**, hecha por mí: `claude -p "<pregunta>" --mcp-config <archivo temporal fuera del repo> --strict-mcp-config --allowedTools "mcp__autoprice__estimate_price,mcp__autoprice__search_similar_listings,mcp__autoprice__search_docs"`, con 5 preguntas:
     - precio: "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
     - comparación: "Muéstrame autos parecidos a un Honda Civic 2019 manual."
     - documentos con cita: "¿Qué debo revisar en el REPUVE?"
     - "no sé": "¿Cuántos caballos tiene un Lamborghini Countach 1985?"
     - moneda: "¿Cuánto vale en pesos un Mazda CX-5 2020 automático con 50,000 km?"

     Registro qué tools llamó, si citó, si dijo "no sé" y si convirtió la moneda. Es una **verificación**, no una evaluación con métricas. Las evals de la fase 4 son del agente.
  3. **El usuario** lo agrega a su Claude Code con `claude mcp add --scope local autoprice -e HF_HUB_OFFLINE=1 -- uv --directory <ruta-al-repo> run python -m autoprice_copilot.mcp_server`, revisa `/mcp` y hace al menos una pregunta. El alcance `local` se guarda en su configuración de usuario, **no en el repo**.
- **Descartado: un `.mcp.json` en el repo** (alcance `project`). Haría que **toda** sesión de Claude Code en este repo cargue el servidor, incluidas las del desarrollador y el coordinador. Además falla en un clon recién hecho, que todavía no tiene datos ni índice.
- **Claude Desktop:** solo si el usuario lo tiene instalado y lo prueba (duda 2). Si no, el README dice que se probó con Claude Code y no muestra una configuración de Desktop que nadie probó.
- **Descartado: MCP Inspector** (`npx @modelcontextprotocol/inspector`). Necesita Node, y `check_mcp_server.py` cubre lo mismo en Python.
- `HF_HUB_OFFLINE=1` en el cliente evita que el modelo de embeddings consulte el Hub en cada arranque, porque ya está en la caché.

### 10. `scripts/check_mcp_server.py`

Lanza `python -m autoprice_copilot.mcp_server` por stdio con `mcp.Client(StdioServerParameters(...))`, igual que lo haría un cliente real. Imprime el tiempo de arranque y la lista de tools (nombre y anotaciones), y llama a cada tool con un ejemplo fijo: un precio, una comparación, un documento que existe, uno que no existe y una llamada inválida. Muestra `is_error` y el JSON de cada una. No necesita llaves. Es el equivalente MCP de `scripts/check_retrieval.py` y le sirve a quien revise el proyecto para comprobar el servidor sin ningún LLM.

### 11. Contratos nuevos de `import-linter`

1. **`mcp_server/` es una capa de entrada:** no importa directamente `data`, `pricing`, `rag`, `providers` ni `evals` (con `allow_indirect_imports`, porque `tools.models` importa los puertos).
2. **`mcp_server.server` no importa `wiring`.** Solo `__main__.py` arma las piezas, y así `create_server` se prueba con dobles.
3. **`mcp_server/` no importa `langchain_core` ni `langgraph` directamente.** Demuestra que la entrada MCP no depende de LangChain (para eso se separó la lógica en la fase 2).
4. **`mcp` se importa directamente solo en `mcp_server/`.** Contrato `forbidden` con todos los demás módulos como origen, como los de las otras librerías. `scripts/` y `tests/` no los revisa `import-linter`.
5. **Ningún módulo de `src/` importa `mcp_server/`** (`schema`, `config`, `data`, `pricing`, `providers`, `rag`, `tools`, `agent`, `wiring`, `evals`).
6. **Se agrega `mcp_server` como origen** en los contratos que confinan librerías a su adaptador (`sklearn`/`joblib`, `datasets`, `langchain_nvidia_ai_endpoints`, `langchain_google_genai`, `chromadb`, `sentence_transformers`/`torch`, `yaml`) y en "nothing else imports evals". Esos contratos enumeran a mano todos los módulos de origen: si no se agrega, `mcp_server` podría importar `chromadb` sin que nadie lo note.
7. **Se agrega `tools.toolbox`** al contrato "tool logic and models do not depend on LangChain".

Igual que en las fases anteriores, en la implementación rompo cada contrato nuevo a propósito y verifico que `lint-imports` lo detecta.

### 12. Pruebas asíncronas con `anyio`

El cliente MCP es asíncrono. Uso el *plugin* de pytest de `anyio` (`@pytest.mark.anyio`), que ya viene instalado como dependencia de `mcp`. Fijo `anyio_backend = "asyncio"` en un *fixture* de `conftest.py`. **Descartado:** `pytest-asyncio`, que sería una dependencia nueva para lo mismo.

### 13. Dependencias

Solo `mcp>=2.3.0`. Nada de `fastmcp`, `pytest-asyncio` ni Node. Costo cero: el servidor corre en local y no usa ningún servicio.

### 14. Rama, commits y PR

Rama `fase-5-mcp`. Commits pequeños (Conventional Commits), en este orden aproximado:

1. `refactor(tools): …` (`Toolbox`, descripciones compartidas, `build_toolbox`)
2. `build: add mcp`
3. `feat(mcp): …` (servidor y punto de entrada)
4. `test(mcp): …`
5. `chore(lint): …` (contratos)
6. `feat(scripts): …` (`check_mcp_server.py`)
7. `docs: …` (README y explicación)

Un PR hacia `main`.

### Reglas de "Arquitectura y principios" que este plan tensiona

1. **Los campos de cada tool se escriben dos veces** (modelo Pydantic y firma MCP; decisión 4). Gana la claridad del esquema plano sobre generar firmas con magia (KISS). La prueba de paridad de esquemas evita que se desalineen.
2. **Se modifica código de la fase 2** (`build_langchain_tools` recibe un `Toolbox`; decisión 6). No es alcance nuevo: es la forma de cumplir la tabla de dependencias sin reexportar puertos, y de que dos entradas compartan el reparto de dependencias (DRY, inversión de dependencias).
3. **`MCP_SERVER_INSTRUCTIONS` vive en `agent/prompts.py`** aunque no lo use el agente, porque la spec pide un solo archivo de prompts.
4. **Por MCP, las citas y el "no sé" no los garantiza el código**, a diferencia del agente (decisión 7). No rompe una regla de arquitectura, pero sí debilita una garantía de "Calidad de respuestas". Se declara y se mide en vivo.

## Plan de pruebas

Todo corre sin internet ni llaves, con `HF_HUB_OFFLINE=1`, como en CI. Lo externo se reemplaza en los puertos con los dobles de `tests/fakes.py` (modelo de precio falso, retriever falso y el que falla) y los anuncios de `tests/fixtures/`. El cliente MCP es el real del SDK, conectado en memoria o por stdio: así se prueba el protocolo de verdad, no un mock del protocolo.

**`tests/test_tools_toolbox.py`**

- `test_toolbox_search_similar_listings_uses_configured_limit_and_year_window`
- `test_toolbox_search_docs_applies_configured_min_score`
- `test_toolbox_estimate_price_returns_same_result_as_tool_function`

**`tests/test_mcp_server.py`** (cliente en memoria contra `create_server(toolbox_con_dobles)`)

- *Descubrimiento*
  - `test_lists_exactly_the_three_project_tools`
  - `test_tool_descriptions_match_function_calling_descriptions`
  - `test_tools_are_annotated_read_only_idempotent_and_closed_world`
  - `test_input_schemas_match_pydantic_input_models`: nombres, `required`, tipos y descripciones.
  - `test_server_sends_instructions_on_connect`
- *Éxito*
  - `test_estimate_price_returns_structured_estimate_with_us_proxy_note`
  - `test_estimate_price_text_matches_langchain_tool_output`: el mismo JSON para la misma entrada (DRY).
  - `test_search_similar_listings_matches_accented_model_names`
  - `test_search_similar_listings_with_no_matches_is_not_an_error`
  - `test_search_docs_returns_sources_with_citation_metadata`
  - `test_search_docs_below_threshold_returns_not_found_with_note`: la señal de "no sé".
- *Errores*
  - `test_estimate_price_with_unavailable_model_returns_is_error_with_error_code`: stub de Radar → `price_model_unavailable`.
  - `test_estimate_price_with_invalid_year_returns_invalid_input_error`: la regla de `CarFeatures`.
  - `test_search_similar_listings_with_empty_make_returns_invalid_input_error`: la regla de `SimilarListingsInput`.
  - `test_search_docs_with_unavailable_index_returns_docs_unavailable_error`
  - `test_wrong_argument_type_is_rejected_without_traceback`
  - `test_unknown_tool_is_rejected`

**`tests/test_mcp_stdio.py`**

- `test_server_answers_over_stdio_subprocess`: lanza `tests/mcp_stdio_server.py` con `sys.executable` por stdio, lista las tools y llama a `search_docs`. Comprueba que el transporte funciona en Windows y Linux (CI) y que nada escribe basura en stdout. Si tarda más de unos segundos en CI, lo reporto en vez de quitarlo.

**`tests/test_mcp_main.py`**

- `test_main_builds_toolbox_from_settings_and_runs_stdio`: `wiring.build_toolbox` y `MCPServer.run` reemplazados con `monkeypatch`.

**Pruebas que ya existen**

- `test_tools_langchain.py`, `test_agent_graph.py`, `test_agent_memory.py` y `test_wiring.py` se ajustan a `build_langchain_tools(toolbox)` y a `build_toolbox`. Las aserciones sobre el JSON de salida y el comportamiento del agente no cambian.
- `test_wiring.py`: `build_toolbox` falla al arrancar con el mensaje y el comando cuando faltan los anuncios o el índice (como ya hace `build_tools`).

**Verificación de arquitectura**

`uv run lint-imports` con los contratos nuevos. Rompo cada uno a propósito (por ejemplo, `import chromadb` en `mcp_server/server.py`) y pego la salida en `04-implementacion.md`.

**En vivo (fuera de CI)**

- `scripts/check_mcp_server.py` con los datos y el índice reales: tiempos de arranque y resultados de las 5 llamadas.
- Claude Code como cliente con las 5 preguntas de la decisión 9: tools llamadas, citas, "no sé" y moneda. Todo va a `04-implementacion.md`.

## Riesgos y dudas

### Riesgos

1. **Tiempo de arranque.** Al arrancar, el servidor importa `torch` y `sentence-transformers`, carga el modelo de embeddings y abre Chroma. Puede tardar decenas de segundos en una laptop, y el cliente puede rendirse antes. **Mitigación:** lo mido con `check_mcp_server.py`. Si Claude Code se rinde, primero pruebo su variable `MCP_TIMEOUT` y lo documento. Si eso no basta, me detengo y lo escribo, porque la alternativa (carga perezosa) cambia la decisión 6.
2. **stdout contaminado.** Cualquier `print` o barra de progreso en stdout rompe stdio. `logging` y `tqdm` escriben en stderr, y Chroma tiene la telemetría apagada. **Mitigación:** `test_mcp_stdio.py` (con dobles) y la prueba en vivo (con las librerías reales). Si alguna librería escribiera a stdout, lo reporto antes de parchearlo.
3. **Rutas relativas.** `LISTINGS_DIR`, `CHROMA_DIR` y `PRICE_MODEL_PATH` son relativas al directorio actual. Si el cliente lanza el servidor desde otra carpeta, no encuentra los datos. **Mitigación:** `uv --directory <ruta-al-repo>` en la configuración del cliente. El error al arrancar ya dice qué falta.
4. **Versión del protocolo.** `mcp` 2.x habla la versión nueva del protocolo (2026-07-28) y negocia la anterior con clientes viejos. Si Claude Code no negociara bien, lo veré en la prueba en vivo y lo reporto, sin cambiar de SDK por mi cuenta.
5. **Citas y "no sé" por MCP dependen del cliente** (decisión 7). Claude podría no citar o completar con lo que sabe. Se mide en vivo y se dice en el README tal como salga.
6. **El LLM del cliente no es el que evaluamos.** En la prueba en vivo responde Claude, no Gemini ni Nemotron. Las métricas de `docs/EVALS.md` son del agente, no de MCP, y el README no las mezcla.
7. **API nueva del SDK.** `mcp` 2.x es reciente y su API de alto nivel cambió de nombre hace poco. Fijo `>=2.3.0` y el `uv.lock` fija la versión exacta. Las pruebas en memoria detectarían un cambio de comportamiento al actualizar.

### Dudas para el coordinador

1. **¿`mcp` 2.x con `MCPServer` o `mcp<2` con `FastMCP`?** La spec dice "SDK oficial de Python (`mcp`, con FastMCP)", y en la versión actual del SDK oficial FastMCP se llama `MCPServer`. Es la misma API con otro nombre. **Recomiendo `mcp` 2.x** y escribir "`MCPServer` (antes FastMCP)" en el código y la documentación. Si el coordinador prefiere el nombre literal, uso `mcp>=1.30,<2`, y el resto del plan no cambia salvo el import.
2. **¿El usuario tiene Claude Desktop?** La spec acepta Claude Desktop **o** Claude Code. **Recomiendo probar solo con Claude Code** (ya instalado). Si el usuario también quiere Desktop y lo tiene en Windows, agrego su configuración al README **solo después de que él la pruebe**.
3. **¿Puedo usar la cuenta de Claude Code del usuario para la prueba en vivo con `claude -p`?** Son 5 preguntas, sin costo adicional dentro de su plan. **Recomiendo sí**, y además que el usuario haga al menos una pregunta él mismo desde su Claude Code: es lo que va a mostrar en la entrevista.
4. **¿Se aprueba el `Toolbox` que cambia la firma de `build_langchain_tools`** (decisión 6)? **Recomiendo sí:** es la forma de cumplir la tabla de dependencias sin esquivarla, y deja un solo lugar donde se arman las tools para todas las entradas. La alternativa es reexportar los puertos desde `tools/`.

## Fuera de alcance

- Una tool que llame al agente (`ask_copilot`), *resources* MCP (`data_docs/` como recursos) y *prompts* MCP.
- Transportes HTTP y SSE, autenticación y despliegue del servidor.
- Un `.mcp.json` en el repo y la configuración de Claude Desktop sin probar.
- Cambios al prompt de sistema, a las frases de "no sé", a la variante `thinking` y la advertencia C3 de `estimate_price` (fuera de alcance desde la fase 4).
- Cambiar `RAG_MIN_SCORE`, `RAG_TOP_K`, el modelo de embeddings o `data_docs/`.
- Nuevas evaluaciones o métricas para MCP. La verificación en vivo es cualitativa.
- Adaptadores OpenAI, Anthropic, Bedrock, Vertex AI y Azure AI Foundry (fase 6). FastAPI, Streamlit, Docker y el README final con diagrama y GIF (fase 7).
