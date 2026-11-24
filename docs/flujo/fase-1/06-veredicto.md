# Fase 1 — Veredicto del coordinador (código)

## Ronda 1

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `04-implementacion.md`, `05-revision-codigo-antigravity.md`, `03-decision.md`, `docs/PROYECTO.md`, `CLAUDE.md`.
> Código revisado: `git diff main...fase-1-datos-precio` (35 archivos), con lectura completa de `src/`, `scripts/`, `pyproject.toml`, `ci.yml`, `.env.example` y de las pruebas de `pricing/`, `wiring`, `config` y mapeo.

### 1. Veredicto

**APROBADO CON CAMBIOS**

La implementación cumple las 17 instrucciones de `03-decision.md`. Los puntos más importantes:

- La separación `CarFeatures`/`CarListing` está hecha.
- `PriceModel` recibe `CarFeatures`.
- `_to_frame` solo lee las columnas del modelo, así que el precio de un `CarListing` nunca llega al modelo.
- `wiring.py` es el único composition root.
- Los 6 contratos funcionan y el desarrollador demostró que fallan cuando se rompen.
- La corrida real da un MAE 36 % menor que el de la mediana, y el `DummyRegressor` se ajusta solo en `train`.
- `docs/DATOS.md` y los README son honestos con el origen, la licencia y los supuestos.
- No se inventan datos mexicanos y no hay costos.

Quedan tres ajustes pequeños (instrucciones 1 a 3). Ninguno rompe una regla de la spec, pero los tres son baratos y cierran huecos reales.

**El PR todavía no se mergea.** Después de `/fase-corrige 1` se repiten los pasos 05 y 06 (ronda 2).

### 2. PR, CI y verificación local

