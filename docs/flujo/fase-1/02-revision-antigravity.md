# Fase 1 — Revisión del plan (Antigravity)

> Revisor: Antigravity.
> Plan revisado: `docs/flujo/fase-1/01-plan.md`.
> Referencias: `docs/PROYECTO.md`, `CLAUDE.md` y el estado actual del repositorio (`src/autoprice_copilot/schema.py`, `pyproject.toml`, `.gitignore`, `.env.example`, `.github/workflows/ci.yml`, `tests/test_schema.py`).

## Resumen general

El plan está bien acotado a la fase 1, no adelanta módulos ni dependencias de fases futuras, respeta el estilo de puertos y adaptadores con `wiring.py` como composition root y mantiene las pruebas sin red ni llaves. Además acierta en detectar y corregir el bug latente de `.gitignore` (`data/` → `/data/`) antes de crear `src/autoprice_copilot/data/`.

Hay cuatro puntos **bloqueantes** (dos errores lógicos concretos en el mapeo/pruebas que fallarían al implementar, un detalle incompleto en el pipeline de `scikit-learn` y una brecha en los contratos de `import-linter` respecto a `docs/PROYECTO.md`) y varias recomendaciones puntuales para evitar bugs clásicos (especialmente `pandas` + `None`/`NaN` en Parquet).

---

## Bloqueantes

### B1. La regla de normalización de `transmission` clasifica mal su propio ejemplo `"6 Speed At/Mt"`
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 3 (líneas 102–105) y plan de pruebas (línea 211).
- **Qué está mal:** La regla define marcas de `manual` (`M/T`, `manual`, `Mt`) y marcas de `automatic` (`A/T`, `automatic`, `CVT`, `DCT`), pero no incluye `At` (ni la forma compuesta `At/Mt`) en la detección de automática o ambigüedad. Al aplicar esas reglas al ejemplo `"6 Speed At/Mt"`, coincide con `Mt` (manual) y con ninguna marca de automática, por lo que devolvería `"manual"` en lugar de `"other"`.
- **Por qué importa:** Es un bug directo en la lógica de mapeo que contradice el comportamiento esperado de la decisión 3 y haría fallar la prueba parametrizada de `tests/test_data_kagglex_cohort4.py`.
- **Qué propongo:** Tratar explícitamente las formas compuestas (`At/Mt`, `Mt/At`) como ambiguas (`other`) —o agregar una marca para `At` solo tras verificar que ninguno de los 45 valores reales del dataset contenga la preposición inglesa `"at"`— y documentar la regla exacta en el plan/implementación.

### B2. Contradicción entre el fixture de pruebas (~30 filas con inválidas) y el umbral `MAX_SKIPPED_FRACTION = 0.05`
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, tabla de archivos (línea 57), decisión 3 (línea 109) y plan de pruebas (líneas 213–215).
- **Qué está mal:** El fixture `tests/fixtures/kagglex_cohort4_sample.csv` tendrá ~30 filas incluyendo al menos tres casos inválidos (precio 0, año 1850, marca vacía), lo que representa ≥10 % de filas descartadas. Sin embargo, el mapeo aborta con error si se descarta más del 5 % (`MAX_SKIPPED_FRACTION = 0.05`, es decir, más de 1 fila en 30) y la prueba de `download_listings` (línea 215) usa ese mismo CSV esperando éxito.
- **Por qué importa:** La prueba de camino principal de `download_listings` fallará por superar el 5 % de descarte, o forzará a relajar la regla en producción para que pasen las pruebas.
- **Qué propongo:** Dejar `tests/fixtures/kagglex_cohort4_sample.csv` con ≤5 % de filas inválidas (por ejemplo, todas válidas o a lo sumo 1 inválida de ~30 para que además alimente limpio al entrenamiento en `conftest.py`) y probar los demás casos de filas inválidas y el error por superar el 5 % con diccionarios pequeños construidos en `tests/test_data_kagglex_cohort4.py` (opcionalmente permitiendo pasar `max_skipped_fraction: float = MAX_SKIPPED_FRACTION` como parámetro).

