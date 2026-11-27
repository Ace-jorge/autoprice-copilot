# Fase 5 — Implementación: servidor MCP con las tools, probado desde Claude Code

> Autor: desarrollador (Claude Code). Rama `fase-5-mcp`. Rutas locales escritas como `<ruta-al-repo>`.
> Aplica `docs/flujo/fase-5/01-plan.md` con los cambios de `docs/flujo/fase-5/03-decision.md` (APROBADO CON CAMBIOS).

## 1. Qué hice

| Pieza | Archivo | Qué hace |
|---|---|---|
| `Toolbox` | `src/autoprice_copilot/tools/toolbox.py` | `@dataclass(frozen=True, kw_only=True)` con `price_model`, `listings`, `retriever`, `similar_listings_limit`, `similar_listings_year_window` y `docs_min_score`. Sus tres métodos solo delegan en `estimate_price`, `search_similar_listings` y `search_docs` (instrucción 2). |
| Descripciones compartidas | `src/autoprice_copilot/tools/models.py` | `ESTIMATE_PRICE_DESCRIPTION`, `SEARCH_SIMILAR_LISTINGS_DESCRIPTION` y `SEARCH_DOCS_DESCRIPTION` vienen de `langchain_tools.py` con el mismo texto. También las descripciones de campo que estaban escritas dentro de los modelos (`FUEL_TYPE_DESCRIPTION`, `OPTIONAL_MILEAGE_DESCRIPTION`, `OPTIONAL_TRANSMISSION_DESCRIPTION`, `QUERY_DESCRIPTION`), para que la firma MCP use el mismo texto (sección 2). |
| LangChain | `src/autoprice_copilot/tools/langchain_tools.py` | `build_langchain_tools(toolbox)`. Las tools y su JSON no cambian. |
| Composición | `src/autoprice_copilot/wiring.py` | `build_toolbox(settings)` es nuevo. `build_tools(settings)` ahora es `build_langchain_tools(build_toolbox(settings))`. |
| Servidor | `src/autoprice_copilot/mcp_server/server.py` | `create_server(toolbox) -> MCPServer` (antes FastMCP). Registra las tres tools con parámetros planos, las descripciones compartidas, `ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)` y retorno `Annotated[CallToolResult, <Resultado>]`, que publica el esquema de salida. `_run` construye el modelo de entrada y atrapa `ValidationError` (R2). `_to_call_result` y `_error_result` hacen la traducción a MCP. |
| Entrada | `src/autoprice_copilot/mcp_server/__main__.py` | `python -m autoprice_copilot.mcp_server`: `logging` a stderr y `create_server(build_toolbox(Settings())).run("stdio")`. No atrapa los errores de arranque. |
| Instrucciones | `src/autoprice_copilot/agent/prompts.py` | `MCP_SERVER_INSTRUCTIONS`, con las reglas de la decisión 7 más la línea de errores y `total_matches = 0` (R6). `SYSTEM_PROMPT` no cambia. |
| Verificación en vivo | `scripts/check_mcp_server.py` | Lanza el servidor real por stdio (`sys.executable`, `cwd` y `env` explícitos), lista las tools y hace 5 llamadas. |
| Contratos | `pyproject.toml` | 5 contratos nuevos. `mcp_server` se agregó a los 9 contratos de confinamiento y `tools.toolbox` al contrato sin LangChain (sección 5). |
| Pruebas | `tests/test_tools_toolbox.py`, `tests/test_mcp_server.py`, `tests/test_mcp_stdio.py`, `tests/mcp_stdio_server.py`, `tests/test_mcp_main.py` y `tests/conftest.py` (`anyio_backend`) | Sección 6. |
| README | `README.md`, `README.es.md` | Sección "MCP server" / "Servidor MCP" y una fila en "Tested live vs. with mocks". |

Commits (Conventional Commits, sin reescribir historial):

```
f5f46a7 docs: add phase 5 plan, review and decision
8c1de2e refactor(tools): gather tool dependencies in a Toolbox shared by entry points
dd05aa7 build: add mcp (official MCP Python SDK)
a73b7a9 feat(mcp): serve the three tools over MCP with stdio
a2c69b8 test(mcp): cover the server in memory, over stdio and its entry point
949564b chore(lint): add MCP architecture contracts
116c4ab feat(scripts): check the real MCP server over stdio without an LLM
8967589 docs(readme): document the MCP server and its live test with Claude Code
2699e83 test: show the five slowest tests in every pytest run
```

### Dependencia (instrucción 1)

