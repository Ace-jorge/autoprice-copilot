# Fase 4 — Revisión de código (Antigravity)

> Revisor: Antigravity. Rama revisada: `fase-4-agente` (cabeza `54d99af`, 14 commits sobre `main`).
> Documentos revisados: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-4/03-decision.md`, `docs/flujo/fase-4/04-implementacion.md`, el diff completo contra `main` (`src/`, `scripts/`, `evals/`, `tests/`, `pyproject.toml`, `.env.example`, `docs/EVALS.md`, `docs/explicaciones/fase-4.md`, `README.md`, `README.es.md`).

## Verificación local ejecutada

- `HF_HUB_OFFLINE=1 uv run pytest` → **346 passed** (en 45.69 s, sin internet ni llaves).
- `uv run ruff check .` → **All checks passed!**
- `uv run ruff format --check .` → **72 files already formatted**.
- `uv run lint-imports` → **17 kept, 0 broken** (incluidos los 4 contratos nuevos y los 6 contratos existentes ampliados con `evals` y `providers.errors`).
- Reproducibilidad de `docs/EVALS.md`: regeneré `render_report` en memoria desde `evals/results/*.jsonl` y coincide byte a byte con la sección automática de `docs/EVALS.md`.
- Secretos, rutas locales, telemetría y archivos protegidos:
  - `git grep` sobre `evals/results/`, `src/`, `scripts/`, `README*`, `docs/EVALS.md`, `docs/explicaciones/fase-4.md` y los 14 mensajes de commit (`nvapi-`, `AIza`, `api_key`, `C:/Users`, `C:\Users`, `LANGSMITH`, `LANGCHAIN_TRACING`): **sin coincidencias**.
  - `git grep "print(" -- src/`: **sin coincidencias** (solo `logging` en `src/`).
  - `git diff --name-only main...HEAD -- docs/PROYECTO.md CLAUDE.md .claude .agents`: **vacío**.

La implementación es limpia, fiel a las 21 instrucciones de `03-decision.md` y mantiene el diseño hexagonal ligero, el costo cero y la honestidad metodológica de la evaluación. **No hay bloqueantes.** Dejo **4 recomendados** (pequeños y verificados) y **4 opcionales**.

---

## Bloqueantes

Ninguno.

---

## Recomendados

### R1. `tests/test_providers.py` falla 12/12 si `DEFAULT_PROVIDER=nvidia_nim` está exportada en la terminal
- **Qué está mal:** `tests/test_providers.py:29-34` solo borra `NVIDIA_BASE_URL` en el fixture `fake_sdks`, en lugar de aislar las pruebas borrando `SETTINGS_ENV_VARS` (como sí hacen `tests/test_config.py` y `tests/test_wiring.py`). Con el cambio de `DEFAULT_PROVIDER=gemini` y `FALLBACK_PROVIDER=nvidia_nim` por defecto, corrí `$env:DEFAULT_PROVIDER = "nvidia_nim"; uv run pytest tests/test_providers.py` y **fallaron las 12 pruebas** (incluido el subproceso de `test_requesting_gemini_does_not_load_the_nvidia_sdk`) con `ValidationError: FALLBACK_PROVIDER cannot be the same as DEFAULT_PROVIDER`. Lo mismo aplica a `LLM_TIMEOUT_SECONDS` o `NVIDIA_ENABLE_THINKING` en el shell (y en menor grado a `tests/test_evals_records.py:24-31`, que tampoco limpia `SETTINGS_ENV_VARS`).
- **Por qué importa:** Es el mismo tipo de falla ambiental que se corrigió en `test_wiring.py` en la fase 3, pero aquí es especialmente probable porque `DEFAULT_PROVIDER=nvidia_nim` era justo el valor anterior del proyecto.
- **Qué propongo:** Agregar en `tests/test_providers.py` (y en `tests/test_evals_records.py`) un fixture `autouse` `clean_env` que borre `SETTINGS_ENV_VARS` con `monkeypatch.delenv(..., raising=False)`, reutilizando la lista de `tests/fakes.py` (DRY). En `test_requesting_gemini_does_not_load_the_nvidia_sdk` (`tests/test_providers.py:125`), el `clean_env` del proceso padre ya limpia el entorno que hereda `subprocess.run`.

### R2. `group_by_column` valida `system_prompt_version` dentro de cada columna, pero no entre columnas
- **Qué está mal:** En `src/autoprice_copilot/evals/report.py:33-43`, `group_by_column` comprueba que una misma columna no mezcle distintos `model_id` ni distintos `system_prompt_version`. Sin embargo, si `gemini.jsonl` se corriera con un prompt (`v1`) y `nvidia_nim.jsonl` con otro (`v2`), `render_report` los compararía lado a lado sin lanzar `ReportError`. (En los JSONL actuales ambos tienen `c261f27c47a9`, así que el reporte de hoy es válido.)
- **Por qué importa:** `docs/PROYECTO.md` exige evaluar ambos proveedores con **el mismo prompt de sistema**, y el plan (`01-plan.md`, línea 198) prometió que el reporte se niega a mezclar versiones de prompt distintas.
- **Qué propongo:** Validar también al nivel de toda la corrida en `group_by_column` (o en `render_report`) que `{record.config.system_prompt_version for record in records}` tenga como máximo 1 valor, y agregar una prueba en `tests/test_evals_report.py` con dos columnas y distinta `system_prompt_version`.

### R3. `InvalidToolCall` con `error=None` y sin `id` se clasificaría como llamada válida en `scoring.py`
- **Qué está mal:** En `src/autoprice_copilot/agent/copilot.py:138-145`, `tool_call_records` construye `ToolCallRecord` para `message.invalid_tool_calls` con `parse_error=call.get("error")`. En LangChain, `InvalidToolCall` tipa `error: str | None`. Si llegara una llamada inválida con `error=None` e `id=None` (`output=None`), `src/autoprice_copilot/evals/scoring.py:92-97` (`call_is_invalid`) vería `parse_error is None` y `output is None`, devolviendo `False` (llamada válida).
- **Por qué importa:** `src/autoprice_copilot/agent/graph.py:239` ya protege exactamente ese caso con `call.get("error") or "invalid JSON"`; dejar `copilot.py` sin el mismo respaldo introduce una inconsistencia sutil en la métrica de argumentos válidos.
- **Qué propongo:** En `src/autoprice_copilot/agent/copilot.py:142`, usar `parse_error=call.get("error") or "invalid JSON"`, igual que en `graph.py:239`.

### R4. Conteo en la sección "Correcciones manuales" de `docs/EVALS.md` y redacción en `README`
- **Qué está mal:** Dos detalles fácticos menores en la documentación de resultados:
  1. `docs/EVALS.md:403` dice `"Revisé a mano los 16 turnos que marcó la detección automática de 'no sé' (lista completa arriba, en 'Turnos para revisión manual')"` y la línea 414 dice `"Los otros 12 turnos marcados"` (4 + 12 = 16). Pero en "Turnos para revisión manual" (líneas 103–329) los dos candidatos tienen **15** turnos marcados (5 de `gemini` + 10 de `nvidia_nim`; `nvidia_nim-thinking` suma 7 aparte que no se corrigieron). En el listado de líneas 416–419, la cuarta viñeta (`no-se-fin-vocho`, rep 1 de NVIDIA) no fue marcada por la heurística, mientras que las otras tres suman 5 + 3 + 3 = **11** (+ 4 corregidos = 15).
  2. `README.md:87` y `README.es.md:87` dicen que Nemotron inventó año y kilometraje `"once"` / `"una vez"`, cuando en `docs/EVALS.md:429` ocurrió en **las 3 repeticiones** de ese caso (1 caso, 3/3 repeticiones).
- **Por qué importa:** El dueño del proyecto usará `docs/EVALS.md` y el `README` para defender la evaluación en entrevistas; conviene que las cuentas cuadren exactamente con las tablas.
- **Qué propongo:** Ajustar en `docs/EVALS.md:403,414-419` a **15 turnos marcados** de los dos candidatos (4 corregidos + 11 confirmados, moviendo el apunte sobre `no-se-fin-vocho` rep 1 como observación adicional aparte) y precisar en `README.md:87` / `README.es.md:87` `"in one case (all 3 repetitions)"` / `"en un caso (las 3 repeticiones)"`.

---

## Opcionales

### O1. Espacio final sobrante en `evals/scoring.py:normalize`
- **Qué está mal:** `src/autoprice_copilot/evals/scoring.py:61-65` devuelve `" ".join(without_accents.split()) + " "`, contradiciendo su propio docstring (`"No encontré" -> "no encontre"`) y obligando a llamar `.strip()` en la línea 320.
- **Por qué importa:** Detalle de claridad y principio de mínima sorpresa.
- **Qué propongo:** Quitar `+ " "` en `normalize` y simplificar `.strip()` en la línea 320 (verificando que las 35 pruebas de `test_evals_scoring.py` sigan en verde).

### O2. `wiring.build_agent(..., providers=[])` cae silenciosamente al valor por defecto
- **Qué está mal:** En `src/autoprice_copilot/wiring.py:105`, `names = list(providers) if providers else default_providers(settings)` trata una lista vacía explícita `[]` igual que `None`.
- **Por qué importa:** Si un caller pasara por error una lista vacía filtrada, terminaría construyendo los proveedores por defecto en lugar de fallar explícitamente.
- **Qué propongo:** Usar `if providers is not None:` y lanzar `ValueError("At least one provider is required")` si `not names`.

### O3. Docstring de `AgentState` en `src/autoprice_copilot/agent/graph.py:73`
- **Qué está mal:** Dice `"and the nodes overwrite them"`, pero `call_llm` en realidad **acumula** `attempts` dentro del turno (`[*state["attempts"], *attempts]`, líneas 106 y 109), exactamente como pidió B1.
- **Por qué importa:** Mantener comentarios y docstrings fieles al código real.
- **Qué propongo:** Precisar en el docstring que `call_llm` acumula `attempts` en el turno y `CopilotAgent` lo reinicia al comenzar el siguiente.

### O4. Pendientes de verificación para el coordinador en `/coord-codigo 4`
- **Qué está mal / pendiente:** Hay cuatro puntos fuera de lo que puedo cerrar desde este entorno de revisión:
  1. Confirmar con `gh` el PR de la fase 4 (título, descripción sin secretos ni rutas locales y CI en verde en Python 3.11 y 3.12): aquí `gh` no tiene permiso para leer su configuración local.
  2. Confirmar la participación del usuario en la revisión de calidad del español en `docs/EVALS.md:437-446` (duda 2b de `03-decision.md`).
  3. Decidir qué hacer con las dudas de `04-implementacion.md` sección 8 (`" estimate_price"` de Gemini, acento en `search_similar_listings` y los 8 turnos faltantes de `nvidia_nim-thinking` 52/60). Por consistencia metodológica de esta fase, coincido con el desarrollador en no tocar el comportamiento medido aquí y dejar los dos fixes para una fase siguiente (o en una corrida completa aparte si se decide aplicarlos).
  4. Incluir `05-revision-codigo-antigravity.md` y `06-veredicto.md` en el PR antes del merge.


---

## Ronda 2 (revisión de correcciones de `06-veredicto.md`, ronda 1)

> Revisor: Antigravity. Rama revisada: `fase-4-agente` (cabeza `025b848`, 10 commits nuevos sobre `54d99af`, sin reescribir el historial).
> Diff inspeccionado línea por línea: `git diff 54d99af..HEAD` (`src/`, `tests/`, `evals/results/run-1/README.md`, `docs/EVALS.md`, `docs/explicaciones/fase-4.md`, `README.md`, `README.es.md` y `docs/flujo/fase-4/04-implementacion.md`).

### Verificación local ejecutada

- `HF_HUB_OFFLINE=1 uv run pytest` → **358 passed** (346 → 358, +12 pruebas de regresión y cobertura).
- `$env:HF_HUB_OFFLINE = "1"; $env:DEFAULT_PROVIDER = "nvidia_nim"; uv run pytest tests/test_providers.py tests/test_evals_records.py -q` → **20 passed**.
- `uv run ruff check .` → **All checks passed!**
- `uv run ruff format --check .` → **72 files already formatted**.
- `uv run lint-imports` → **17 kept, 0 broken**.
- Reproducibilidad de `docs/EVALS.md`: regeneré `render_report` en memoria sobre `evals/results/*.jsonl` (120 registros, todos con `system_prompt_version == "c261f27c47a9"`) y coincide byte a byte con `docs/EVALS.md`.
- Evidencia del arreglo 1 en `evals/results/gemini.jsonl`: verifiqué directamente las **6 llamadas** con nombre `" estimate_price"` (3 en `precio-cx5-millas` y 3 en `moneda-huracan-pesos`), las 6 con `status == "answered"`.
- Aritmética de `docs/EVALS.md`: los conteos de "Turnos para revisión manual" (8 marcados: 3 de `gemini` + 5 de `nvidia_nim`; 6 corregidos + 2 confirmados) y las 3 correcciones adicionales (`memoria-seguro-obligatorio`, reps 1–3) cuadran con las tablas y con la regla de decisión (97.5 % vs 89.2 %, diferencia de 8.3 puntos).
- Secretos y rutas locales: `git grep` sobre `evals/results/`, `src/`, `README*`, `docs/EVALS.md` y `docs/explicaciones/fase-4.md` sin coincidencias indebidas.

### Cumplimiento de las instrucciones de `06-veredicto.md` (ronda 1)

Todas las instrucciones aplicables (1 a 14) se cumplieron de forma limpia y acotada:
- **Bugs de código (1–2):** `_run_tool_call`, `_is_docs_not_found`, `citations.collect_sources` y `scoring.tool_set` normalizan espacios al buscar/comparar preservando el nombre original en `ToolMessage` y `ToolCallRecord`; `tools/listings.py:_tokens` quita acentos antes del regex. Ambos con pruebas de regresión.
- **Medidor y reporte (3, 10):** `score_turn` excluye turnos no respondidos del denominador de moneda y reporta `currency_unanswered`; `render_report` rechaza mezclar `system_prompt_version` entre columnas.
- **Corrida 1 archivada y corrida 2 completa (4–7):** `evals/results/run-1/` conserva los JSONL anteriores con su `README.md`; la corrida 2 corrió con el mismo prompt (`c261f27c47a9`), sin la variante `thinking` incompleta, con las calificaciones de español confirmadas por el usuario y con `docs/EVALS.md`, `docs/explicaciones/fase-4.md` y ambos `README` actualizados.
- **Observaciones de ronda 1 (8–12):** R1, R2, R3 (`UNPARSED_ARGUMENTS_ERROR` compartida), R4, O1 (`normalize` sin espacio final), O2 (`build_agent` rechaza `providers=[]`) y O3 (docstring de `AgentState`) resueltas y probadas.

### Bloqueantes

Ninguno.

### Recomendados

Ninguno.

### Opcionales

Ninguno en el código. Queda solo para el coordinador en `/coord-codigo 4`: confirmar con `gh` la descripción actualizada del PR #4 (instrucción 15) y el CI en verde en Python 3.11 y 3.12, y pedir incluir la ronda 2 de `05-revision-codigo-antigravity.md` y `06-veredicto.md` en el PR antes del merge.
