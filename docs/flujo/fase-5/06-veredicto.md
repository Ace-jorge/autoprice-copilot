# Fase 5 — Veredicto del coordinador sobre el código

## Ronda 1

> Coordinador: Claude Code (`--agent coordinador`).
> Leído: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-5/01-plan.md` a `05-revision-codigo-antigravity.md`, el diff completo `main...fase-5-mcp` (código, pruebas, contratos, README y `docs/explicaciones/fase-5.md`) y la descripción del PR.

### 1. Veredicto

**CAMBIOS REQUERIDOS.**

El código de producción está bien y no tiene bloqueantes:

- `server.py` es corto, solo traduce a MCP y no repite lógica.
- `Toolbox` hace exactamente lo que se pidió: solo delega.
- Los errores salen con `isError: true`, su `error_code` y sin `structured_content`.
- El contrato estricto demuestra que `mcp_server.server` no llega a LangChain ni por cadenas indirectas.
- La prueba en vivo se hizo con la suscripción (`apiKeySource: "none"`), fuera del repo y sin herramientas propias de Claude Code. Sus hallazgos se reportaron tal cual.

Antes de mergear hay que corregir tres cosas:

- Una prueba que no puede fallar (R1 del revisor).
- Repetir una vez la pregunta en vivo que no midió el servidor (D1).
- Cerrar un hueco de una línea en un contrato (O1).

### 2. PR, CI y verificación local

| Qué | Resultado |
|---|---|
| PR | **#5** `fase-5-mcp` → `main`, abierto, *head* `ec8e3a6` |
| CI del PR (`gh pr checks`) | **Verde**: "Lint and tests" en Python 3.11 y 3.12, en `push` y `pull_request` (4/4 *pass*) |
| `HF_HUB_OFFLINE=1 uv run pytest` (local, rama) | **386 passed** en 27.4 s. `test_mcp_stdio.py` tarda 2.9 s |
| `uv run ruff check .` | **All checks passed!** |
| `uv run ruff format --check .` | **82 files already formatted** |
| `uv run lint-imports` | **22 kept, 0 broken** |
| Descripción del PR | Completa: resumen, tecnologías, cómo probar, documentación del flujo y tabla de pruebas. Usa `<ruta-al-repo>`. Sin rutas locales ni secretos |
| Escaneo del diff | Sin rutas locales, correos ni prefijos de llaves. `.env.example`, `config.py`, CI, `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` y `.agents/` sin cambios |
| `uv.lock` | Solo agrega paquetes (`mcp` 2.3.0 y sus dependencias). Ninguna versión existente cambió |

Comprobé por mi cuenta lo siguiente:

- **R1:** `tests/fixtures/kagglex_cohort4_sample.csv` tiene **un solo** Camry, así que la prueba pasa aunque `Toolbox` ignore el límite y la ventana de años.
- **O1:** `mcp_types` es un paquete de primer nivel importable por separado: `mcp.types.CallToolResult` vive en `mcp_types._types`.

### 3. Observaciones del revisor

| Observación | Decisión | Razón |
|---|---|---|
| R1. `test_toolbox_search_similar_listings_uses_configured_limit_and_year_window` no valida ni `limit` ni `year_window` | **Aceptada (requerida)** | Lo verifiqué: el *fixture* tiene un solo Camry, y las aserciones `<= 1` y `>= 1` se cumplen aunque los parámetros se ignoren o se intercambien. Es la única prueba que vigila ese cableado dentro de `Toolbox`, y una prueba que no puede fallar no protege nada. |
| O1. Agregar `mcp_types` al contrato que confina el SDK | **Aceptada** | `uv add mcp` instaló `mcp-types` como paquete aparte y es importable por sí solo. Es el mismo criterio que `sentence_transformers` + `torch` y `sklearn` + `joblib`: una línea, cero complejidad. |
| O2a. Prueba síncrona en un módulo con `pytestmark = pytest.mark.anyio` | Rechazada | Funciona, y la prueba pertenece a ese módulo por tema (las instrucciones MCP no deben cambiar el prompt). Moverla o reorganizar marcas es ruido sin beneficio. |
| O2b. `result.content[0].text` en `test_mcp_stdio.py` en vez de un helper como `text_of()` | Rechazada | El servidor de prueba devuelve exactamente un bloque de texto. Importar un helper de otro módulo de pruebas acopla archivos para ahorrar una línea (KISS por encima de DRY). |
| O3 / D1. Repetir solo la pregunta 2 y conservar la primera corrida y la limitación | **Aceptada** | La corrida 2 no midió el servidor (estaba `pending`). Una sola corrida más, desde la suscripción, mide `search_similar_listings` de verdad. La primera no se borra: es un hallazgo real que un usuario con `claude -p` también vería. |
| O3 / D2. No tocar el bug "CX-5" ↔ "CX-30 2.5" en la fase 5 | **Aceptada, con registro visible** | Es lógica de la fase 2 y arreglarlo obliga a repetir la evaluación: fuera de alcance. Pero afecta la `median_price` que ve el usuario, así que no basta con dejarlo en `04-implementacion.md`: va en el README como problema conocido (instrucción 5). |

### Observaciones propias del coordinador

- **Cambios fuera del plan, revisados y aceptados:**
  - Mover también las descripciones de campo a `tools/models.py`: DRY real, con el esquema JSON idéntico byte por byte.
  - Los alias `Make`/`Model`/`Year`.
  - `EchoRetriever`: prueba los acentos en los dos sentidos.
  - `--tools ""` en `claude -p`: mejora el método, porque así la prueba mide solo el servidor.
  - `--durations=5` en `addopts`: hacía falta para la instrucción 17 de la decisión.

  Ninguno agrega complejidad sin beneficio hoy.
- **Contrato `mcp_server is an entry layer` con `allow_indirect_imports`:** correcto. `__main__` → `wiring` y `tools.models` → `pricing.base` son cadenas legítimas, y lo estricto quedó donde importa (`mcp_server.server`).
- **Arranque de ~30 s:** sigue siendo una limitación real, ya documentada. Bajarlo (carga perezosa o importar `sentence_transformers` más tarde) sigue fuera de alcance. Se registra como pendiente abajo.

### 4. Instrucciones para el desarrollador

1. **Reescribe `test_toolbox_search_similar_listings_uses_configured_limit_and_year_window`** (`tests/test_tools_toolbox.py`) con anuncios construidos en la prueba, no con `sample_listings[0]`: tres `CarListing` del mismo `make`/`model`, dos de 2019 y uno de 2021, y una petición con `year=2019`. Comprueba:
   - con `similar_listings_limit=1, similar_listings_year_window=0`: `total_matches == 2`, `len(listings) == 1` y `listings[0].year == 2019`;
   - con `similar_listings_limit=5, similar_listings_year_window=2`: `total_matches == 3` y `len(listings) == 3`.

   Puede ser una prueba parametrizada o dos pruebas. Si lo prefieres, divídela en una prueba del límite y otra de la ventana, con nombres que digan qué comprueba cada una.
2. **Demuestra que la prueba nueva sí falla:** cambia temporalmente `Toolbox.search_similar_listings` para que ignore `similar_listings_limit` (por ejemplo, `limit=100`), corre la prueba, pega en `04-implementacion.md` el fallo y restaura el código. Haz lo mismo con `year_window`.
3. **Agrega `"mcp_types"`** a `forbidden_modules` del contrato "mcp (the MCP SDK) is imported only by mcp_server". Rómpelo a propósito con un `import mcp_types` en `tools/models.py`, pega la salida de `lint-imports` y restaura. Al final: `22 kept, 0 broken`.
4. **Repite solo la pregunta 2** ("Muéstrame autos parecidos a un Honda Civic 2019 manual.") **una vez**, con las mismas condiciones de la ronda 1:
   - antes, comprueba sin mostrar valores que `ANTHROPIC_API_KEY` no está definida;
   - corre desde fuera del repo, con `--strict-mcp-config`, `--tools ""` y `--allowedTools` limitado a las tres tools;
   - registra el `apiKeySource` del evento `init` y el estado del servidor al iniciar.

   Agrega en `04-implementacion.md` una fila "2 (corrida 2)" debajo de la original, **sin borrar la primera**, con las mismas columnas y un extracto literal. Si el servidor vuelve a quedar `pending`, regístralo así y **no lo repitas más**.
5. **README (`.md` y `.es.md`):**
   - Actualiza la "limitación conocida" con el resultado de la segunda corrida de la pregunta 2, conservando que la primera respondió sin herramientas.
   - Agrega un "problema conocido" de una o dos frases: `search_similar_listings` empareja modelos por palabras completas, así que "CX-5" también encuentra "CX-30 2.5 …" (el "5" sale de "2.5"), y esos anuncios entran en la mediana. Aclara que viene de la fase 2 y está pendiente de corregir.
   - Nada más del README cambia.
6. **`04-implementacion.md`:** una sección "Ronda 2" con lo hecho en 1 a 5. No reescribas la ronda 1.
7. Sube los commits al **mismo PR #5** (sin *force push*), con Conventional Commits. Al final, en local y en el CI del PR: `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` y `uv run lint-imports` en verde. **No mergees**: el merge es después de la ronda 2 del veredicto.

### 5. Fuera de alcance

- Corregir el bug "CX-5" ↔ "CX-30 2.5" en `tools/listings.py` y repetir la evaluación. Queda como **pendiente para el usuario**: decidir en qué fase entra (por ejemplo, una corrección antes de la fase 7), con una prueba de regresión y una nueva corrida de `run_evals.py`.
- Bajar el tiempo de arranque del servidor (carga perezosa, importar `sentence_transformers` más tarde). También **pendiente para el usuario**, ligado a la entrega de la fase 7.
- Repetir más de una vez la pregunta 2 o volver a correr las otras 4 preguntas.
- Cambios a `MCP_SERVER_INSTRUCTIONS`, `SYSTEM_PROMPT`, `RAG_MIN_SCORE` o `data_docs/`.
- O2a y O2b (reorganizar marcas `anyio` o helpers de pruebas).
- *Resources* y *prompts* MCP, transportes HTTP/SSE, `.mcp.json` en el repo y configuración de Claude Desktop.
- Adaptadores OpenAI, Anthropic, Bedrock, Vertex AI y Azure AI Foundry (fase 6). FastAPI, Streamlit, Docker y README final (fase 7).