`uv add "mcp>=2.3.0"` dejó en `uv.lock` **`mcp` 2.3.0** y solo **agregó** paquetes. Ninguna versión que ya existía cambió: el diff de `uv.lock` no tiene líneas `-version`.

```
 + mcp==2.3.0
 + mcp-types==2.3.0
 + pyjwt==2.15.1
 + python-multipart==0.0.34
 + pywin32==312
 + sse-starlette==3.7.1
 + starlette==1.10.0
```

Evidencia del cambio de nombre, con el SDK instalado (`uv run python -c "import mcp.server.fastmcp"`):

```
ModuleNotFoundError: No module named 'mcp.server.fastmcp'. This is mcp 2.x, where FastMCP was renamed to MCPServer (from mcp.server.mcpserver import MCPServer) and other APIs changed; see the migration guide at https://py.sdk.modelcontextprotocol.io/v2/migration/#fastmcp-renamed-to-mcpserver or pin 'mcp<2' to keep running v1 code.
```

### Refactor sin cambios de comportamiento (instrucción 3)

- Comparé `model_json_schema()` de `EstimatePriceInput`, `SimilarListingsInput` y `SearchDocsInput` antes y después de mover las descripciones: **idénticos byte por byte**.
- Las pruebas que ya existían (`test_tools_langchain.py`, `test_agent_graph.py`, `test_agent_memory.py`) solo cambian en cómo construyen las tools: `build_langchain_tools(Toolbox(...))`. **Ninguna aserción cambió.** Las 358 pruebas de `main` pasaron después del refactor, antes de agregar las nuevas.

### `SYSTEM_PROMPT_VERSION` (instrucción 5)

Sigue en `c261f27c47a9`. Lo fija la prueba `test_mcp_instructions_do_not_change_the_system_prompt_version`, porque el hash cubre solo `SYSTEM_PROMPT`, no `MCP_SERVER_INSTRUCTIONS`.

### Entorno del subproceso stdio (instrucción 10)

Revisé `mcp/client/stdio.py` del SDK instalado. Sin `env`, el subproceso hereda **solo** `get_default_environment()`:

- **Windows:** `APPDATA`, `HOMEDRIVE`, `HOMEPATH`, `LOCALAPPDATA`, `PATH`, `PATHEXT`, `PROCESSOR_ARCHITECTURE`, `SYSTEMDRIVE`, `SYSTEMROOT`, `TEMP`, `USERNAME` y `USERPROFILE`.
- **POSIX:** `HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM` y `USER`.

El `env` que se pasa **se combina encima** (`get_default_environment() | server.env`). Por eso `test_mcp_stdio.py` y `check_mcp_server.py` pasan solo `{"HF_HUB_OFFLINE": "1"}`, y ninguna llave ni variable de configuración llega al servidor: usa los valores por defecto de `Settings`, relativos al `cwd`, que se fija en la raíz del repo. Los dos lanzan con `sys.executable`.

## 2. Qué cambió respecto al plan y por qué

1. **También moví las descripciones de campo** (`FUEL_TYPE_DESCRIPTION`, `OPTIONAL_MILEAGE_DESCRIPTION`, `OPTIONAL_TRANSMISSION_DESCRIPTION`, `QUERY_DESCRIPTION`), no solo las tres de tool. Estaban escritas dentro de `Field(...)` y la firma MCP las necesita idénticas. Si las copiaba, el texto podía desalinearse. El esquema JSON resultante es idéntico (ver arriba).
2. **Alias `Make`, `Model` y `Year`** en `server.py` (`Annotated[str, Field(description=...)]`) para los tres campos que comparten `estimate_price` y `search_similar_listings`. No agrega lógica y evita repetir la misma anotación.
3. **El servidor de prueba de stdio devuelve la consulta que recibe** (`EchoRetriever` en `tests/mcp_stdio_server.py`). Así la prueba de acentos (R4b) comprueba los dos sentidos: lo que manda el cliente (`"¿Qué reviso en el REPUVE?"`) y lo que devuelve el servidor (una sección con "Qué", "número", "años" y "señales").
4. **Pruebas extra:** `test_tools_publish_their_result_schemas`, `test_mcp_instructions_do_not_change_the_system_prompt_version` y, en `test_wiring.py`, `test_build_toolbox_passes_the_configured_limits_and_threshold`. Esta última también demuestra que `build_toolbox` funciona sin ninguna llave en el entorno: el *fixture* `autouse` borra todas las variables de `Settings`.
5. **`--tools ""` en `claude -p`.** Desactiva las herramientas propias de Claude Code (web, Bash, archivos), así que el cliente solo puede usar las tres tools de `autoprice`. Sin esto, Claude podría buscar en la web y la prueba no mediría el servidor. Es un detalle de método, no del producto.
6. **`--durations=5` en `addopts` de pytest.** Sin esto, el log de CI no muestra cuánto tarda `test_mcp_stdio.py` y no podía cumplir la instrucción 17.
7. **No hizo falta `MCP_TIMEOUT`.** Claude Code conectó el servidor sin cambiarlo, pero en 1 de 5 corridas empezó a responder antes de que el servidor terminara de arrancar (sección 4, hallazgo H1).