| Verificación | Resultado |
|---|---|
| PR | **#1**, `fase-1-datos-precio` → `main`, abierto, `MERGEABLE`, head `702048e` (igual a `origin/fase-1-datos-precio`) |
| CI del PR (`gh pr checks 1`) | **Verde**: 4 de 4 jobs `pass` (Python 3.11 y 3.12, eventos `push` y `pull_request`) |
| Descripción del PR | Completa (resumen, métricas, cómo probar, documentos del flujo). Sin rutas locales ni secretos |
| `uv run pytest` | **117 passed** |
| `uv run ruff check .` | All checks passed! |
| `uv run ruff format --check .` | 22 files already formatted |
| `uv run lint-imports` | **6 kept, 0 broken** |
| Secretos y rutas en el diff | Busqué `C:\`, `Users`, `nvapi-`, `AIza` y `sk-`: ninguna coincidencia |
| Archivos protegidos | `CLAUDE.md`, `docs/PROYECTO.md`, `.claude/` y `.agents/` no se modificaron |

### 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| R1 | `build_price_model` usa un `else` implícito: cualquier valor que no sea `radar` carga el baseline | **Aceptada** | Hoy el `Literal` de `Settings` lo protege. Pero si alguien agrega una tercera opción en `config.py` y olvida `wiring.py`, el sistema usaría el baseline **en silencio**, que es el peor tipo de falla. Nombrar las dos opciones y terminar con un `ValueError` son 2 líneas y aplican "errores explícitos". No se exige probar la línea del `raise`: con `Settings` validado no se puede llegar ahí sin trucos, y una prueba con `model_construct` probaría el truco, no el sistema. |
| R2 | La rama `isinstance(artifact["pipeline"], TransformedTargetRegressor)` de `load` no tiene prueba | **Aceptada** | Los dos casos actuales fallan en la comprobación anterior, así que esa rama nunca se ejecuta en las pruebas. Una validación sin prueba es una promesa sin verificar. Basta con un tercer `pytest.param` que tenga todas las claves y `pipeline=None`. |
| O1 | Agregar `autoprice_copilot.data.storage` al contrato "datasets solo en data" | **Aceptada** | El docstring de `data/__init__.py` promete que `data.storage` no carga `datasets`, y hoy nada lo verifica. Es el mismo razonamiento por el que en `03-decision.md` se protegió `pricing.base` (O2). Una línea. Así lo que diga el código queda garantizado por el CI. |
| O2 | `_describe` haría `IndexError` si un `ValidationError` trae `loc` vacío | **Rechazada** | Solo pasaría si se agrega un `@model_validator` a `CarListing`, y hoy no hay ninguno. Es código defensivo para un caso que no existe (YAGNI). Si una fase futura agrega un validador de modelo, en ese momento se ajusta `_describe` y se agrega una fila inválida que lo pruebe. |
| O3 | Confirmar el cuerpo del PR #1 y el CI del último commit | **Aceptada y resuelta** | Lo verifiqué con `gh pr view 1` y `gh pr checks 1` (sección 2). |

#### Observaciones propias del coordinador

| # | Observación | Decisión |
|---|---|---|
| C1 | Con pandas 3, una columna de texto con `None` se vuelve tipo `str` con `NaN`. Funciona porque `OrdinalEncoder` lo trata como faltante (`encoded_missing_value=np.nan`), y lo cubre `test_estimate_handles_unseen_make_model_and_missing_fuel`. | Sin acción. Queda anotado por si cambia el comportamiento en una versión futura de pandas. |
| C2 | R² de 0.12. El MAE le gana a la mediana, la cobertura es de 79.6 % (objetivo ~80 %) y el diagnóstico de los atípicos está documentado. | Aceptado tal cual. Es lo que pidió `03-decision.md`: un modelo **honesto y medido**, no optimizado. |
| C3 | `load_listings` lanza `FileNotFoundError` (de Python) y no una excepción propia. | Sin acción. Hoy solo lo usan los scripts, y el mensaje dice qué correr. Si en la fase 2 una tool depende de los anuncios, ahí se decide su error estructurado. |
| C4 | `05-revision-codigo-antigravity.md` no está rastreado en la rama, y `06-veredicto.md` tampoco. | Deben entrar al PR (instrucción 4), igual que el plan y la decisión. |
| C5 | Desviaciones D1–D11 de `04-implementacion.md` | Todas aceptadas. Destaco D4 (`evaluate` separado de `train`): hace **imposible** la fuga de datos del dummy, no solo improbable. |

### 4. Instrucciones para el desarrollador

1. **`wiring.py` (R1):** `build_price_model` comprueba `"radar"` y `"baseline"` por nombre y termina con `raise ValueError(f"Unsupported price model: {settings.price_model!r}")`. Las tres pruebas de `test_wiring.py` siguen pasando sin cambios.
2. **Prueba de `load` (R2):** en `test_load_rejects_files_that_are_not_a_baseline_model` agrega un tercer `pytest.param` con **todas** las claves del artefacto y `pipeline=None` (id `no-pipeline`). Debe lanzar `PriceModelNotAvailableError`. Para armar ese diccionario, parte del artefacto real de `trained_baseline` y reemplaza solo `pipeline`; no copies la lista de campos a mano.
3. **Contrato (O1):** agrega `"autoprice_copilot.data.storage"` a `source_modules` del contrato `datasets (Hugging Face) is imported directly only by data`. Ajusta el nombre del contrato para que diga lo que asegura: `datasets` solo lo importa el módulo de mapeo de `data`. `uv run lint-imports` debe dar 6 kept, 0 broken. Además, comprueba que falla: agrega temporalmente `import datasets` en `storage.py`, pega la salida `BROKEN` y revierte sin commit.
4. Haz commit de `docs/flujo/fase-1/05-revision-codigo-antigravity.md` y `docs/flujo/fase-1/06-veredicto.md` **sin modificarlos**.
5. Agrega a `04-implementacion.md` una sección "Ronda 2" con los commits nuevos, la salida de `ruff check`, `ruff format --check`, `lint-imports` y `pytest`, la prueba de la instrucción 3 y el estado del CI del PR #1 en el nuevo head. No borres la sección de la ronda 1.
6. Sube los commits al **mismo** PR #1. **No mergees**: espera la ronda 2 de `05` y `06`.

### 5. Fuera de alcance

- Ajustar `_describe` para `loc` vacío (O2): se hace cuando exista un `@model_validator`.
- Excepción propia para `load_listings` (C3): se decide en la fase 2 si una tool la necesita.
- Mejorar el R², filtrar atípicos, ajustar hiperparámetros o usar `accident`/`clean_title`.
- Silenciar el log HTTP de `datasets`.
- Cualquier cosa de la fase 2 en adelante: tools, function calling, proveedores, RAG, agente, MCP, API.
