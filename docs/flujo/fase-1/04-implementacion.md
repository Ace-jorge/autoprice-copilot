# Fase 1 — Implementación

> Autor: desarrollador (Claude Code).
> Rama: `fase-1-datos-precio` (desde `main` en `87577cf`).
> Base: `01-plan.md` con los cambios de `03-decision.md` (veredicto APROBADO CON CAMBIOS, instrucciones 1 a 17).
> Rutas locales escritas como `<ruta-al-repo>`.

## Qué hice

| Pieza | Archivo(s) | Resumen |
|---|---|---|
| `.gitignore` | `.gitignore` | `data/` → `/data/` (primer commit de la rama). |
| Esquema | `src/autoprice_copilot/schema.py` | `CarFeatures` (campos sin precio, `model_config` y los dos validadores) y `CarListing(CarFeatures)` con `price`, `currency` y `source`. |
| Configuración | `src/autoprice_copilot/config.py` | `Settings(BaseSettings)` con `SettingsConfigDict(extra="ignore")`, sin `env_file`: `price_model` (`baseline`/`radar`), `listings_dir` y `price_model_path`. |
| Mapeo | `src/autoprice_copilot/data/kagglex_cohort4.py` | Id y revisión fijada, nombres de particiones, `normalize_transmission`, `normalize_fuel_type`, `map_row`, `map_rows` (descarta y cuenta por fila, umbral del 5 % como parámetro) y `download_listings` (`datasets.load_dataset`). |
| Almacenamiento | `src/autoprice_copilot/data/storage.py` | Parquet con `pyarrow` directo; al leer, cada fila se valida con `CarListing`. `split_path` da el nombre de archivo de cada partición. |
| Puerto | `src/autoprice_copilot/pricing/base.py` | `PriceModel` (`Protocol`, `runtime_checkable`), `PriceEstimate` (valida `min ≤ estimado ≤ max`) y `PriceModelNotAvailableError`. |
| Baseline | `src/autoprice_copilot/pricing/baseline.py` | Pipeline de la instrucción 9, rango por cuantiles de residuos fuera de muestra, `evaluate` (MAE, R², MAE de la mediana ajustada en `train`, cobertura), `save`/`load` con validación del contenido. |
| Stub Radar | `src/autoprice_copilot/pricing/radar.py` | `estimate` lanza `NotImplementedError` con un mensaje que dice usar `PRICE_MODEL=baseline`. |
| Composition root | `src/autoprice_copilot/wiring.py` | `build_price_model(settings) -> PriceModel`. |
| Scripts | `scripts/download_data.py`, `scripts/train_price_model.py` | Puntos de entrada delgados; leen rutas de `Settings()`. Las métricas van a `settings.price_model_path.parent / "baseline_metrics.json"`. |
| Arquitectura | `pyproject.toml` (`[tool.importlinter]`), `.github/workflows/ci.yml` | 6 contratos (los 5 del plan + `independence` entre `schema` y `config`; `pricing.base` y `pricing.radar` sin `sklearn`/`joblib`). Paso `uv run lint-imports` entre `ruff format --check` y `pytest`. |
| Dependencias | `pyproject.toml`, `uv.lock` | Runtime: `datasets`, `joblib`, `numpy`, `pandas`, `pyarrow`, `pydantic-settings`, `scikit-learn`. Dev: `import-linter`. |
| Pruebas | `tests/` | Fixture de 30 filas válidas escritas a mano, `conftest.py` y 7 archivos de prueba nuevos o ampliados. |
| Docs | `docs/DATOS.md`, `README.md`, `README.es.md`, `.env.example` | Dataset, licencia, origen como hipótesis, supuestos, tablas de mapeo con conteos reales y métricas; README con la frase de honestidad. |

### Commits (en orden)

```text
d43bf54 chore: anchor data/ ignore to repo root
6fcaec2 docs: add phase 1 plan, review and decision
d59d7ae refactor(schema): split CarFeatures from CarListing
4d8f260 build: add data, ML and settings dependencies
2a812ad feat(config): add settings from environment
8e16f86 feat(data): map kagglex-cohort4 to CarListing
d2a08ec feat(data): store listings as parquet
6104763 feat(pricing): add PriceModel port and Radar stub
5f44b69 feat(pricing): add baseline price model
814007e feat(wiring): select price model from settings
8ae7154 feat(scripts): add download and training scripts
6d7d6c9 ci: enforce import-linter contracts
054a645 chore: document data and model paths in .env.example
c74da73 docs: add DATOS.md and update READMEs for phase 1
```