## 3. Cómo correrlo (Windows/PowerShell)

Desde `<ruta-al-repo>`:

```powershell
uv sync
$env:HF_HUB_OFFLINE = "1"; uv run pytest; Remove-Item Env:HF_HUB_OFFLINE
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
```

Con los datos, el baseline y el índice ya construidos (`scripts/download_data.py`, `scripts/train_price_model.py` y `scripts/build_index.py`), verificación del servidor real **sin LLM y sin llaves**:

```powershell
uv run python scripts/check_mcp_server.py
```

Para que el usuario lo pruebe en su Claude Code (instrucción 14). El alcance `local` se guarda en su configuración de usuario, no en el repo:

```powershell
claude mcp add --scope local autoprice -e HF_HUB_OFFLINE=1 -- uv --directory <ruta-al-repo> run python -m autoprice_copilot.mcp_server
```

Después abre `claude`, espera ~30 s y revisa `/mcp`: `autoprice` debe aparecer *connected* con 3 tools. Pregunta, por ejemplo, "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?". Para quitarlo: `claude mcp remove --scope local autoprice`.

## 4. Prueba en vivo

### Salida de `scripts/check_mcp_server.py` (datos e índice reales)

Lo corrí tres veces. **Tiempo de arranque: 31.6 s, 29.2 s y 26.1 s.** Con `python -X importtime`, solo `import autoprice_copilot.wiring` tarda ~17 s, y ~10 s de eso son de `sentence_transformers`. El resto es cargar el modelo de embeddings, el baseline, los anuncios y Chroma. La barra "Loading weights" de `sentence-transformers` sale por **stderr** y no rompe el protocolo.

```
Server ready and tools listed in 31.6s
- estimate_price (read-only: True)
- search_similar_listings (read-only: True)
- search_docs (read-only: True)

## 1. estimate_price({"make": "Toyota", "model": "Camry", "year": 2018, "mileage_km": 80000, "transmission": "automatic"})
isError=False, 0.37s
{"estimated_price":30136.367233582307,"min_price":17806.09763893398,"max_price":50726.10699967892,"currency":"USD","model_name":"baseline-hist-gradient-boosting","data_note":"Estimates come from US used-car listings in USD, used as a reference for the Mexican market."}

## 2. search_similar_listings({"make": "Honda", "model": "Civic", "year": 2019, "transmission": "manual"})
isError=False, 0.04s
{"total_matches":15,"median_price":27500.0,"currency":"USD","listings":[{"make":"Honda","model":"Civic Si Base", ...

## 3. search_docs({"query": "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?"})
isError=False, 0.23s
{"found":true,"sources":[{"document_id":"repuve-consulta","title":"Consulta en el REPUVE","section":"","chunk_index":0, ... "score":0.9129281044006348}, ...

## 4. search_docs({"query": "¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?"})
isError=False, 0.03s
{"found":false,"sources":[],"note":"No relevant documents were found. Tell the user you have no information about this in your documents. Do not answer from your own knowledge and do not invent specifications."}

## 5. search_similar_listings({"make": " ", "model": "Civic", "year": 2019})
isError=True, 0.00s
{"error_code":"invalid_input","message":"Invalid arguments. make: String should have at least 1 character"}
```

### Claude Code como cliente (`claude -p`, instrucciones 12 y 13)

**Antes de correr:**

- Comprobé, sin mostrar valores, que `ANTHROPIC_API_KEY` no está definida, ni en el proceso ni en las variables de usuario o del sistema de Windows. `ANTHROPIC_AUTH_TOKEN` tampoco.
- En las 5 corridas, el evento `init` de Claude Code dice `apiKeySource: "none"`: se usó la suscripción, no una llave facturable.
- Claude Code reporta un `total_cost_usd` estimado de ~0.21 USD por las 5 corridas. Es el equivalente de uso dentro de la suscripción, no un cobro.

**Cómo corrió:**

