# Fase 1 — Revisión de código (Antigravity)

> Revisor: Antigravity.
> Rama revisada: `fase-1-datos-precio` contra `main` (`87577cf..702048e`, 16 commits, 35 archivos).
> Documentos consultados: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-1/03-decision.md`, `docs/flujo/fase-1/04-implementacion.md` y todo el código, pruebas y documentación del diff.

## Verificación ejecutada localmente

- `uv run ruff check .` → `All checks passed!`
- `uv run ruff format --check .` → `22 files already formatted`
- `uv run lint-imports` → `Contracts: 6 kept, 0 broken.` (`Analyzed 28 files, 41 dependencies.`)
- `HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 uv run pytest -q -W error` → `117 passed in 1.20s` (sin red, sin llaves y sin advertencias)
- `git check-ignore -v data/listings/train.parquet` → ignorado por `.gitignore:7:/data/`; `git check-ignore -v src/autoprice_copilot/data/storage.py` → no ignorado (código de salida 1)
- Búsqueda en `git diff main...HEAD` y en los 16 mensajes de commit (`Users\`, `C:\`, `nvapi-`, `AIza`, `sk-`): sin coincidencias. No se modificó ningún archivo protegido (`CLAUDE.md`, `docs/PROYECTO.md`, `.claude/`, `.agents/`).

## Resumen general

La implementación cumple las 17 instrucciones de `03-decision.md` y todas las restricciones y principios de `docs/PROYECTO.md`:

- `schema.py` separa `CarFeatures` y `CarListing(CarFeatures)` con `extra="forbid"` y sin romper ninguna de las 29 pruebas previas (40 pruebas en total).
- `pricing/base.py`, `pricing/baseline.py` y `pricing/radar.py` respetan puertos y adaptadores (SOLID S, L, I, D); `wiring.py` es el único composition root; `pricing/__init__.py` y `data/__init__.py` no reexportan adaptadores.
- Las reglas de dependencia se cumplen y están verificadas por 6 contratos de `import-linter` en CI. Todas las dependencias runtime declaradas en `pyproject.toml` se importan directamente en `src/`.
- El mapeo de `kagglex_cohort4.py`, el almacenamiento con `pyarrow` directo en `storage.py`, el pipeline con `ColumnTransformer` + `OrdinalEncoder(max_categories=255)` + `HistGradientBoostingRegressor` + `TransformedTargetRegressor` y la evaluación sin fuga de datos (`DummyRegressor` ajustado solo en `train`) están implementados con funciones cortas, tipadas, limpias y sin sobre-ingeniería.
- `docs/DATOS.md`, `README.md`, `README.es.md` y `docs/explicaciones/fase-1.md` son honestos con el origen, la licencia, los supuestos y el R² bajo por atípicos; los conteos de `docs/DATOS.md` cuadran exactamente con las 54,273 filas.

---

## Bloqueantes

Ninguno.

---

## Recomendados

### R1. Hacer explícitas las opciones en `wiring.build_price_model` en lugar de depender del `else` implícito
- **Archivo:** `src/autoprice_copilot/wiring.py`, función `build_price_model` (líneas 19–21).
- **Qué está mal:** Actualmente la función comprueba `if settings.price_model == "radar":` y devuelve `BaselinePriceModel.load(...)` para cualquier otro valor.
- **Por qué importa:** Hoy `Settings` restringe `price_model` a `"baseline" | "radar"`, así que funciona; pero si en una fase futura se añade una tercera opción en `config.py` y se olvida actualizar `wiring.py`, caería silenciosamente al baseline en lugar de fallar rápido. Un `elif` explícito con `ValueError` cumple mejor el principio de errores explícitos sin añadir complejidad.
- **Qué propongo:** Usar `if settings.price_model == "radar": ...`, `if settings.price_model == "baseline": ...` y `raise ValueError(f"Unsupported price model: {settings.price_model!r}")`.

### R2. Cubrir la validación de tipo de `pipeline` en `tests/test_pricing_baseline.py`
- **Archivo:** `tests/test_pricing_baseline.py`, función `test_load_rejects_files_that_are_not_a_baseline_model` (líneas 111–123), en relación con `src/autoprice_copilot/pricing/baseline.py`, `BaselinePriceModel.load` (líneas 148–151).
- **Qué está mal:** La prueba parametrizada envía `["not", "a", "model"]` y `{"pipeline": None}`. Ambos casos fallan en la primera comprobación (`not isinstance(artifact, dict) or set(artifact) != expected_keys`, línea 144), por lo que la comprobación específica de `isinstance(artifact["pipeline"], TransformedTargetRegressor)` (líneas 148–151) queda sin ejercitar.
- **Por qué importa:** Es una rama de validación de seguridad/contrato que conviene tener cubierta para evitar regresiones si cambian los campos de `BaselinePriceModel`.
- **Qué propongo:** Agregar un tercer `pytest.param` en esa misma prueba con todas las claves esperadas de `BaselinePriceModel` pero `"pipeline": None`, comprobando que también lanza `PriceModelNotAvailableError`.

---

## Opcionales

### O1. Proteger `data.storage` contra imports de `datasets` en `import-linter`
- **Archivo:** `pyproject.toml`, contrato `"datasets (Hugging Face) is imported directly only by data"` (líneas 89–99), en relación con el docstring de `src/autoprice_copilot/data/__init__.py` (líneas 3–4).
- **Qué se puede mejorar:** El docstring de `data/__init__.py` indica que importar `data.storage` no debe cargar `datasets`, igual que `pricing/__init__.py` protege al puerto frente a `sklearn`. Mientras el contrato 5 ya incluye `autoprice_copilot.pricing.base` y `autoprice_copilot.pricing.radar`, el contrato 6 no incluye `autoprice_copilot.data.storage`.
- **Por qué importa:** En la fase 2 `search_similar_listings` leerá los Parquet vía `data.storage` (o un puerto encima) sin necesitar `datasets`.
- **Qué propongo:** Añadir `"autoprice_copilot.data.storage"` a `source_modules` del contrato 6 en `pyproject.toml` (en esta fase o al iniciar la fase 2).

### O2. Hacer defensivo `_describe` ante errores de `ValidationError` sin campo en `loc`
- **Archivo:** `src/autoprice_copilot/data/kagglex_cohort4.py`, función `_describe` (líneas 123–127).
- **Qué se puede mejorar:** `str(item["loc"][0])` asume que `item["loc"]` nunca está vacío. Hoy es cierto porque `CarListing` solo tiene `@field_validator`, pero si en el futuro se agrega un `@model_validator` a `CarFeatures`/`CarListing`, `item["loc"]` sería `()` y lanzaría `IndexError`.
- **Qué propongo:** Cambiar `str(item["loc"][0])` por `str(item["loc"][0]) if item["loc"] else "row"`.

### O3. Confirmación en GitHub del PR #1 y del CI del último commit
- **Contexto:** Desde este entorno local sin acceso a la API de GitHub (`gh` no puede leer su configuración fuera del workspace) no fue posible inspeccionar directamente el cuerpo del PR #1 ni el estado final del CI tras el último commit de documentación (`702048e`).
- **Qué propongo:** Que el coordinador o el usuario confirmen en GitHub que la descripción del PR #1 no contiene rutas locales ni secretos y que ambos jobs (Python 3.11 y 3.12) del último commit están en verde antes del merge.


---

## Ronda 2

> Revisor: Antigravity.
> Cambios revisados: `702048e..e20d597` (`git diff 702048e..HEAD`, 6 commits, 7 archivos) sobre la rama `fase-1-datos-precio`.
> Documentos consultados: `docs/flujo/fase-1/06-veredicto.md` (ronda 1), `docs/flujo/fase-1/04-implementacion.md` (sección "Correcciones (ronda 2)"), `docs/explicaciones/fase-1.md`, `src/autoprice_copilot/wiring.py`, `tests/test_pricing_baseline.py` y `pyproject.toml`.

### Verificación ejecutada localmente

- `uv run ruff check .` → `All checks passed!`
- `uv run ruff format --check .` → `22 files already formatted`
- `uv run lint-imports` → `Contracts: 6 kept, 0 broken.` (incluido el contrato actualizado `datasets (Hugging Face) is imported directly only by the data mapping module`)
- `HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 uv run pytest -q -W error` → `118 passed` (sin red, sin llaves y sin advertencias)
- Búsqueda de secretos y rutas absolutas en `git diff 702048e..HEAD`: sin coincidencias reales (solo el texto de los propios reportes `05` y `06`). Ningún archivo protegido modificado.

### Confirmación de las instrucciones de `06-veredicto.md` (ronda 1)

1. **`wiring.py` (R1):** `build_price_model` comprueba explícitamente `"radar"` y `"baseline"` y termina con `raise ValueError(f"Unsupported price model: {settings.price_model!r}")`. `docs/explicaciones/fase-1.md` se actualizó para mantenerse fiel al código. Cumplida.
2. **Prueba de `load` (R2):** `test_load_rejects_files_that_are_not_a_baseline_model` añade el caso `no-pipeline` con `lambda model: {**vars(model), "pipeline": None}` (sin copiar campos a mano) y `04-implementacion.md` documenta la comprobación de que ejercita la rama de `isinstance(artifact["pipeline"], TransformedTargetRegressor)`. Cumplida.
3. **Contrato de `import-linter` (O1):** `pyproject.toml` agrega `"autoprice_copilot.data.storage"` a `source_modules` y renombra el contrato a `datasets (Hugging Face) is imported directly only by the data mapping module`. `04-implementacion.md` incluye la prueba `BROKEN` con `import datasets` en `storage.py`. Cumplida.
4. **Flujo y documentación (instrucciones 4 y 5):** `05-revision-codigo-antigravity.md` y `06-veredicto.md` se añadieron en `43303bb` sin alterarlos; `04-implementacion.md` agrega la sección "Correcciones (ronda 2)" sin borrar la ronda 1 y reporta el CI en verde en `3b68bed`. No se tocaron O2 ni C3 (fuera de alcance). Cumplida.

### Bloqueantes

Ninguno.

### Recomendados

Ninguno.

### Opcionales

Ninguno. (Solo confirmar en GitHub que el último commit de documentación `e20d597` mantiene los checks del PR #1 en verde antes del merge.)
