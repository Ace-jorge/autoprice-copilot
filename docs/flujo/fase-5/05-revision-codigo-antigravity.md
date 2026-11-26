# Fase 5 — Revisión de código (Antigravity)

> Revisor: Antigravity.
> Rama revisada: `fase-5-mcp` (`ec8e3a6`) contra `main` (`ac5eaf7`), 11 commits.
> Documentos y archivos revisados: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-5/{01-plan,02-revision-antigravity,03-decision,04-implementacion}.md`, `pyproject.toml`, `uv.lock`, `src/autoprice_copilot/tools/{__init__,toolbox,models,langchain_tools}.py`, `src/autoprice_copilot/wiring.py`, `src/autoprice_copilot/agent/prompts.py`, `src/autoprice_copilot/mcp_server/{__init__,server,__main__}.py`, `scripts/check_mcp_server.py`, `tests/{conftest,mcp_stdio_server,test_tools_toolbox,test_mcp_server,test_mcp_stdio,test_mcp_main,test_wiring,test_tools_langchain,test_agent_graph,test_agent_memory}.py`, `README.md`, `README.es.md` y `docs/explicaciones/fase-5.md`.

## Verificación local del revisor

- `uv run ruff check .` → **All checks passed!**
- `uv run ruff format --check .` → **82 files already formatted**
- `uv run lint-imports` → **22 kept, 0 broken**
- Escaneo del diff (`git diff main...HEAD`) buscando secretos y rutas locales (`C:\Users`, `C:/Users`, nombres de usuario, prefijos de llaves): **0 coincidencias**.
- `git diff main...HEAD -- uv.lock`: **0 líneas `-version`** (ninguna dependencia previa cambió de versión).
- Archivos protegidos (`docs/PROYECTO.md`, `CLAUDE.md`, `.claude/`, `.agents/`, `.env.example`, `.github/`): **sin cambios**.
- Pruebas síncronas nuevas y refactorizadas (`test_tools_toolbox.py`, `test_mcp_main.py`, `test_wiring.py`, `test_tools_langchain.py`, `test_agent_graph.py`, `test_agent_memory.py`): **66 passed** con `HF_HUB_OFFLINE=1`.
- *Límite del entorno del revisor:* las pruebas asíncronas con `anyio` (`test_mcp_server.py` y `test_mcp_stdio.py`) se bloquean dentro del sandbox de Windows al iniciar el event loop, y `gh` no puede leer su configuración fuera del workspace. Queda para el coordinador verificar `uv run pytest` completo, los checks del CI y la descripción del PR #5.

La implementación es muy limpia, fiel a `docs/PROYECTO.md` y cumple las instrucciones de `03-decision.md`: `Toolbox` desacopla limpiamente `mcp_server/` de los puertos, `mcp_server/server.py` es corto y legible, el contrato estricto de `import-linter` sobre `mcp_server.server` demuestra que la entrada MCP no llega a LangChain ni por cadenas indirectas, y `04-implementacion.md` reporta con transparencia los hallazgos H1 y H2 sin maquillar resultados.

## Bloqueantes

Ninguno.

No se encontraron violaciones a las reglas de dependencia, riesgos de seguridad, fugas de secretos/rutas locales ni errores funcionales en el código de producción.

## Recomendados

### R1. La prueba de `Toolbox.search_similar_listings` no valida realmente ni `limit` ni `year_window` (`tests/test_tools_toolbox.py:39-50`)

- **Qué está mal:** `test_toolbox_search_similar_listings_uses_configured_limit_and_year_window` busca `first = sample_listings[0]` (`Toyota Camry SE 2019`), que es el **único** Toyota Camry en `tests/fixtures/kagglex_cohort4_sample.csv`. Además, las aserciones son `len(result.listings) <= 1`, `all(listing.year == first.year for listing in result.listings)` y `result.total_matches >= 1`. Con un solo anuncio coincidente, la prueba pasa en verde aunque `Toolbox.search_similar_listings` ignore sus parámetros (por ejemplo, `limit=5, year_window=2`) e incluso si los intercambiara (`limit=0, year_window=1`, que devuelve `listings=[]` y `total_matches=1`, satisfaciendo las tres aserciones).
- **Por qué importa:** Es la única prueba unitaria que verifica el cableado de `similar_listings_limit` y `similar_listings_year_window` dentro de `Toolbox`. Una prueba que no falla cuando los parámetros se ignoran o se invierten no protege contra regresiones.
- **Qué propongo:** Usar en esa prueba 3 anuncios construidos del mismo modelo (por ejemplo, dos de 2019 y uno de 2021) en vez de `sample_listings[0]`, y comprobar:
  1. Con `similar_listings_limit=1, similar_listings_year_window=0`: `result.total_matches == 2`, `len(result.listings) == 1` y `result.listings[0].year == 2019` (el de 2021 queda excluido por la ventana y el segundo de 2019 queda recortado por el límite).
  2. Con `similar_listings_limit=5, similar_listings_year_window=2`: `result.total_matches == 3` y `len(result.listings) == 3`.

## Opcionales

### O1. Incluir `mcp_types` en el contrato que confina el SDK MCP (`pyproject.toml:380-395`)

- **Qué está mal:** `uv add "mcp>=2.3.0"` agrega el paquete hermano `mcp-types` (`mcp_types`). El contrato `"mcp (the MCP SDK) is imported only by mcp_server"` solo prohíbe `"mcp"`.
- **Por qué importa:** Aunque hoy el código importa tipos desde `mcp.types`, un `import mcp_types` accidental en otro módulo pasaría el contrato.
- **Qué propongo:** Ampliar `forbidden_modules = ["mcp", "mcp_types"]` en `pyproject.toml:395`.

### O2. Detalles menores en pruebas (`tests/test_mcp_server.py:36,177` y `tests/test_mcp_stdio.py:41`)

- **Qué está mal:** (a) `test_mcp_instructions_do_not_change_the_system_prompt_version` (`tests/test_mcp_server.py:177`) es una función síncrona dentro de un módulo con `pytestmark = pytest.mark.anyio` (inofensivo en runtime, pero ligeramente confuso). (b) `tests/test_mcp_stdio.py:41` hace `result.content[0].text` directamente en lugar de filtrar bloques `block.type == "text"` como `text_of()` en `tests/test_mcp_server.py:85-86`.
- **Por qué importa:** Consistencia menor; no afecta el comportamiento actual.
- **Qué propongo:** Opcional, solo si se edita la rama por otros cambios.

### O3. Opinión sobre D1, D2 y verificaciones pendientes para el coordinador

- **D1 (Pregunta 2 con servidor `pending`):** Coincido con la recomendación **(a) + (b)** del desarrollador: repetir solo la pregunta 2 para confirmar en vivo `search_similar_listings` de forma directa (sin borrar la primera corrida ni quitar el aviso de limitación del arranque en `-p`). Mantener la carga perezosa fuera de alcance en la fase 5.
- **D2 (Bug "CX-5" ↔ "CX-30 2.5" en `tools/listings.py`):** De acuerdo en no tocarlo en la fase 5 y dejarlo registrado como pendiente conocido de la lógica de fase 2.
- **Verificación del coordinador:** correr `HF_HUB_OFFLINE=1 uv run pytest` completo (incluyendo `test_mcp_server.py` y `test_mcp_stdio.py`), revisar los checks del CI y comprobar que la descripción del PR #5 no tenga rutas locales ni secretos y liste la documentación del flujo.