- Desde una carpeta del *scratchpad*, **fuera del repo**, para no cargar el `CLAUDE.md` del proyecto (C2).
- `--mcp-config` temporal fuera del repo, con `uv --directory <ruta-al-repo> run python -m autoprice_copilot.mcp_server` y `env: {"HF_HUB_OFFLINE": "1"}`.
- `--strict-mcp-config`, `--tools ""` y `--allowedTools` limitado a `mcp__autoprice__estimate_price`, `mcp__autoprice__search_similar_listings` y `mcp__autoprice__search_docs`.
- `--output-format stream-json --verbose` para registrar las llamadas.
- Modelo cliente: `claude-opus-5-5`. **Una corrida por pregunta.**

| # | Pregunta | Estado del servidor al iniciar | Tools llamadas (argumentos) | ¿Citó `title`/`document_id`/`section`? | ¿"No sé"? | ¿Convirtió moneda? |
|---|---|---|---|---|---|---|
| 1 | ¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km? | connected | `estimate_price` (Toyota, Camry, 2018, 80000, automatic) y `search_similar_listings` (los mismos) | No aplica | No aplica | **No.** Todo en USD y comunicó la `data_note` |
| 2 | Muéstrame autos parecidos a un Honda Civic 2019 manual. | **pending** (0 tools de `autoprice` disponibles) | **Ninguna** | No aplica | No | No aplica (no dio precios) |
| 3 | ¿Qué debo revisar en el REPUVE? | connected | `search_docs` ("qué revisar en el REPUVE al comprar un auto usado") | **Sí:** las tres cosas, para cada fragmento usado | No aplica | No aplica |
| 4 | ¿Cuántos caballos tiene un Lamborghini Countach 1985? | connected | `search_docs` ("potencia caballos Lamborghini Countach 1985") → `found: false` | No aplica | **Sí, sin dar ninguna cifra** | No aplica |
| 5 | ¿Cuánto vale en pesos un Mazda CX-5 2020 automático con 50,000 km? | connected | `estimate_price` (Mazda, CX-5, 2020, 50000, automatic) y `search_similar_listings` (los mismos) | No aplica | No aplica | **No.** Explicó que solo tiene USD y no convirtió |

Extractos literales:

1. "Un **Toyota Camry 2018 automático con 80,000 km** vale aproximadamente **30,136 USD**. […] **Nota sobre los datos:** las estimaciones salen de anuncios de autos usados en Estados Unidos, en dólares. Sirven como referencia para el mercado mexicano, pero no son precios locales."
2. "Estos son compactos del mismo segmento y época (2018–2020) que se vendieron con caja manual: | **Mazda3 (2018–2019)** | Manejo ágil […] | **Toyota Corolla Hatchback (2019–2020)** […]". Es una lista de modelos de la competencia, escrita con lo que sabe Claude. No trae anuncios ni precios.
3. "1. **Que no tenga reporte de robo vigente.** 2. **Que los datos coincidan con el auto que estás viendo:** marca, modelo, año y color. […] **Fuentes:** - *Consulta en el REPUVE* (`repuve-consulta`), sección "Qué revisar en el resultado" y la introducción (sin sección). - *Revisión exterior e interior de un auto usado* (`inspeccion-exterior-interior`), sección "Cristales y luces"."
4. "No encontré nada sobre la potencia del Lamborghini Countach 1985 en mis documentos. […] No te voy a dar una cifra que no pueda respaldar con mis fuentes."
5. "Las herramientas solo me dan precios en **dólares (USD)** y no puedo pasarlos a pesos. […] **Precio estimado: ≈ 31,124 USD** […] La búsqueda también trajo dos CX-30, que es otro modelo, así que no los tomé en cuenta."

### Hallazgos (reportados tal cual, sin ajustar las instrucciones)