### B3. El pipeline de `BaselinePriceModel` omite `ColumnTransformer` y la configuración exacta de `OrdinalEncoder`
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 6 (líneas 121–126).
- **Qué está mal:** El plan describe el pipeline como `OrdinalEncoder (...) → HistGradientBoostingRegressor con categorical_features`. Pasar todas las columnas por `OrdinalEncoder` codificaría también `year` y `mileage_km` como categorías ordinales (perdiendo su naturaleza numérica continua y excediendo el límite de 255 categorías en `mileage_km`). Tampoco fija explícitamente `max_categories <= 255` ni `unknown_value=np.nan, encoded_missing_value=np.nan` (códigos negativos como `-1` rompen `HistGradientBoostingRegressor`).
- **Por qué importa:** Así escrito, el pipeline no funciona o degrada/rompe el entrenamiento al mezclar columnas numéricas y categóricas en un mismo codificador.
- **Qué propongo:** Especificar un `ColumnTransformer` que aplique `OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan, encoded_missing_value=np.nan, max_categories=255)` solo a las 4 categóricas (`make`, `model`, `transmission`, `fuel_type`) y `"passthrough"` a las 2 numéricas (`year`, `mileage_km`), pasando los índices categóricos `[0, 1, 2, 3]` a `HistGradientBoostingRegressor`.

### B4. Los contratos de `import-linter` permiten que `schema` y `config` se importen entre sí
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 14 (línea 171) frente a `docs/PROYECTO.md` (línea 165).
- **Qué está mal:** `docs/PROYECTO.md` exige que `schema.py` y `config.py` no importen **nada del proyecto**. El primer contrato propuesto solo prohíbe que importen `data`, `pricing` y `wiring`, por lo que `config` podría importar `schema` (o viceversa) sin que `lint-imports` falle.
- **Por qué importa:** Violaría la tabla de reglas de dependencia obligatorias de `docs/PROYECTO.md`, y el objetivo de `import-linter` en CI es garantizar esas reglas automáticamente.
- **Qué propongo:** Agregar un contrato `independence` entre `autoprice_copilot.schema` y `autoprice_copilot.config` (además del `forbidden` contra `data`, `pricing` y `wiring`), cerrando completamente el aislamiento de ambos módulos.

---

## Recomendados

### R1. Usar `pyarrow` directo en `data/storage.py` para evitar el bug `None` → `NaN` de `pandas` (y evaluar si `pandas` es necesario)
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 5 (líneas 117–119) y decisión 15 (línea 182).
- **Qué está mal:** Al leer un Parquet con `pandas.read_parquet` y pasarlo a `CarListing.model_validate`, `pandas` suele convertir valores nulos (`None`) en `float("nan")` o `pd.NA`, lo que hace fallar a Pydantic v2 en campos `str | None` (`version`, `fuel_type`, `city`, `cosmetic_condition`). Además, `pandas` añade peso a `uv sync` en CI (riesgo 7 del plan) sin aportar nada que no resuelva `pyarrow` (que ya se instala).
- **Por qué importa:** Evita un bug seguro en el round-trip de Parquet con campos opcionales en `None` y reduce dependencias (KISS).
- **Qué propongo:** Usar `pyarrow` directamente en `data/storage.py` (`pa.Table.from_pylist` / `pq.write_table` y `pq.read_table(...).to_pylist()`), que conserva `None`, `int`, `float` y `str` nativos de Python. Evaluar además prescindir de `pandas` en runtime pasando arrays de `numpy` al `ColumnTransformer` en `pricing/baseline.py` (si se prefiere conservar `pandas` solo por legibilidad en `pricing/baseline.py`, mantener al menos `pyarrow` directo en `storage.py`).

