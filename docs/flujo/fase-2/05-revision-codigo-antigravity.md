# Fase 2 — Revisión de código (Antigravity)

> Revisor: Antigravity.
> Rama revisada: `fase-2-function-calling` contra `main` (`d77d54a..3a3a7a7`, 18 commits, 36 archivos).
> Documentos consultados: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-2/03-decision.md` (incluido el Anexo A), `docs/flujo/fase-2/04-implementacion.md`, `docs/explicaciones/fase-2.md` y todo el código, pruebas y READMEs del diff.

## Verificación ejecutada localmente

- `uv run ruff check .` → `All checks passed!`
- `uv run ruff format --check .` → `41 files already formatted`
- `uv run lint-imports` → `Contracts: 11 kept, 0 broken.` (`Analyzed 45 files, 85 dependencies.`)
- `uv run pytest -q -W default` → `179 passed in 7.60s` (sin advertencias, sin red ni llaves)
- Búsqueda en `git diff main...HEAD` y en los 18 mensajes de commit (`C:\`, `Users\`, `nvapi-`, `AIza`, `sk-`, `nvidia_deepseek`): sin coincidencias (solo la línea eliminada `-DEFAULT_PROVIDER=nvidia_deepseek` en `.env.example`).
- Archivos protegidos (`CLAUDE.md`, `.agents/`, `.claude/`): sin modificaciones. `docs/PROYECTO.md` solo se tocó en el primer commit (`9bd8cd2`) con el cambio del usuario (DeepSeek → Nemotron), cumpliendo A3.2.

## Resumen general

La implementación es limpia, fiel a `docs/PROYECTO.md` y cumple las instrucciones de `03-decision.md` y su Anexo A:

- **Arquitectura y dependencias:** los 11 contratos de `import-linter` cubren toda la tabla obligatoria de `docs/PROYECTO.md` (adaptadores independientes y aislados de capas superiores, `tools` dependiente solo de puertos, `agent` sin acceso directo a `pricing`, `data`, `wiring` ni proveedores concretos, `tools.{pricing,listings,models}` libres de `langchain_core` para reutilizarse en MCP, y cada SDK confinado a su adaptador). `wiring.py` sigue siendo el único composition root.
- **Esquema y puertos:** `estimate_price` convierte las entradas a `CarFeatures` (aplicando `.strip().lower()` a `fuel_type`) y llama al puerto `PriceModel`; `search_similar_listings` opera solo sobre `CarListing`; `providers/factory.py` carga adaptadores de forma diferida (verificado en subproceso) y devuelve `BaseChatModel`.
- **Errores y configuración:** `Settings` usa `env_ignore_empty=True` y `SecretStr` sin valores de modelo fijos en código; `ToolError`, `ProviderNotConfiguredError` y `ListingsNotAvailableError` dan mensajes claros y accionables; `data_note` es condicional a `USD` (SOLID L/O).
- **Calidad y transparencia:** las funciones son cortas, tipadas y legibles, sin sobre-ingeniería ni código muerto. `04-implementacion.md`, `README.md`, `README.es.md` y `docs/explicaciones/fase-2.md` documentan con honestidad la prueba en vivo (ambas rondas, el cambio de prompt D3, el 4/6 de Nemotron, el 6/6 de Gemini Flash-Lite, el aviso de uso de datos y la limitación C3).

---

## Bloqueantes

Ninguno.

---

## Recomendados

### R1. Evitar que una entrada sin caracteres alfanuméricos (`"---"`, `"?"`) coincida con todos los anuncios en `search_similar_listings`
- **Archivo:** `src/autoprice_copilot/tools/listings.py`, función `search_similar_listings` (líneas 21–30).
- **Qué está mal:** `SimilarListingsInput` valida `make` y `model` con `NonEmptyStr`, lo que acepta cadenas como `"---"`, `"—"` o `"?"`. Sin embargo, `_tokens` extrae únicamente `[a-z0-9]+` y devuelve el conjunto vacío `set()` para esas cadenas. Como en Python `set() <= _tokens(...)` es siempre `True`, una llamada con `model="?"` coincide con **todos** los anuncios de esa marca y ventana de años (y con ambos en signos, con todo el dataset), devolviendo anuncios y una mediana que no corresponden a ningún auto.
- **Por qué importa:** Es un bug lógico concreto que podría devolver precios irrelevantes al LLM si este envía un marcador de dato faltante (el propio dataset original usa `"–"`), contradiciendo el principio de no devolver resultados engañosos.
- **Qué propongo:** Si `not make_tokens or not model_tokens:`, devolver de inmediato `SimilarListingsResult(total_matches=0, median_price=None, currency=None, listings=[])`, y añadir un caso de prueba en `tests/test_tools_listings.py` (por ejemplo `model="---"` → `total_matches == 0`).

### R2. Incluir un bloque no textual en `test_answer_text_ignores_non_text_content_blocks`
- **Archivo:** `tests/test_agent_tool_calling.py`, función `test_answer_text_ignores_non_text_content_blocks` (líneas 126–132).
- **Qué está mal:** El nombre de la prueba indica que verifica que se ignoran bloques que no son de texto (como bloques de razonamiento), pero `blocks = [{"type": "text", "text": "Hola"}]` solo contiene un bloque de tipo `"text"`.
- **Por qué importa:** Tal como está escrita, la prueba no ejercita realmente el filtrado de bloques no textuales en `AIMessage.text` y no detectaría una regresión si cambia el formato o la versión de `langchain-core`.
- **Qué propongo:** Cambiar `blocks` a `[{"type": "thinking", "thinking": "internal"}, {"type": "text", "text": "Hola"}]` manteniendo `assert result.answer == "Hola"`.

### R3. Manejar `response.invalid_tool_calls` en `agent/tool_calling.py` en lugar de devolver `completed=True` con respuesta vacía
- **Archivo:** `src/autoprice_copilot/agent/tool_calling.py`, función `answer_with_tools` (líneas 62–67).
- **Qué está mal:** Cuando un LLM genera JSON malformado en los argumentos de una tool, `langchain-core` deja `response.tool_calls` vacío y llena `response.invalid_tool_calls` (normalmente con `response.text == ""`). La comprobación `if not response.tool_calls:` (línea 64) lo trata como una respuesta final exitosa y devuelve `ToolCallingResult(answer="", ..., completed=True)` sin advertencia.
- **Por qué importa:** El ciclo debe manejar de forma explícita cuando el LLM llama mal a una herramienta o devuelve algo inesperado, en lugar de entregar en silencio una respuesta vacía marcada como completada.
- **Qué propongo:** Si `not response.tool_calls` pero `response.invalid_tool_calls` no está vacío, registrar un `logger.warning` y devolver `ToolCallingResult(answer=INCOMPLETE_ANSWER, tool_calls=records, rounds=rounds, completed=False)` (o devolver un `ToolError("invalid_input", ...)` como `ToolMessage` cuando la llamada inválida incluya `id`), con una prueba en `tests/test_agent_tool_calling.py`.

---

## Opcionales

### O1. Aislar `NVIDIA_BASE_URL` del entorno local en `tests/test_providers.py`
- **Archivo:** `tests/test_providers.py`, constante `CONFIGURED` y `test_nvidia_nim_builds_chatnvidia_from_settings` (líneas 13–19 y 36–47).
- **Qué se puede mejorar:** `CONFIGURED` no fija `nvidia_base_url` ni la fixture `fake_sdks` limpia `NVIDIA_BASE_URL`. Si un desarrollador tuviera `NVIDIA_BASE_URL` exportado en su shell apuntando a otro endpoint, la prueba fallaría en la línea 43.
- **Qué propongo:** Limpiar `NVIDIA_BASE_URL` con `monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)` dentro de `fake_sdks` (o incluirlo en `CONFIGURED`).

### O2. Postura sugerida sobre las dudas 1 y 2 de `04-implementacion.md` para `06-veredicto.md`
- **Referencia:** `docs/flujo/fase-2/04-implementacion.md`, sección 4 (D1) y sección 7 (puntos 1 y 2).
- **Qué propongo:** Ratificar **D1** (`GEMINI_MODEL_ID=gemini-3.5-flash-lite`, dado que `gemini-3.8-flash` devolvió 503/timeout y Flash-Lite era la alternativa ya prevista en el plan y aceptada en la duda 4 de `03-decision.md`) y aprobar la opción **(a)** del punto 2 (mantener `enable_thinking: False` en `providers/nvidia_nim.py` y evaluar el *trade-off* precisión/latencia con datos en la fase 4, sin adelantar configuración fuera de alcance).

### O3. Confirmar en GitHub la descripción del PR y el estado del CI
- **Contexto:** Desde este entorno local `gh pr view` no puede acceder a la configuración de GitHub CLI fuera del workspace, por lo que no fue posible inspeccionar directamente el cuerpo del PR ni los checks remotos de GitHub Actions sobre `3a3a7a7`.
- **Qué propongo:** Que el coordinador confirme con `gh pr view` y `gh pr checks` que la descripción del PR no contiene rutas locales ni secretos y que ambos jobs (Python 3.11 y 3.12) están en verde antes del merge.


---

## Ronda 2

> Revisor: Antigravity.
> Cambios revisados: `3a3a7a7..4f3d698` (`git diff 3a3a7a7..HEAD`, 4 commits, 9 archivos) sobre la rama `fase-2-function-calling`.
> Documentos consultados: `docs/flujo/fase-2/06-veredicto.md` (ronda 1), `docs/flujo/fase-2/04-implementacion.md` (sección "Correcciones (ronda 2)"), `docs/explicaciones/fase-2.md`, `src/autoprice_copilot/tools/listings.py`, `src/autoprice_copilot/agent/tool_calling.py`, `tests/test_tools_listings.py`, `tests/test_agent_tool_calling.py` y `tests/test_providers.py`.

### Verificación ejecutada localmente

- `uv run ruff check .` → `All checks passed!`
- `uv run ruff format --check .` → `41 files already formatted`
- `uv run lint-imports` → `Contracts: 11 kept, 0 broken.` (`Analyzed 45 files, 85 dependencies.`)
- `uv run pytest -q -W default` → `183 passed in 16.61s` (sin advertencias, sin red ni llaves)
- Búsqueda de secretos, rutas locales y nombre viejo (`C:\`, `Users\`, `nvapi-`, `AIza`, `sk-`, `nvidia_deepseek`) en `git diff 3a3a7a7..HEAD -- src tests docs/explicaciones/`: sin coincidencias. Ningún archivo protegido modificado.

### Confirmación de las instrucciones de `06-veredicto.md` (ronda 1)

1. **`tools/listings.py` (R1):** `search_similar_listings` devuelve de inmediato `SimilarListingsResult(total_matches=0, median_price=None, currency=None, listings=[])` cuando `make_tokens` o `model_tokens` están vacíos (líneas 24–26). `tests/test_tools_listings.py` añade `test_input_without_letters_or_digits_matches_nothing` con los casos `("Toyota", "---")` y `("?", "?")`. Cumplida.
2. **`agent/tool_calling.py` (R3 y C1):** `INCOMPLETE_ANSWER` pasa a ser un texto genérico (línea 28); cuando `not response.tool_calls`, si `response.invalid_tool_calls` o `not response.text.strip()` se registra un `logger.warning` con el motivo y se devuelve `_incomplete(records, rounds)` con `completed=False` (líneas 63–71). `tests/test_agent_tool_calling.py` cubre `invalid_tool_calls` (1 llamada al modelo), respuesta vacía sin tools y mantiene la prueba de `MAX_TOOL_ROUNDS` (4 llamadas). Cumplida.
3. **`test_answer_text_ignores_non_text_content_blocks` (R2):** incluye ahora `{"type": "thinking", "thinking": "internal"}` antes de `{"type": "text", "text": "Hola"}` (línea 159). Cumplida.
4. **`tests/test_providers.py` (O1):** la fixture `fake_sdks` limpia `NVIDIA_BASE_URL` con `monkeypatch.delenv("NVIDIA_BASE_URL", raising=False)` (línea 32). Cumplida.
5. **Alcance y documentación (instrucciones 5, 6 y 8):** solo se modificaron `tools/listings.py` y `agent/tool_calling.py` en `src/`; `docs/explicaciones/fase-2.md` se actualizó para mantenerse fiel al código; `05-revision-codigo-antigravity.md` (ronda 1) y `06-veredicto.md` entraron al PR intactos en `4f3d698`; y `04-implementacion.md` agrega la sección "Correcciones (ronda 2)" sin borrar la ronda 1. Cumplida.

### Bloqueantes

Ninguno.

### Recomendados

Ninguno.

### Opcionales

Ninguno. (Solo confirmar en GitHub con `gh pr view` y `gh pr checks` la descripción actualizada del PR #2 y que el CI de `4f3d698` está en verde en Python 3.11 y 3.12 antes del merge.)