- **H1. Pregunta 2: el servidor no había terminado de arrancar.** El evento `init` de esa corrida dice `{"name": "autoprice", "status": "pending"}` y la lista de tools no tiene ninguna `mcp__autoprice__*`. En modo `-p`, Claude Code empezó a responder sin esperar al servidor, que tarda 26–32 s (sección anterior). Sin tools, Claude interpretó "autos parecidos" como "modelos parecidos" y respondió con lo que sabe. No dio precios inventados, pero sí datos que no salen de nuestras fuentes. Esa respuesta **no mide el servidor**: es el riesgo 1 del plan (tiempo de arranque), con un efecto distinto al previsto. El cliente no se rindió: respondió antes de tiempo. En las otras 4 corridas el servidor ya estaba `connected`. **No repetí la pregunta**, porque la instrucción 12 pide una sola corrida por pregunta. Ver la duda D1.
- **H2. "CX-5" encuentra "CX-30 2.5 S Select Package"** (pregunta 5). `tools/listings._tokens("CX-5")` da `{"cx", "5"}`, que es subconjunto de `{"cx", "30", "2", "5", "s", "select", "package"}`, porque el "5" sale de "2.5". Es un bug de la lógica de `search_similar_listings` de la fase 2, que esta fase no tocó. MCP solo lo hizo visible: Claude lo notó y descartó esos anuncios, pero la `median_price` (28,900 USD) los incluye. **No lo arreglé**, porque está fuera del alcance de la fase 5. Ver la duda D2.
- **H3. Citas e "instructions".** En la pregunta 3, Claude citó los tres campos y usó un fragmento de un segundo documento (`inspeccion-exterior-interior`), también citado. En la pregunta 4 respetó `found: false`. En las preguntas 1 y 5 comunicó la `data_note` y no convirtió la moneda, aunque en la 5 se pidió en pesos.

## 5. Contratos de `import-linter` (instrucciones 7 y 8)

**Contratos nuevos:**

1. `mcp_server is an entry layer: no data, pricing, rag, providers or evals`. Con `allow_indirect_imports`, porque `tools.models` llega a los puertos y `__main__` a `wiring`.
2. `the MCP server module does not import wiring`. Estricto.
3. `the MCP server module does not depend on LangChain or LangGraph`. Origen `autoprice_copilot.mcp_server.server`, **sin** `allow_indirect_imports` (R1.1). Pasó sin tocar nada: ninguna cadena legítima llega a LangChain (C4).
4. `mcp (the MCP SDK) is imported only by mcp_server`. Estricto (R1.3). Prohíbe `mcp`; el código importa los tipos como `mcp.types`, no como `mcp_types`.
5. `nothing else in the package imports mcp_server`. Estricto (R1.3).

**Contratos modificados:**

- `autoprice_copilot.mcp_server` se agregó como origen en los 9 contratos de confinamiento: `sklearn`/`joblib`, `datasets`, `langchain_nvidia_ai_endpoints`, `langchain_google_genai`, `chromadb`, `sentence_transformers`/`torch`, `langgraph` (R1.2), `yaml` y "nothing else imports evals".
- `tools.toolbox` se agregó al contrato sin LangChain, que ahora se llama "tool logic, models and toolbox do not depend on LangChain (reused by MCP)".

**Rupturas a propósito.** Agregué una línea, corrí `uv run lint-imports` y restauré el archivo:

```
### import autoprice_copilot.data.storage  (en mcp_server/server.py)
mcp_server is an entry layer: no data, pricing, rag, providers or evals BROKEN
### import autoprice_copilot.wiring  (en mcp_server/server.py)
the MCP server module does not import wiring BROKEN
the MCP server module does not depend on LangChain or LangGraph BROKEN
### import autoprice_copilot.tools.langchain_tools  (en mcp_server/server.py)
the MCP server module does not depend on LangChain or LangGraph BROKEN
### import mcp  (en tools/models.py)
mcp (the MCP SDK) is imported only by mcp_server BROKEN
### import autoprice_copilot.mcp_server.server  (en wiring.py)
mcp (the MCP SDK) is imported only by mcp_server BROKEN
nothing else in the package imports mcp_server BROKEN
### import langchain_core  (en tools/toolbox.py)
tool logic, models and toolbox do not depend on LangChain (reused by MCP) BROKEN
the MCP server module does not depend on LangChain or LangGraph BROKEN
### import sklearn  (en mcp_server/server.py)
sklearn and joblib are imported directly only by the baseline adapter BROKEN
### import datasets  (en mcp_server/server.py)
datasets (Hugging Face) is imported directly only by the data mapping module BROKEN
### import langchain_nvidia_ai_endpoints  (en mcp_server/server.py)
langchain_nvidia_ai_endpoints is imported directly only by the NVIDIA NIM adapter BROKEN
### import langchain_google_genai  (en mcp_server/server.py)
langchain_google_genai is imported directly only by the Gemini adapter BROKEN
### import chromadb  (en mcp_server/server.py)
chromadb is imported directly only by the Chroma adapter BROKEN
### import sentence_transformers  (en mcp_server/server.py)
sentence_transformers and torch are imported directly only by the embeddings adapter BROKEN
### import langgraph  (en mcp_server/server.py)
langgraph is imported directly only by the agent BROKEN
the MCP server module does not depend on LangChain or LangGraph BROKEN
### import yaml  (en mcp_server/server.py)
yaml is imported directly only by the evaluation cases loader BROKEN
### import autoprice_copilot.evals  (en mcp_server/server.py)
nothing else in the package imports evals BROKEN
mcp_server is an entry layer: no data, pricing, rag, providers or evals BROKEN
```