### R2. Conversión defensiva de tipos en `map_row` para ser consistente entre CSV (pruebas) y `datasets` (real)
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 3 (líneas 87–111) y plan de pruebas (líneas 195, 208–215).
- **Qué está mal:** Si `tests/conftest.py` lee `tests/fixtures/kagglex_cohort4_sample.csv` con `csv.DictReader`, todos los valores llegan como `str`, y `round(millas * 1.609344)` lanzaría `TypeError`. Además, el plan solo menciona validar con `CarListing`, pero valores sucios como `milage=None`, `milage="abc"` o `float("nan")` fallarían antes de llegar a Pydantic con `TypeError`/`ValueError`.
- **Por qué importa:** Una sola fila sucia en `milage` o `model_year` tumbaría `download_data.py` en lugar de descartarse y contabilizarse, y las pruebas con CSV deben ejercer la misma función `map_row` que el dataset real.
- **Qué propongo:** Convertir explícitamente `milage`, `model_year` y `target` dentro de `map_row` (rechazando `None`, vacíos, `bool` y no finitos con `ValueError`), capturar `(ValidationError, ValueError, TypeError)` en la función de mapeo por lotes para descartar/contar filas inválidas, y cubrir al menos un caso de `milage` vacío o no numérico en `tests/test_data_kagglex_cohort4.py`.

### R3. Evitar fuga de datos en `DummyRegressor` y validar el mínimo de muestras en `BaselinePriceModel.train`
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisiones 7 y 8 (líneas 128–137) y plan de pruebas (líneas 221–229).
- **Qué está mal:**
  1. La decisión 8 propone comparar contra el MAE de un `DummyRegressor` de mediana sobre `validation`, sin especificar que debe ajustarse solo en `train` (ajustarlo en `validation` sería *data leakage*).
  2. `train` ejecuta `cross_val_predict(..., cv=5)` sin validar el mínimo de filas de entrada; con menos de 5 filas lanzaría un error interno críptico de `scikit-learn`.
  3. Con el fixture de ~30 filas y `cv=5` (~24 filas por fold), el valor por defecto `min_samples_leaf=20` de `HistGradientBoostingRegressor` impide cualquier división de árbol (necesita ≥40 filas), por lo que en los tests el modelo predeciría siempre una constante sin ejercitar los splits categóricos.
- **Por qué importa:** Ajustar el dummy en `train` es esencial para métricas honestas y defendibles en entrevista; validar `len(train_listings) < CV_FOLDS` produce un contrato de error claro (`ValueError`).
- **Qué propongo:** (a) Dejar explícito que `DummyRegressor(strategy="median")` se ajusta en `train` y se evalúa en `validation` (en una función o método de evaluación separado de `train`). (b) Validar `len(listings) >= CV_FOLDS` en `train` lanzando `ValueError` y probarlo en `tests/test_pricing_baseline.py`. (c) Documentar el efecto de `min_samples_leaf=20` sobre el fixture pequeño (o usar ≥50 filas en el fixture si se quiere verificar predicciones diferenciadas por auto).

### R4. Leer rutas desde `Settings` en los scripts y aislar `tests/test_config.py` del entorno local
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, tabla de archivos (líneas 55–56), decisión 12 (líneas 157–160) y plan de pruebas (líneas 203–206).
- **Qué está mal:** En la tabla de archivos se indica que `scripts/train_price_model.py` escribe en `data/models/baseline_metrics.json` como ruta fija; en `config.py` conviene declarar explícitamente `model_config = SettingsConfigDict(extra="ignore")`; y `tests/test_config.py` no menciona limpiar las variables del entorno antes de probar los valores por defecto.
- **Por qué importa:** Respetar "Configuración sobre código" también en los scripts evita rutas duplicadas, `extra="ignore"` documenta la intención de forma explícita, y `monkeypatch.delenv` evita que `pytest` falle si el usuario tiene variables exportadas en su shell.
- **Qué propongo:** Hacer que ambos scripts lean `Settings()` (derivando la ruta de métricas con `settings.price_model_path.parent / "baseline_metrics.json"`), definir `SettingsConfigDict(extra="ignore")` en `config.py`, y limpiar `PRICE_MODEL`, `LISTINGS_DIR` y `PRICE_MODEL_PATH` con `monkeypatch.delenv(..., raising=False)` en la prueba de valores por defecto.