## Evidencia pedida por `03-decision.md`

### Instrucción 1: `.gitignore`

```text
$ git check-ignore -v data/listings/train.parquet
.gitignore:7:/data/	data/listings/train.parquet

$ git check-ignore -v src/autoprice_copilot/data/storage.py
$ echo $?
1
```

### Instrucción 2: commit del dataset verificado

Consulté la API de Hugging Face (`/api/datasets/vumichien/kagglex-cohort4` y `/commits/main`) antes de fijarlo:

```text
sha: 03b105ba360d73ae648c78bea7a817ae70b84e70   lastModified: 2024-06-18T17:02:54Z   license: apache-2.0
último commit: 03b105ba360d73ae648c78bea7a817ae70b84e70  2024-06-18T17:02:54Z  "Upload valid.csv"
```

### Instrucción 4: transmisión

Marcas de automática `A/T`, `At`, `automatic`, `CVT`, `DCT`; de manual `M/T`, `Mt`, `manual`; con `\b` y `re.IGNORECASE`. `6 Speed At/Mt` → `other` y `8-SPEED AT` → `automatic` están en la prueba parametrizada (23 casos). La tabla de los **46 valores crudos reales** con su conteo está en `docs/DATOS.md`. Busqué " at " como palabra suelta en los 46 valores: ninguno la usa como preposición.

### Instrucción 11: corrida real (con internet, sin llaves)

```text
$ uv run python scripts/download_data.py
INFO download_data: Downloading vumichien/kagglex-cohort4 at revision 03b105ba360d73ae648c78bea7a817ae70b84e70
INFO download_data: train: read=43418 mapped=43418 skipped=0 -> data\listings\train.parquet
INFO download_data: train transmission: {'automatic': 34259, 'other': 5266, 'manual': 3893}
INFO download_data: validation: read=10855 mapped=10855 skipped=0 -> data\listings\validation.parquet
INFO download_data: validation transmission: {'automatic': 8618, 'other': 1264, 'manual': 973}

$ uv run python scripts/train_price_model.py
INFO train_price_model: Training on 43418 listings, validating on 10855
INFO train_price_model: Model saved to data\models\baseline_price_model.joblib (scikit-learn 1.9.1)
INFO train_price_model: Log residual range: [-0.5262, 0.5207]
INFO train_price_model: Validation metrics (USD): {'mae': 14862.922677824872, 'r2': 0.12045012084777118, 'median_baseline_mae': 23083.6050667895, 'range_coverage': 0.7964071856287425, 'train_rows': 43418, 'validation_rows': 10855}
```

(El log de descarga también muestra las peticiones HTTP de `datasets`; las omití aquí.)

| Dato | Resultado |
|---|---|
| Nombres reales de las particiones (C2) | `train` y `validation` (`load_dataset` mapea `valid.csv` a `validation`). Constantes `TRAIN_SPLIT` y `VALIDATION_SPLIT`. |
| Tipos reales (O3) | `milage`, `model_year` y `target` son `int64` en el **100 %** de las filas de las dos particiones. No hay textos como `"51,000 mi."` ni `"$10,300"`. |
| Filas leídas / mapeadas / descartadas | `train` 43,418 / 43,418 / 0 · `validation` 10,855 / 10,855 / 0 |
| MAE baseline | 14,863 USD |
| MAE de la mediana (ajustada en `train`) | 23,084 USD |
| R² | 0.120 |
| Cobertura del rango | 79.6 % |

**El MAE del baseline es menor que el de la mediana (−36 %): el modelo aprende.** El R² es bajo por los atípicos; en `docs/DATOS.md` dejé un diagnóstico hecho una sola vez: el 1 % más caro genera el 89 % del error cuadrático, y sin ese 1 % el R² es 0.48. Ese diagnóstico no se agregó al código: no estaba en el plan.

### Instrucción 9: límite de categorías con datos reales

`model` tiene 1,803 valores en `train`. Con `max_categories=255` el `OrdinalEncoder` deja 254 categorías frecuentes y agrupa las otras 1,549 en una categoría "infrecuente". El entrenamiento corre sin error ni advertencias, así que no hizo falta cambiar de enfoque.

### Instrucción 16: verificación local