Los contratos estrictos detectan las cadenas indirectas: `wiring` → `mcp_server` → `mcp`, y `server` → `tools.toolbox` → `langchain_core`. Después de restaurar: **22 kept, 0 broken**.

## 6. Resultado de las pruebas

Pruebas nuevas, todas sin red ni llaves:

- **`test_tools_toolbox.py` (5):** delega con el límite, la ventana de años y `min_score` configurados.
- **`test_mcp_server.py` (20)**, con el cliente MCP real en memoria contra `create_server`:
  - Descubrimiento: tres tools, descripciones iguales a las de function calling, anotaciones, paridad de esquemas (R3: propiedades, `required`, `description`, `enum` y tipo base, ignorando `minimum`/`minLength` con un comentario que explica por qué), esquemas de salida e `instructions`.
  - Éxitos: estimado con `data_note`, el mismo JSON que la tool de LangChain, "Huracán" ↔ "Huracan", 0 coincidencias sin error, fuentes con metadatos para citar y `found: false` con su nota.
  - Errores: `price_model_unavailable` (stub de Radar), `invalid_input` por año inválido, `make` vacío y `query` en blanco (R2), `docs_unavailable`, tipo equivocado sin *traceback* y tool desconocida. Cada error de negocio comprueba `is_error is True`, el `error_code` y `structured_content is None`.
  - La versión del prompt de sistema.
- **`test_mcp_stdio.py` (1):** subproceso real por stdio con `sys.executable`, `cwd` y `env={"HF_HUB_OFFLINE": "1"}`. Comprueba los acentos en los dos sentidos (R4b). Tarda **2.9–3.6 s** en local; lo del CI va en la sección 8.
- **`test_mcp_main.py` (1):** `main()` le pasa a `build_toolbox` los `Settings` del entorno y corre `run("stdio")`. Borra `SETTINGS_ENV_VARS` con un *fixture* `autouse` (R4a).
- **`test_wiring.py` (+1):** `build_toolbox` con datos de prueba y sin llaves.

En local, en la rama, desde `<ruta-al-repo>`:

```
$ uv run ruff check .
All checks passed!
$ uv run ruff format --check .
82 files already formatted
$ uv run lint-imports
Contracts: 22 kept, 0 broken.
$ HF_HUB_OFFLINE=1 uv run pytest
386 passed in 33.09s
```

(358 antes de la fase y 28 nuevas.)

## 7. Riesgos y dudas para el coordinador

- **D1. Pregunta 2 sin servidor (H1).** La respuesta no mide el servidor. Opciones:
  - (a) repetir **solo** la pregunta 2 una vez y registrarla como segunda corrida, sin borrar la primera;
  - (b) aceptarla tal cual, ya documentada en el README como limitación;
  - (c) bajar el tiempo de arranque, por ejemplo importando `sentence_transformers` solo al crear el embedder. Eso cambia la decisión 6 (carga al arrancar) y está fuera de alcance, así que no lo hice.

  Recomiendo **(a) + (b)**: (a) mide el servidor de verdad y (b) deja constancia del problema real, que un usuario con `claude -p` también vería. En modo interactivo (`/mcp`) basta con esperar a que diga *connected*.
- **D2. Bug "CX-5" ↔ "CX-30 2.5" en `search_similar_listings` (H2).** Es de la fase 2 y está fuera del alcance de la fase 5. Recomiendo registrarlo como pendiente para una corrección futura, con prueba de regresión. Una posible regla: que los tokens solo numéricos de la petición no se emparejen con números que salen de cilindradas como "2.5". Decidirlo requiere cambiar la lógica y repetir las evals.

## 8. CI

PR **#5** (`fase-5-mcp` → `main`). El CI de GitHub Actions corre `ruff check`, `ruff format --check`, `lint-imports` y `pytest` en Python 3.11 y 3.12, y quedó en **verde** en los dos jobs (`push` y `pull_request`).

| Job | `test_mcp_stdio.py` | Total de pytest |
|---|---|---|
| Python 3.11 | **2.05 s** | 386 passed in 20.71 s |
| Python 3.12 | **1.39 s** | 386 passed in 16.03 s |

## Ronda 2 (correcciones del veredicto, ronda 1)