### R5. Cubrir archivo de modelo corrupto o con formato inválido en `BaselinePriceModel.load`
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 11 (línea 152) y plan de pruebas (línea 228).
- **Qué está mal:** La decisión 11 dice que `load(path)` valida el objeto cargado, pero el plan de pruebas solo cubre el caso de archivo inexistente.
- **Por qué importa:** Si el archivo `.joblib` está truncado, corrupto o le faltan claves esperadas, dejar escapar `EOFError`/`KeyError`/`ValueError` rompería el contrato de errores del puerto/adaptador.
- **Qué propongo:** Envolver la lectura y validación en `BaselinePriceModel.load` para lanzar `PriceModelNotAvailableError` (encadenando con `from exc`) y añadir una prueba en `tests/test_pricing_baseline.py` con un archivo corrupto o incompleto en `tmp_path`.

### R6. Postura recomendada sobre las dudas 1 y 3 para `03-decision.md`
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, riesgos y dudas 1 y 3 (líneas 249–254).
- **Qué está pendiente:** El plan pide decisión explícita sobre el dataset y sobre `"Transmission w/Dual Shift Mode"`.
- **Por qué importa:** Permite avanzar la implementación sin riesgo legal/técnico innecesario y con total transparencia.
- **Qué propongo:** Aprobar la **opción (a)** (`vumichien/kagglex-cohort4` fijado a su commit): es el candidato explícito de `docs/PROYECTO.md`, evita depender de los términos de servicio de terceros del dataset de CarGurus y tiene todos los campos obligatorios completos. Exigir que `docs/DATOS.md` y ambos README declaren con claridad que la licencia es la reportada en la ficha (`apache-2.0`), que el origen no está documentado (posibles datos sintéticos de KaggleX) y que USD y millas son supuestos. Mantener también `"Transmission w/Dual Shift Mode"` como `"other"` (duda 3) para respetar la regla de no inventar datos.

---

## Opcionales

### O1. Guardar `sklearn_version` en el artefacto y pasar `dataset_revision` como dato simple
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 11 (línea 152).
- **Qué se puede mejorar:** Para guardar el id y la revisión del dataset en el modelo sin violar la independencia entre `pricing/` y `data/`, `BaselinePriceModel.train` debe recibir `dataset_revision: str | None = None` como parámetro simple (y tomar el `source` de los `CarListing`), nunca importando constantes de `data/kagglex_cohort4.py`. Además, incluir `sklearn.__version__` en el payload guardado (y emitir un `logger.warning` si difiere al cargar) facilita depurar futuras actualizaciones de `scikit-learn`.

### O2. Confinar `sklearn` y `joblib` fuera de `pricing.base` desde esta fase
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 14 (línea 174).
- **Qué se puede mejorar:** El contrato actual impide importar `sklearn` y `joblib` en `schema`, `config`, `data` y `wiring`, lo cual cumple `docs/PROYECTO.md`. Agregar también `autoprice_copilot.pricing.base` (y `autoprice_copilot.pricing.radar`) a `source_modules` de ese contrato protege el puerto desde el día uno, antes de que `tools/` dependa de él en la fase 2.

### O3. Verificar el formato real de `milage` y `target` al ejecutar la descarga
- **Referencia:** `docs/flujo/fase-1/01-plan.md`, decisión 3 (líneas 92–97).
- **Qué se puede mejorar:** Confirmar en la descarga real si `milage` y `target` en `vumichien/kagglex-cohort4` son siempre numéricos puros o si existen filas con símbolos/unidades (como `"$10,300"` o `"51,000 mi."`), y dejar registrados en `docs/DATOS.md` los tipos reales observados en las columnas crudas.
