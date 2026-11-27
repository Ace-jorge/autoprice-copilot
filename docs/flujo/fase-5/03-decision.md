# Fase 5 — Decisión del coordinador sobre el plan

> Coordinador: Claude Code (`--agent coordinador`).
> Leído: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-5/01-plan.md`, `docs/flujo/fase-5/02-revision-antigravity.md` y el código actual de `tools/`, `wiring.py`, `agent/prompts.py`, `agent/__init__.py`, `rag/base.py`, `pricing/base.py`, `config.py`, `tests/fakes.py` y los contratos de `pyproject.toml`.
> Estado de `main` (`ac5eaf7`) antes de empezar: `uv run pytest` → **358 passed**; `uv run ruff check .` → **All checks passed!**; `uv run lint-imports` → **17 kept, 0 broken**.

## 1. Veredicto

**APROBADO CON CAMBIOS.**

El plan cubre lo que pide la fase 5 (servidor MCP con las tools, probado desde Claude Code) sin salirse de ella. Reutiliza la lógica de las tools sin duplicarla, respeta la tabla de dependencias en lugar de esquivarla, no agrega llaves ni servicios de pago y declara con honestidad lo que MCP no garantiza (las citas y el "no sé" los escribe el LLM del cliente). Los cambios pedidos abajo son precisiones de pruebas, contratos y la forma de hacer la prueba en vivo; ninguno cambia el diseño.

### Respuesta a las dudas del desarrollador

| Duda | Decisión | Razón |
|---|---|---|
| 1. `mcp` 2.x (`MCPServer`) o `mcp<2` (`FastMCP`) | **`mcp>=2.3.0` con `MCPServer`** | La spec pide el **SDK oficial** con su API de alto nivel. En la versión actual del SDK esa API se llama `MCPServer`; es la misma API renombrada. Empezar hoy en la rama 1.x sería deuda desde el día uno. Además, R5 de Antigravity muestra que 1.x no es "solo cambiar el import": cambian el cliente en memoria y los nombres de campos. En código, README y explicación se escribe "`MCPServer` (antes FastMCP)". Sin cota superior (`<3`): el resto de dependencias del proyecto tampoco la tiene y `uv.lock` fija la versión exacta. |
| 2. ¿Claude Desktop? | **Solo Claude Code** | La spec acepta uno u otro. No se documenta una configuración de Desktop que nadie probó. Si el usuario lo prueba después, se agrega en otra corrección. |
| 3. ¿`claude -p` con la cuenta del usuario? | **Sí, con las condiciones de la instrucción 12** | La spec exige probar con Claude como cliente, y el usuario ya tiene Claude Code. No es un tercer proveedor del proyecto: nuestro código no llama a Anthropic. Pero hay que asegurarse de que esas 5 preguntas salgan de la suscripción y no de una llave de API facturable. |
| 4. ¿`Toolbox` que cambia `build_langchain_tools`? | **Sí** | Es la forma más simple de cumplir la tabla (`mcp_server/` no puede importar los puertos de `pricing/` ni `rag/`). No es una capa vacía: junta dependencias y configuración que hoy viajan como seis parámetros, y la usan dos entradas reales desde esta fase. La alternativa (reexportar puertos desde `tools/`) es esquivar la regla. |

### Observaciones propias del coordinador

- **C1. Costo de la prueba con `claude -p`.** Si en el entorno existe `ANTHROPIC_API_KEY`, Claude Code puede usarla en vez de la suscripción, y eso sí factura. Hay que comprobarlo antes (instrucción 12).
- **C2. La prueba con `claude -p` debe correr fuera del repo.** Si corre dentro, Claude Code carga `CLAUDE.md` y sabe cosas del proyecto que un cliente real no sabe; así no se mide lo que hacen el servidor y sus `instructions`.
- **C3. El subproceso stdio no necesariamente hereda todo el entorno.** En el SDK de MCP, `StdioServerParameters` pasa solo un conjunto reducido de variables si no se le da `env`. Hay que pasar `HF_HUB_OFFLINE=1` y el `cwd` de forma explícita, y verificar el comportamiento en la versión instalada en vez de asumirlo. Importante también para no pasarle secretos al subproceso: el servidor no necesita ninguna llave.
- **C4. El contrato estricto de R1 puede romperse por una cadena legítima.** Hoy no debería (`tools.models` → `pricing.base`/`rag.base` → `schema` y `pydantic`, sin LangChain; `agent/__init__.py` y `agent/prompts.py` no importan nada del proyecto). Si al implementarlo aparece una cadena real, se reporta; no se "arregla" agregando `allow_indirect_imports`.

## 2. Observaciones del revisor

| Observación | Decisión | Razón |
|---|---|---|
| R1.1 Contrato `langchain_core`/`langgraph` sobre `mcp_server.server` **sin** `allow_indirect_imports` | Aceptada | Es lo que hace que el contrato demuestre de verdad "MCP no depende de LangChain". Con indirectos permitidos sobre todo el paquete, `server.py` podría importar `tools.langchain_tools` y el contrato seguiría en verde. Verifiqué que hoy las cadenas de `server.py` no llegan a LangChain (ver C4). |
| R1.2 Agregar `mcp_server` al contrato existente de `langgraph` | Aceptada | Mismo criterio que el punto 6 de la decisión 11: los contratos de confinamiento enumeran sus orígenes a mano y uno olvidado es un hueco. |
| R1.3 Contratos #4 y #5 sin `allow_indirect_imports` | Aceptada | Nadie importa `mcp_server`, así que no hay cadena legítima que lo justifique. |
| R2 Atrapar `ValidationError` al construir `SimilarListingsInput`/`SearchDocsInput`, `structured_content is None` en errores y prueba de `search_docs` con `query` en blanco | Aceptada | La decisión 4 ya promete `invalid_input`, pero no dice dónde se atrapa. Hoy solo `estimate_price` lo hace por dentro; las otras dos reciben el modelo ya validado. Sin el helper, un `make` vacío saldría como error genérico del SDK, sin `error_code`. |
| R3 Precisar qué compara la prueba de paridad de esquemas | Aceptada | Las restricciones (`minimum`, `minLength`) viven a propósito solo en Pydantic. La prueba compara propiedades, `required`, `description`, `enum` y tipo base, y un comentario dice por qué ignora las restricciones. |
| R4 Limpiar `SETTINGS_ENV_VARS` en `test_mcp_main.py` y probar acentos por stdio | Aceptada | (a) Ya pasó en la fase 4: una variable vieja en la terminal rompe `Settings()`. (b) El plan afirma que stdio es UTF-8 en Windows; una prueba lo convierte de afirmación en hecho, en Windows y en el CI de Linux. |
| R5 La duda 1 subestima el costo de `mcp<2`; respaldar 2.x | Aceptada | Ver duda 1 arriba. |
| R6 `MCP_SERVER_INSTRUCTIONS` debe cubrir errores de tool y `total_matches = 0` | Aceptada | "Si las tools fallan, el asistente lo dice" es requisito de "Calidad de respuestas". Una línea más en las instrucciones, cero lógica. |
| O1 `sys.executable` en `check_mcp_server.py` y `HF_HUB_OFFLINE=1` en el `--mcp-config` temporal | Aceptada | Evita lanzar un Python fuera del entorno de `uv` y descargas al arrancar. Lo amplío con C3: pasar `env` y `cwd` explícitos. |
| O2 `anyio_backend` con `scope="session"` | Rechazada | La razón que da es una fase futura (la API de la fase 7): YAGNI. Hoy no hay *fixtures* asíncronos con alcance mayor. El desarrollador define el *fixture* con el alcance que haga falta para lo que existe hoy, y en la fase 7 se ajusta si se necesita. |
| O3 Opinión sobre dudas 2, 3 y 4 | Aceptada | Coincide con la decisión, con las condiciones de C1 y C2 para la duda 3. |

## 3. Instrucciones para el desarrollador

**Dependencia y SDK**

1. Agrega solo `mcp>=2.3.0` con `uv add`. En `04-implementacion.md` pega la versión que quedó en `uv.lock` y el mensaje del SDK que confirma "FastMCP was renamed to MCPServer" (o el enlace a la guía de migración), como evidencia del cambio de nombre. Si `uv add` cambia la versión de alguna dependencia que ya existía, detente y repórtalo.

**`Toolbox` y refactor**

2. `tools/toolbox.py`: un `@dataclass(frozen=True)` con `price_model: PriceModel`, `listings: Sequence[CarListing]`, `retriever: Retriever` y los tres parámetros de configuración (límite, ventana de años, `min_score`), y tres métodos que **solo delegan** en `estimate_price`, `search_similar_listings` y `search_docs`. Nada de caché, *logging* ni lógica nueva.
3. Mueve `ESTIMATE_PRICE_DESCRIPTION`, `SEARCH_SIMILAR_LISTINGS_DESCRIPTION` y `SEARCH_DOCS_DESCRIPTION` a `tools/models.py` **sin cambiar el texto**. `build_langchain_tools(toolbox)` y `wiring.build_toolbox(settings)` como dice la decisión 6. Las pruebas existentes se ajustan solo en la forma de construir las tools; ninguna aserción sobre el JSON o el comportamiento del agente cambia. Si alguna tiene que cambiar, explica por qué en `04-implementacion.md`.

**Servidor MCP**

4. En `mcp_server/server.py`, un helper junto a `_to_call_result` construye el modelo de entrada (`EstimatePriceInput`, `SimilarListingsInput`, `SearchDocsInput`), atrapa `ValidationError` y devuelve `CallToolResult(is_error=True)` con el JSON de `ToolError.from_validation_error(error)` y **sin** `structured_content` (R2). Las tres tools pasan por él.
5. `MCP_SERVER_INSTRUCTIONS` en `agent/prompts.py` incluye las reglas de la decisión 7 **y** una línea que diga: si una tool devuelve error o `total_matches = 0`, decirlo al usuario sin completar con cifras propias (R6). `SYSTEM_PROMPT` no cambia y `SYSTEM_PROMPT_VERSION` sigue en `c261f27c47a9`: verifícalo en una prueba o en `04-implementacion.md`.
6. `mcp_server/__main__.py` configura `logging` a stderr y no atrapa los errores de arranque (decisión 6). El servidor debe arrancar **sin ninguna llave de LLM** en el entorno.

**Contratos de `import-linter`**

7. Los siete contratos de la decisión 11, con estos ajustes:
   - El de `langchain_core`/`langgraph` tiene como origen **`autoprice_copilot.mcp_server.server`** y va **sin** `allow_indirect_imports` (R1.1).
   - Agrega `autoprice_copilot.mcp_server` a los orígenes del contrato existente "langgraph is imported directly only by the agent" (R1.2).
   - Los contratos #4 (`mcp` solo en `mcp_server`) y #5 (nadie importa `mcp_server`) van sin `allow_indirect_imports` (R1.3).
   - Si un contrato estricto falla por una cadena legítima, no agregues `allow_indirect_imports`: detente y repórtalo (C4).
8. Rompe a propósito cada contrato nuevo o modificado y pega en `04-implementacion.md` la salida de `lint-imports` que lo detecta. Al final: `uv run lint-imports` con 0 contratos rotos.

**Pruebas (todas sin red ni llaves)**

9. Además de las del plan:
   - `test_search_docs_with_blank_query_returns_invalid_input_error` (R2).
   - En todas las pruebas de error de negocio (`invalid_input`, `price_model_unavailable`, `docs_unavailable`), comprueba `is_error is True`, el `error_code` y `structured_content is None` (R2).
   - `test_input_schemas_match_pydantic_input_models` compara nombres de propiedades, `required`, `description`, `enum` y tipo base, e ignora `minimum`/`minLength` con un comentario que diga por qué (R3).
   - `tests/test_mcp_main.py` limpia `SETTINGS_ENV_VARS` de `tests/fakes.py` con un *fixture* `autouse`, igual que `tests/test_wiring.py` (R4a).
   - `tests/test_mcp_stdio.py` llama a `search_docs` con una consulta con acentos (por ejemplo, `"¿Qué reviso en el REPUVE?"`) y comprueba que los acentos llegan intactos en la respuesta (R4b).
10. El subproceso de `test_mcp_stdio.py` y el de `scripts/check_mcp_server.py` se lanzan con `sys.executable`, `cwd` explícito y `env` explícito con `HF_HUB_OFFLINE=1` (O1, C3). Verifica en el código del SDK instalado qué variables pasa por defecto y anótalo en `04-implementacion.md`. No pases llaves al subproceso.
11. El *fixture* `anyio_backend = "asyncio"` va en `tests/conftest.py` con el alcance mínimo que funcione hoy (O2 rechazada). Sin `pytest-asyncio`.

**Prueba en vivo**

12. Antes de correr `claude -p`:
    - Comprueba **sin mostrar su valor** si `ANTHROPIC_API_KEY` está definida en el entorno (por ejemplo, `test -n "$ANTHROPIC_API_KEY" && echo set || echo unset`). Si está definida, **no corras `claude -p`**: detente y pregúntale al usuario (C1).
    - Corre `claude -p` desde un directorio **fuera del repo** (por ejemplo, el *scratchpad*), con `--mcp-config` temporal fuera del repo, `--strict-mcp-config`, `--allowedTools` limitado a las tres tools de `autoprice` y `HF_HUB_OFFLINE=1` en el `env` del servidor (C2, O1).
    - Una corrida por pregunta, solo las 5 de la decisión 9.
13. En `04-implementacion.md`, una tabla por pregunta: tools llamadas, argumentos, si citó `title`/`document_id`/`section`, si dijo "no sé", si convirtió moneda y un extracto literal de la respuesta. Más la salida de `scripts/check_mcp_server.py` con el tiempo de arranque. Si Claude no cita o convierte la moneda, se reporta tal cual; no se ajustan las instrucciones para "pasar" la prueba sin explicarlo.
14. Deja en `04-implementacion.md` el comando exacto `claude mcp add --scope local ...` (con `<ruta-al-repo>`) para que el usuario lo pruebe él mismo en `/mcp`.

**Documentación y entrega**

15. README (`.md` y `.es.md`): sección "MCP server" con "`MCPServer` (antes FastMCP)", transporte stdio, las tres tools, el comando `claude mcp add` y la frase de la decisión 7: por MCP, las citas y el "no sé" dependen del cliente y el servidor entrega los datos para hacerlo. En "Tested live vs. with mocks": "MCP server — live with Claude Code as client"; las métricas de `docs/EVALS.md` no se mezclan con MCP.
16. `docs/explicaciones/fase-5.md` con "Arquitectura y principios en esta fase", la diferencia entre function calling y MCP y preguntas de entrevista.
17. Rama `fase-5-mcp`, commits pequeños como en la decisión 14 y un PR hacia `main`. Al final, en local y en el CI del PR: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` y `uv run lint-imports` en verde. Reporta cuánto tarda `test_mcp_stdio.py` en CI.

## 4. Fuera de alcance

- Tool `ask_copilot` (un LLM llamando a nuestro agente), *resources* MCP y *prompts* MCP.
- Transportes Streamable HTTP y SSE, autenticación y despliegue del servidor.
- `.mcp.json` en el repo, `[project.scripts]` y configuración de Claude Desktop no probada.
- Carga perezosa del `Toolbox`. Si el arranque es demasiado lento para Claude Code incluso con `MCP_TIMEOUT`, se detiene y se reporta (riesgo 1); no se cambia la decisión 6 por cuenta propia.
- Cambios a `SYSTEM_PROMPT`, a las frases de "no sé", a la variante `thinking` y a la advertencia C3 de `estimate_price`.
- Cambios a `RAG_MIN_SCORE`, `RAG_TOP_K`, el modelo de embeddings o `data_docs/`.
- Métricas o evaluaciones nuevas para MCP: la verificación en vivo es cualitativa.
- Cota superior de versión para `mcp` y `anyio_backend` con alcance de sesión.
- Adaptadores OpenAI, Anthropic, Bedrock, Vertex AI y Azure AI Foundry (fase 6). FastAPI, Streamlit, Docker y README final con diagrama y GIF (fase 7).