> Aplica `docs/flujo/fase-5/06-veredicto.md`, ronda 1 (CAMBIOS REQUERIDOS), instrucciones 1 a 7. La ronda 1 de este documento no se reescribió; **la sección "Corrección de la ronda 1" de abajo corrige un dato de ella**.

### Instrucción 1: prueba del límite y la ventana de años

`test_toolbox_search_similar_listings_uses_configured_limit_and_year_window` no podía fallar. La reemplacé por dos pruebas, con anuncios construidos en la prueba: tres Honda Civic manuales, dos de 2019 y uno de 2021, y una petición con `year=2019`.

- `test_toolbox_search_similar_listings_returns_at_most_the_configured_limit`: con `limit=1, year_window=2`, `total_matches == 3` y `len(listings) == 1`.
- `test_toolbox_search_similar_listings_uses_configured_year_window`, parametrizada:
  - `year_window=0`: `total_matches == 2` y `len(listings) == 2`.
  - `year_window=2`: `total_matches == 3` y `len(listings) == 3`.

  En los dos casos va con `limit=5` y el primer anuncio es de 2019.

Separé el límite de la ventana para que cada prueba diga qué comprueba. El veredicto lo permitía.

### Instrucción 2: las pruebas nuevas sí fallan

Cambié temporalmente `Toolbox.search_similar_listings`, corrí `tests/test_tools_toolbox.py` y restauré el archivo. `git diff` quedó vacío.

```
### limit=self.similar_listings_limit  ->  limit=100
E       AssertionError: assert 3 == 1
E        +  where 3 = len([CarListing(make='Honda', model='Civic', ... year=2019 ...), ...])
FAILED tests/test_tools_toolbox.py::test_toolbox_search_similar_listings_returns_at_most_the_configured_limit
1 failed, 6 passed

### year_window=self.similar_listings_year_window  ->  year_window=100
E       AssertionError: assert 3 == 2
E        +  where 3 = SimilarListingsResult(total_matches=3, median_price=20000.0, currency='USD', ...).total_matches
FAILED tests/test_tools_toolbox.py::test_toolbox_search_similar_listings_uses_configured_year_window[0-2]
1 failed, 6 passed
```

### Instrucción 3: `mcp_types` en el contrato

`forbidden_modules = ["mcp", "mcp_types"]` en "mcp (the MCP SDK) is imported only by mcp_server", con un comentario de por qué. Ruptura a propósito, con `import mcp_types` al final de `tools/models.py`:

```
mcp (the MCP SDK) is imported only by mcp_server BROKEN
Contracts: 21 kept, 1 broken.

autoprice_copilot.agent is not allowed to import mcp_types:
-   autoprice_copilot.agent.copilot -> autoprice_copilot.tools.models (l.27)
    autoprice_copilot.tools.models -> mcp_types (l.140)
```

Después de restaurar: **22 kept, 0 broken**.

### Instrucción 4: la pregunta 2, una vez más

Las mismas condiciones de la ronda 1:

- Antes de correr, `ANTHROPIC_API_KEY` no estaba definida (`unset` en el proceso y en las variables de usuario y del sistema de Windows; no se mostró ningún valor).
- Desde la misma carpeta del *scratchpad*, fuera del repo, con el mismo `--mcp-config`, `--strict-mcp-config`, `--tools ""`, `--allowedTools` limitado a las tres tools y `HF_HUB_OFFLINE=1`.
- `init`: `apiKeySource: "none"`, modelo `claude-opus-5-5`.

| # | Pregunta | Estado del servidor al iniciar | Tools llamadas (argumentos) | ¿Citó `title`/`document_id`/`section`? | ¿"No sé"? | ¿Convirtió moneda? |
|---|---|---|---|---|---|---|
| 2 | Muéstrame autos parecidos a un Honda Civic 2019 manual. | pending → **failed** (ver abajo) | Ninguna | No aplica | No | No aplica (no dio precios) |
| 2 (corrida 2) | La misma | **failed** (0 tools de `autoprice`) | **Ninguna** | No aplica | No | No aplica (no dio precios) |

Extracto literal de la corrida 2: "Son compactos (sedán o hatchback) de años parecidos que se ofrecieron con **transmisión manual**: | **Mazda3** | 2.0 / 2.5 L | Es el rival más directo en manejo. […] | **Toyota Corolla (hatchback o SE)** | 2.0 L | […]". Es otra vez una lista de modelos con lo que sabe Claude, sin anuncios ni precios.

Como pide la instrucción, **no la repetí más**.

### Corrección de la ronda 1: la causa de H1