```text
$ uv sync --locked
Resolved 51 packages in 1ms
Checked 48 packages in 4ms

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
22 files already formatted

$ uv run lint-imports
Analyzed 28 files, 41 dependencies.
schema and config import nothing from the project KEPT
schema and config are independent of each other KEPT
adapters (data, pricing) are independent of each other KEPT
adapters do not import the composition root KEPT
sklearn and joblib are imported directly only by the baseline adapter KEPT
datasets (Hugging Face) is imported directly only by data KEPT
Contracts: 6 kept, 0 broken.

$ uv run pytest
collected 117 items
tests\test_config.py ....                                                [  3%]
tests\test_data_kagglex_cohort4.py ..................................... [ 35%]
.......                                                                  [ 41%]
tests\test_data_storage.py ....                                          [ 44%]
tests\test_pricing_base.py .......                                       [ 50%]
tests\test_pricing_baseline.py .............                             [ 61%]
tests\test_pricing_radar.py ..                                           [ 63%]
tests\test_schema.py ........................................            [ 97%]
tests\test_wiring.py ...                                                 [100%]
============================= 117 passed in 0.94s =============================
```

Además corrí `HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 uv run pytest -q` → `117 passed`: ninguna prueba toca Hugging Face. Corrí también `uv run pytest -W always` sobre `test_pricing_baseline.py`: sin advertencias.

**Prueba de que los contratos fallan** (agregué temporalmente `import sklearn` al final de `schema.py` e `import autoprice_copilot.schema` al final de `config.py`; después `git checkout --` de los dos, sin commit):

```text
$ uv run lint-imports
schema and config import nothing from the project KEPT
schema and config are independent of each other BROKEN
adapters (data, pricing) are independent of each other KEPT
adapters do not import the composition root KEPT
sklearn and joblib are imported directly only by the baseline adapter BROKEN
datasets (Hugging Face) is imported directly only by data KEPT
Contracts: 4 kept, 2 broken.

autoprice_copilot.config is not allowed to import autoprice_copilot.schema:
- autoprice_copilot.config -> autoprice_copilot.schema (l.26)

autoprice_copilot.schema is not allowed to import sklearn:
-   autoprice_copilot.schema -> sklearn (l.67)
$ echo $?
1
```

### Instrucción 17: PR y CI

Ver la sección "PR y CI" al final.

## Qué cambió respecto al plan y por qué

| # | Cambio | Por qué |
|---|---|---|
| D1 | Commit `docs:` con `01-plan.md`, `02-revision-antigravity.md` y `03-decision.md` (sin modificarlos) | Estaban sin rastrear en `main`. El PR de la fase debe llevar su documentación de flujo. |
| D2 | Archivo de pruebas extra: `tests/test_pricing_base.py` | Las reglas de `PriceEstimate` (`min ≤ estimado ≤ max`, positivos, finitos, moneda válida) son parte del puerto, no del baseline. Probarlas por separado deja claro qué exige el contrato a **cualquier** implementación. |
| D3 | `TooManyInvalidRowsError(RuntimeError)`, excepción propia en `data/kagglex_cohort4.py` | El plan decía "error claro". Una excepción con nombre cumple la regla de clean code ("errores explícitos: excepciones propias") y permite probar exactamente ese caso. |
| D4 | `evaluate` es un método aparte de `train` y devuelve `BaselineMetrics` (Pydantic) | Así el `DummyRegressor` de mediana recibe `train` y `validation` explícitamente (R3a) y no hay forma de mezclarlos. `model_dump_json` escribe el JSON de métricas sin código extra. |
| D5 | `BaselinePriceModel` es un `dataclass(frozen=True)`; el archivo guardado es un `dict` con sus campos | `load` compara las claves del archivo con los campos de la clase. Si alguien agrega un campo, la validación se actualiza sola (DRY). `training_sources` es una tupla: si algún día se entrena con varias fuentes, quedan todas registradas. |
| D6 | `pandas` se queda en `pricing/baseline.py` | Lo permite `03-decision.md` (R1, a criterio): le da nombres de columna al `ColumnTransformer`. Lo importa el código, así que se declara. `storage.py` usa `pyarrow` directo, como se pidió. |
| D7 | `MAX_CATEGORIES = 255` | El valor por defecto de `max_bins` de `HistGradientBoostingRegressor`. Verificado con los datos reales (instrucción 9). |
| D8 | Helper `split_path(listings_dir, split)` en `storage.py` | Los dos scripts arman la misma ruta; así el nombre de archivo vive en un solo lugar. |
| D9 | Commits `build:` (dependencias) y `chore:` (`.env.example`) aparte | Commits pequeños, uno por tema. |
| D10 | `README` explica `uv run --env-file .env` | Consecuencia de no usar `env_file` (decisión 12 del plan); sin esto el usuario no sabría cómo usar su `.env`. |
| D11 | `fuel_type` también trata `-` (guion normal) como "sin dato" | Además de `–` (guion largo, U+2013, el que realmente aparece). Es el mismo marcador escrito con otra tecla; no aparece hoy en los datos. |

