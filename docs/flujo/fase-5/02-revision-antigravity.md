# Fase 5 — Revisión del plan (Antigravity)

> Revisor: Antigravity.
> Documentos y código revisados: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-5/01-plan.md`, `pyproject.toml`, `src/autoprice_copilot/wiring.py`, `src/autoprice_copilot/config.py`, `src/autoprice_copilot/schema.py`, `src/autoprice_copilot/tools/{__init__,models,pricing,listings,docs,langchain_tools}.py`, `src/autoprice_copilot/agent/{__init__,prompts}.py`, `src/autoprice_copilot/rag/{embeddings,chroma_store}.py` y `tests/{conftest,fakes,test_tools_langchain,test_wiring}.py`.

El plan está bien acotado a la fase 5, cumple las restricciones de `docs/PROYECTO.md` (costo cero, pruebas offline, esquema `CarFeatures`/`CarListing` intacto, puertos y adaptadores con composición en `wiring.py`, y transparencia sobre los límites de citas/"no sé" en MCP) y verificó previamente el SDK `mcp` 2.x en un entorno temporal.

## Bloqueantes

Ninguno.

No hay violaciones a las reglas de dependencia de `docs/PROYECTO.md` ni problemas de alcance o diseño que impidan aprobar el plan. Las decisiones con criterio del proyecto (`mcp` 2.x vs `1.x` y el refactor de `Toolbox`) están bien planteadas como dudas explícitas para el coordinador.

## Recomendados

### R1. Endurecer los contratos de `import-linter` sobre `mcp_server.server` y completar el de `langgraph` (`01-plan.md`, Decisión 11, puntos 3 y 6)

- **Qué está mal:** El punto 3 prohíbe que `mcp_server/` importe `langchain_core` ni `langgraph` *directamente* (requiere `allow_indirect_imports = true` porque `mcp_server/__main__.py` importa `wiring.py`, que a su vez importa ambos). Aplicado a todo el paquete `mcp_server`, ese contrato **no impediría** que `mcp_server/server.py` importara `tools.langchain_tools` o `agent.copilot`, contradiciendo su propio objetivo ("demuestra que la entrada MCP no depende de LangChain"). Además, el punto 6 omite agregar `autoprice_copilot.mcp_server` a `source_modules` del contrato existente `"langgraph is imported directly only by the agent"` (`pyproject.toml:272-287`).
- **Por qué importa:** Sin bloquear importaciones indirectas desde `mcp_server.server`, un acoplamiento accidental a LangChain o LangGraph dentro del servidor pasaría `uv run lint-imports` en verde. Y omitir `mcp_server` en el contrato existente de `langgraph` rompe la consistencia con los demás contratos de confinamiento de librerías.
- **Qué propongo:**
  1. Definir el contrato de `langchain_core` y `langgraph` con `source_modules = ["autoprice_copilot.mcp_server.server"]` **sin** `allow_indirect_imports` (es posible porque `server.py` solo importa `tools.toolbox`, `tools.models`, `agent.prompts`, `schema` y `mcp`, y `agent/__init__.py` no importa `langgraph`).
  2. Agregar `autoprice_copilot.mcp_server` a `source_modules` del contrato existente `"langgraph is imported directly only by the agent"` en `pyproject.toml:275-285`.
  3. Confirmar explícitamente que los contratos nuevos #4 (`mcp` solo en `mcp_server`) y #5 (ningún módulo de `src/` importa `mcp_server`) van **sin** `allow_indirect_imports`.

### R2. Explicitar la captura de `ValidationError` en `mcp_server/server.py` y cubrir `search_docs` con `query` en blanco (`01-plan.md`, Decisiones 4 y 5, Plan de pruebas)

- **Qué está mal:** En `tools/pricing.py:18-21`, `estimate_price()` atrapa `ValidationError` al construir `CarFeatures` y devuelve `ToolError`. En cambio, `tools/listings.py:14` y `tools/docs.py:16` reciben modelos ya validados (`SimilarListingsInput`, `SearchDocsInput`). El plan no indica cómo `mcp_server/server.py` capturará `ValidationError` al instanciar esos modelos de entrada, y en `tests/test_mcp_server.py` falta un caso para `search_docs` con `query` vacío o solo espacios (`"  "`). Tampoco indica verificar que en los errores `structured_content` sea `None` (prometido en Decisión 5).
- **Por qué importa:** Si el wrapper MCP construye `SimilarListingsInput(...)` o `SearchDocsInput(...)` sin capturar `ValidationError`, Pydantic lanzará una excepción que el SDK transformará en un error genérico sin `error_code: "invalid_input"`. Sin la prueba de `search_docs`, ese fallo en una de las tres tools podría pasar inadvertido.
- **Qué propongo:** Usar un pequeño helper en `mcp_server/server.py` (junto a `_to_call_result`) que valide el modelo de entrada atrapando `ValidationError` y devuelva `CallToolResult(is_error=True)` con `ToolError.from_validation_error(error)` y `structured_content=None`. Añadir `test_search_docs_with_blank_query_returns_invalid_input_error` en `tests/test_mcp_server.py` y comprobar `structured_content is None` en las pruebas de error de negocio.

### R3. Precisar qué compara `test_input_schemas_match_pydantic_input_models` frente a restricciones omitidas (`01-plan.md`, Decisión 4 y Plan de pruebas)

- **Qué está mal:** La Decisión 4 decide acertadamente no repetir `ge=MIN_YEAR`, `ge=0` ni `NonEmptyStr` (`minLength: 1`) en las firmas MCP para mantener una sola fuente de verdad en los modelos de `tools/models.py`. Sin embargo, `SimilarListingsInput.model_json_schema()` y `SearchDocsInput.model_json_schema()` **sí incluyen** `minimum` y `minLength` (incluido dentro de `anyOf` en `mileage_km`), mientras que los esquemas generados desde la firma MCP sin restricciones no los tendrán. El plan de pruebas dice que compara "nombres, `required`, tipos y descripciones" sin aclarar esta diferencia esperada.
- **Por qué importa:** Dejarlo explícito evita sorpresas al escribir la prueba y documenta qué parte del esquema JSON debe coincidir exactamente entre function calling y MCP.
- **Qué propongo:** Indicar que `test_input_schemas_match_pydantic_input_models` compara nombres de propiedades, `required`, `description`, `enum` y tipos base (ignorando `minimum` y `minLength` por diseño) con un comentario breve que explique el porqué.

### R4. Aislar `SETTINGS_ENV_VARS` en `tests/test_mcp_main.py` y probar UTF-8/acentos en `tests/test_mcp_stdio.py` (`01-plan.md`, Plan de pruebas)

- **Qué está mal:** (a) `tests/test_mcp_main.py` ejecuta `main()`, que llama a `Settings()`, pero el plan no contempla limpiar `SETTINGS_ENV_VARS`. (b) `tests/test_mcp_stdio.py` no indica probar texto con acentos a través del subproceso stdio.
- **Por qué importa:** (a) Como se comprobó en la fase 4 (R1), una variable vieja en la terminal (por ejemplo `DEFAULT_PROVIDER=nvidia_nim` sin `FALLBACK_PROVIDER`) hace fallar `Settings()` en `config.py:74-82` aunque el servidor MCP no use ningún LLM. (b) En Windows, las tuberías stdio pueden usar `cp1252` si algo fallara en el manejo UTF-8 del SDK; validarlo en `test_mcp_stdio.py` blinda la afirmación de la tabla de verificación en Windows y en CI.
- **Qué propongo:** Reutilizar `SETTINGS_ENV_VARS` de `tests/fakes.py` en un fixture `autouse` dentro de `tests/test_mcp_main.py` (igual que `tests/test_wiring.py:35-39`), y en `tests/test_mcp_stdio.py` llamar a `search_docs` con una consulta con acentos (p. ej. `"¿Qué reviso en el REPUVE?"`) comprobando acentos en la respuesta.

### R5. Corregir la premisa de Duda 1 sobre `mcp<2` (y respaldo a `mcp>=2.3.0`) (`01-plan.md`, Decisión 1 y Duda 1)

- **Qué está mal:** La Duda 1 dice: *"Si el coordinador prefiere el nombre literal, uso `mcp>=1.30,<2`, y el resto del plan no cambia salvo el import."* Entre `mcp` 1.x y 2.x no solo cambió el nombre `FastMCP` → `MCPServer`: las pruebas en memoria (`mcp.Client(server)`), la anotación `Annotated[CallToolResult, Model]` y nombres de campos (`is_error`/`structured_content` vs `isError`/`structuredContent`) tienen diferencias entre ramas.
- **Por qué importa:** El coordinador necesita conocer el costo real de elegir `1.x` antes de decidir.
- **Qué propongo:** Respaldo la recomendación del desarrollador de usar `mcp>=2.3.0` (`MCPServer`, antes `FastMCP`), porque cumple el espíritu de `docs/PROYECTO.md` (SDK oficial `mcp` con su API de alto nivel) y evita empezar en una rama anterior. Si el coordinador optara por `mcp<2`, dejar anotado que requiere re-verificar la API de cliente en memoria, `CallToolResult` y `outputSchema` en `1.30` antes de implementar.

### R6. Incluir el comportamiento ante errores y `total_matches = 0` en `MCP_SERVER_INSTRUCTIONS` (`01-plan.md`, Decisión 7)

- **Qué está mal:** La Decisión 7 enumera las reglas de `MCP_SERVER_INSTRUCTIONS` (monedas, citas, `found=false`, `data_note`, pedir datos faltantes), pero no menciona qué debe hacer el cliente cuando una tool devuelve error (`isError=true`) o `total_matches=0`.
- **Por qué importa:** `docs/PROYECTO.md` ("Calidad de respuestas") exige que, si las tools fallan, el asistente lo diga y no invente precios ni especificaciones. `SYSTEM_PROMPT` (`src/autoprice_copilot/agent/prompts.py:29-30`) sí tiene esta regla; mantenerla también en `MCP_SERVER_INSTRUCTIONS` alinea las dos entradas.
- **Qué propongo:** Añadir una línea breve a `MCP_SERVER_INSTRUCTIONS` indicando que, ante un error de herramienta o `total_matches = 0`, se informe al usuario sin completar con cifras propias.

## Opcionales

### O1. Usar `sys.executable` en `scripts/check_mcp_server.py` y `HF_HUB_OFFLINE=1` en el `--mcp-config` temporal (`01-plan.md`, Decisiones 9 y 10)

- **Qué está mal:** El plan no aclara si `scripts/check_mcp_server.py` lanza el subproceso con `sys.executable` ni si el `--mcp-config` temporal de `claude -p` incluye `HF_HUB_OFFLINE=1` (que sí incluye el comando `claude mcp add` del punto 3).
- **Por qué importa:** En Windows, usar `"python"` puede invocar un intérprete fuera del entorno virtual de `uv`, y omitir `HF_HUB_OFFLINE=1` en la verificación en vivo puede añadir latencia innecesaria al arranque.
- **Qué propongo:** Pasar `sys.executable` en `StdioServerParameters` dentro de `scripts/check_mcp_server.py` y poner `HF_HUB_OFFLINE=1` en el `env` del `--mcp-config` temporal de `claude -p`.

### O2. Fijar `scope="session"` en el fixture `anyio_backend` (`01-plan.md`, Decisión 12)

- **Qué está mal:** El plan no indica el alcance del fixture `anyio_backend` en `tests/conftest.py`.
- **Por qué importa:** Con `scope="session"` funciona con pruebas y fixtures asíncronos de cualquier alcance (evitando `ScopeMismatch` en fases futuras como la API en fase 7).
- **Qué propongo:** Declarar `@pytest.fixture(scope="session") def anyio_backend() -> str: return "asyncio"` en `tests/conftest.py`.

### O3. Opinión sobre las dudas 2, 3 y 4 para el coordinador

- **Duda 2 (Claude Desktop):** De acuerdo en probar solo con Claude Code y no documentar configuraciones no probadas.
- **Duda 3 (`claude -p`):** De acuerdo; 5 preguntas en vivo más una prueba del usuario cubren bien la verificación cualitativa sin salir de costo cero.
- **Duda 4 (`Toolbox`):** A favor. Un `@dataclass(frozen=True)` en `tools/toolbox.py` es la alternativa más simple (KISS) que cumple estrictamente la tabla de dependencias (`mcp_server/` no importa `pricing/` ni `rag/`), evita reexportar puertos y deja preparado el composition root para `api/` en la fase 7.