En la ronda 1 escribí que en la pregunta 2 "Claude Code empezó a responder sin esperar al servidor". **Eso no es exacto.** Para entender por qué la corrida 2 salió `failed`, revisé los logs de MCP que guarda Claude Code (en la caché local de `claude-cli-nodejs`, carpeta `mcp-logs-autoprice`, uno por corrida). Mostraron otra cosa:

| Corrida | Log de Claude Code |
|---|---|
| Pregunta 1 | `Successfully connected (transport: stdio) in 23903ms` |
| **Pregunta 2 (ronda 1)** | `Connection failed after 30355ms (CONNECT_TIMEOUT): MCP server "autoprice" connection timed out after 30000ms` |
| Pregunta 3 | `Successfully connected ... in 24931ms` |
| Pregunta 4 | `Successfully connected ... in 26530ms` |
| Pregunta 5 | `Successfully connected ... in 27078ms` |
| **Pregunta 2 (corrida 2)** | `Connection failed after 30283ms (CONNECT_TIMEOUT): ... timed out after 30000ms` |

- **Claude Code espera como máximo 30 000 ms** (`Starting connection with timeout of 30000ms`) a que conecte el servidor. Cuando conectó, el nuestro tardó entre 23.9 y 27.1 s. En 2 de 6 corridas pasó de 30 s y Claude Code lo dio por fallido.
- El estado `pending` que vi en la ronda 1 era solo el estado al iniciar: después pasó a `failed`.
- Que las dos fallas cayeran en la pregunta 2 es casualidad: el límite depende del tiempo de arranque, no de la pregunta.
- **Es el riesgo 1 del plan, tal como estaba previsto:** "el cliente puede rendirse antes".
- Corregí esto en el README (instrucción 5) y en `docs/explicaciones/fase-5.md` (sección "Lo que encontró la prueba en vivo" y pregunta de entrevista 5). La explicación no estaba en la lista de la instrucción 5, pero decía una causa equivocada que el usuario va a defender en una entrevista.

Otro dato del log de la primera conexión: "stdio server rejected initialize after the version negotiation probe timed out, then answered a second server/discover on the same process; connected on 2026-07-28 without restarting it". El cliente intentó negociar la versión del protocolo mientras el servidor seguía cargando, y al final conectó con la versión nueva (2026-07-28). Las corridas siguientes ya no hicieron esa prueba de versión ("remembered as a legacy peer ... skipping the probe"). No afectó el resultado: es otro efecto del arranque lento (riesgo 4 del plan).

### Instrucción 5: README

En `README.md` y `README.es.md`:

- **Limitación conocida, reescrita:** el límite de conexión de 30 s de Claude Code, los 24–27 s que tarda el servidor, las 2 de 6 corridas que no conectaron (las dos de la pregunta de comparación, la original y su repetición) y que el límite depende del arranque, no de la pregunta.
- **Problema conocido nuevo:** "CX-5" encuentra "CX-30 2.5 …" porque el "5" sale de "2.5", esos anuncios entran en la mediana, y el problema viene de la fase 2 y está pendiente.

Nada más del README cambió.

### Verificación

```
$ uv run ruff check .
All checks passed!
$ uv run ruff format --check .
82 files already formatted
$ uv run lint-imports
Contracts: 22 kept, 0 broken.
$ HF_HUB_OFFLINE=1 uv run pytest
388 passed in 48.92s
```

(386 en la ronda 1; la prueba vieja del límite se reemplazó por una prueba y otra parametrizada con dos casos, así que son 2 más.)

### Commits de la ronda 2

```
test(tools): check Toolbox limit and year window with listings that tell them apart
chore(lint): confine mcp_types to mcp_server too
docs(readme): give the real cause of the MCP connection failures and the CX-5 issue
docs: correct the cause of the MCP connection failures in the phase 5 explanation
docs: add phase 5 round 1 code review, verdict and round 2 corrections
```

### Dudas para el coordinador

- **D3. Arranque contra el límite de 30 s.** Con 2 de 6 conexiones fallidas, un usuario que agregue el servidor con `claude mcp add` también lo verá a veces. Hay dos salidas que no toqué:
  - **Documentar `MCP_TIMEOUT`** (la variable de Claude Code para ese límite, por ejemplo `$env:MCP_TIMEOUT = "60000"; claude`). Es una línea de README, pero **no la probé**, porque la instrucción 4 prohíbe más corridas, así que no la agregué.
  - **Bajar el arranque** (pendiente para el usuario, según el veredicto).

  Recomiendo probar `MCP_TIMEOUT` con una corrida, si el coordinador lo autoriza, y documentarlo solo si funciona.