Nada de lo que `03-decision.md` dejó fuera de alcance se implementó.

## Cómo correrlo (Windows / PowerShell)

```powershell
cd <ruta-al-repo>
git checkout fase-1-datos-precio
uv sync

# Verificación (sin internet ni llaves)
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
uv run pytest

# Datos y modelo (con internet, sin llaves). Todo queda en data\, fuera de git.
uv run python scripts/download_data.py
uv run python scripts/train_price_model.py
Get-Content data\models\baseline_metrics.json

# Probar el modelo entrenado desde Python
uv run python -c "from autoprice_copilot.config import Settings; from autoprice_copilot.schema import CarFeatures; from autoprice_copilot.wiring import build_price_model; m = build_price_model(Settings()); print(m.estimate(CarFeatures(make='Toyota', model='Camry SE', year=2019, mileage_km=60000, transmission='automatic', fuel_type='gasoline')))"

# Elegir el stub de Radar (lanza NotImplementedError al estimar)
$env:PRICE_MODEL = "radar"
uv run python -c "from autoprice_copilot.config import Settings; from autoprice_copilot.wiring import build_price_model; print(type(build_price_model(Settings())).__name__)"
Remove-Item Env:PRICE_MODEL
```

## Riesgos y dudas

1. **R² bajo (0.12).** No es un bug: lo explican los atípicos (diagnóstico en `docs/DATOS.md`). Cumple el criterio de `03-decision.md` (MAE menor que el de la mediana). Mejorarlo requiere cosas fuera del alcance (columnas que no están en el esquema, filtrar atípicos, hiperparámetros).
2. **Tamaño del CI.** Las dependencias nuevas (`datasets`, `pandas`, `pyarrow`, `scikit-learn`, `scipy`) alargan `uv sync`. Con la caché de `setup-uv` debería ser aceptable; el tiempo real queda en el CI del PR.
3. **`uv` eligió versiones distintas para 3.11.** `numpy` 2.4.6 y `scipy` 1.17.1 para Python < 3.12; `numpy` 2.5.5 y `scipy` 1.18.1 para 3.12+. Lo resolvió `uv lock` solo (la matriz del CI lo comprueba). No requiere acción.
4. **Log ruidoso de la descarga.** `datasets` registra cada petición HTTP en nivel INFO. No lo silencié: sería configuración de una librería externa sin valor para la fase.

## PR y CI

- **PR:** #1, `fase-1-datos-precio` → `main` (https://github.com/Ace-jorge/autoprice-copilot/pull/1). Sin merge: espera `/revisa-codigo` y `06-veredicto.md`.
- **CI del PR** (evento `pull_request`, run `45333404320`, commit `d015348`): **verde en los dos jobs**.

| Job | `Show Python version` | `ruff check` | `ruff format --check` | `lint-imports` | `pytest` | Tiempo |
|---|---|---|---|---|---|---|
| Python 3.11 | `Python 3.11.18` | All checks passed! | 22 files already formatted | 6 kept, 0 broken | 117 passed | 19 s |
| Python 3.12 | `Python 3.12.16` | All checks passed! | 22 files already formatted | 6 kept, 0 broken | 117 passed | 20 s |

La corrida del `push` a la rama (run `45333363780`) también quedó en verde en los dos jobs. El riesgo 2 (tiempo del CI) no se materializó: cada job tarda unos 20 s con la caché de `setup-uv`.

Este commit (solo documentación) vuelve a disparar el CI; su resultado se ve en el PR.

## Correcciones (ronda 2)

Aplico solo las instrucciones de `06-veredicto.md` (ronda 1). No toqué O2 (`_describe`) ni C3 (`load_listings`): el coordinador los dejó fuera de alcance.

### Commits nuevos (en orden)

| Commit | Instrucción | Qué cambia |
|---|---|---|
| `refactor(wiring): name both price models and fail on unknown ones` | 1 (R1) | `build_price_model` comprueba `"radar"` y `"baseline"` por nombre y termina con `raise ValueError(f"Unsupported price model: {settings.price_model!r}")`. Las tres pruebas de `test_wiring.py` pasan sin cambios. |
| `test(pricing): cover the pipeline type check when loading a model` | 2 (R2) | Tercer caso `no-pipeline` en `test_load_rejects_files_that_are_not_a_baseline_model`. |
| `build(import-linter): forbid datasets in data.storage` | 3 (O1) | `autoprice_copilot.data.storage` entra a `source_modules` del contrato de `datasets`, que ahora se llama `datasets (Hugging Face) is imported directly only by the data mapping module`. |
| `docs: add phase 1 code review and coordinator verdict (round 1)` | 4 | `05-revision-codigo-antigravity.md` y `06-veredicto.md`, sin modificarlos. |
| `docs: record phase 1 round 2 corrections` | 5 | Esta sección y el ajuste de `docs/explicaciones/fase-1.md` (fragmento de `wiring.py` y tabla de principios). |

### Instrucción 2: cómo se arma el caso `no-pipeline`

La prueba recibe una función que construye el contenido a partir del modelo entrenado de `trained_baseline`. El caso nuevo parte de **todos** los campos reales y solo reemplaza `pipeline`, sin copiar la lista de campos a mano:

```python
pytest.param(lambda model: {**vars(model), "pipeline": None}, id="no-pipeline"),
```

**Comprobación de que la prueba ejercita la rama correcta:** cambié temporalmente `if not isinstance(artifact["pipeline"], TransformedTargetRegressor):` por `if False:` en `baseline.py`. Solo falló el caso nuevo; los otros dos siguen fallando antes, en la comprobación de claves. Después revertí con `git checkout --`, sin commit:

```text
$ uv run pytest -q tests/test_pricing_baseline.py -k rejects
FAILED tests/test_pricing_baseline.py::test_load_rejects_files_that_are_not_a_baseline_model[no-pipeline]
1 failed, 4 passed, 9 deselected
```

### Instrucción 3: el contrato falla si `storage.py` importa `datasets`

Agregué temporalmente `import datasets` en `src/autoprice_copilot/data/storage.py` y revertí con `git checkout --`, sin commit:

```text
$ uv run lint-imports
schema and config import nothing from the project KEPT
schema and config are independent of each other KEPT
adapters (data, pricing) are independent of each other KEPT
adapters do not import the composition root KEPT
sklearn and joblib are imported directly only by the baseline adapter KEPT
datasets (Hugging Face) is imported directly only by the data mapping module BROKEN

Contracts: 5 kept, 1 broken.

autoprice_copilot.data.storage is not allowed to import datasets:

-   autoprice_copilot.data.storage -> datasets (l.10)
```

### Verificación local

```text
$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
22 files already formatted

$ uv run lint-imports
schema and config import nothing from the project KEPT
schema and config are independent of each other KEPT
adapters (data, pricing) are independent of each other KEPT
adapters do not import the composition root KEPT
sklearn and joblib are imported directly only by the baseline adapter KEPT
datasets (Hugging Face) is imported directly only by the data mapping module KEPT
Contracts: 6 kept, 0 broken.

$ uv run pytest
collected 118 items
tests\test_config.py ....                                                [  3%]
tests\test_data_kagglex_cohort4.py ..................................... [ 34%]
.......                                                                  [ 40%]
tests\test_data_storage.py ....                                          [ 44%]
tests\test_pricing_base.py .......                                       [ 50%]
tests\test_pricing_baseline.py ..............                            [ 61%]
tests\test_pricing_radar.py ..                                           [ 63%]
tests\test_schema.py ........................................            [ 97%]
tests\test_wiring.py ...                                                 [100%]
============================= 118 passed in 1.22s =============================
```

117 → 118 pruebas: la única nueva es el caso `no-pipeline`. Con `HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1` también pasan las 118.

### CI del PR #1 en el nuevo head

Head `3b68bed`. **Verde** en los 4 jobs: Python 3.11 y 3.12, en el evento `pull_request` (run `45488725456`) y en el `push` (run `45488712529`).

| Job (`pull_request`) | Python | `ruff check` | `ruff format --check` | `lint-imports` | `pytest` | Tiempo |
|---|---|---|---|---|---|---|
| Python 3.11 | `3.11.18` | All checks passed! | 22 files already formatted | 6 kept, 0 broken | 118 passed | 20 s |
| Python 3.12 | `3.12.16` | All checks passed! | 22 files already formatted | 6 kept, 0 broken | 118 passed | 20 s |

Este commit (solo documentación) vuelve a disparar el CI; su resultado se ve en el PR. Sin merge: espera la ronda 2 de `05` y `06`.
