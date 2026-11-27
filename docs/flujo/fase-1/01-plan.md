# Fase 1 — Plan: datos de Hugging Face y modelo de precio baseline

> Autor: desarrollador (Claude Code). Estado: pendiente de revisión.
> Fuentes: `docs/PROYECTO.md` (incluido el commit `87577cf`: separación `CarFeatures`/`CarListing`, sección "Arquitectura y principios de diseño", un PR por fase), `CLAUDE.md`, `docs/flujo/fase-0/*` y `docs/explicaciones/fase-0.md`.
> Rutas locales escritas como `<ruta-al-repo>`.

## Objetivo

Que el proyecto tenga **datos reales y un modelo de precio** detrás de una interfaz intercambiable, listos para que la fase 2 los use como tools:

1. **Esquema:** separar `CarFeatures` (lo que se sabe de un auto sin precio) de `CarListing(CarFeatures)` (anuncio con precio). Esto resuelve la tensión O1 de la fase 0: `estimate()` recibe `CarFeatures`.
2. **Configuración y composition root:** `config.py` (pydantic-settings, desde variables de entorno) y `wiring.py` (el único lugar que elige la implementación concreta de `PriceModel`).
3. **Datos:** `scripts/download_data.py` descarga el dataset de Hugging Face con `datasets`, lo mapea a `CarListing` en `data/` y lo guarda en `data/listings/` (fuera de git). `docs/DATOS.md` documenta dataset, licencia, filas, columnas y mapeo.
4. **Modelo de precio:** `PriceModel` (Protocol) + `PriceEstimate`, `BaselinePriceModel` (scikit-learn, entrenado con `CarListing`, con rango mínimo/máximo) y `AutoPriceRadarModel` (stub). `scripts/train_price_model.py` entrena, guarda el modelo y reporta MAE y R², que se copian a `docs/DATOS.md`.
5. **Reglas de arquitectura en CI:** contratos de `import-linter` en `pyproject.toml` y paso `uv run lint-imports` en el workflow.

**Tecnologías de la vacante que cubre:** Python, datos de Hugging Face (`datasets`), ML clásico (scikit-learn), más prácticas que se esperan de un AI Engineer: datos versionados por revisión, modelo detrás de una interfaz, configuración por entorno y reglas de arquitectura verificadas en CI.

## Investigación del dataset (hecha para este plan)

Revisé las fichas y la API de Hugging Face el 2026-11-23. Lo verificado:

| Dataset | Licencia (ficha) | Origen | Filas | ¿Tiene los campos (c)? | Notas |
|---|---|---|---|---|---|
| `vumichien/kagglex-cohort4` (candidato de la spec) | `apache-2.0` | **No documentado** (README vacío). El nombre apunta al "KaggleX Skill Assessment Challenge" (cohorte 4), una competencia de Kaggle | 54,273 (`train` 43,418 + `validation` 10,855) | Sí: `brand`, `model`, `model_year`, `milage`, `transmission`, `fuel_type`, `target` (precio). Las dos particiones traen precio (verifiqué los encabezados de `train.csv` y `valid.csv`) | `transmission` sin nulos (45 valores de texto libre). Precio: mín. 2,000, mediana 28,000, máx. 2,954,083. Moneda y unidad de `milage` **no declaradas** |
| `KTHESAT/usa-used-car-market-cars-com` | `cc-by-4.0` | Cars.com, EE.UU. | ~1.6 M | Casi: `transmission` viene **vacía** en todas las filas de muestra | Mezcla autos nuevos y usados (`stock_type`); archivo de 139 MB |
| `rebrowser/carguruscom-dataset` | `cc-by-nc-4.0` (solo uso no comercial) | CarGurus.com, EE.UU., hecho por un proveedor de *scraping* | 30 k (muestra) | Sí, y trae ciudad del vendedor | La ficha pide además cumplir los términos de servicio de CarGurus; `transmission` es texto libre |
| `RafaelJaime/coches-market` | `cc-by-nc-4.0` | coches.net, España | El visor muestra 0 filas | — | Precio en euros: el esquema solo admite `USD`/`MXN` |

**No encontré** un dataset tabular de autos usados de México o LatAm en Hugging Face (criterio b).

**Propuesta:** usar `vumichien/kagglex-cohort4`, fijado a una revisión concreta del repositorio (commit `03b105ba360d73ae648c78bea7a817ae70b84e70`, se verifica al implementar). Es el candidato que nombra la especificación, declara una licencia permisiva y es el único que trae **todos** los campos obligatorios llenos, incluida la transmisión. Su punto débil es el origen no documentado; lo expongo en "Riesgos y dudas" (duda 1) porque es una decisión del usuario o del coordinador, no mía.

**Dataset para el RAG:** no se busca en esta fase. Es de la fase 3.

## Archivos

| Archivo | Acción | Para qué sirve |
|---|---|---|
| `.gitignore` | modificar | Cambiar `data/` por `/data/`. Hoy `data/` ignora **cualquier** carpeta llamada `data`, incluida `src/autoprice_copilot/data/`: el código de mapeo nunca llegaría a git. |
| `pyproject.toml` | modificar | Dependencias nuevas, `import-linter` en `dev` y sus contratos (`[tool.importlinter]`). |
| `uv.lock` | modificar (lo genera `uv`) | Versiones exactas de las dependencias nuevas. |
| `.github/workflows/ci.yml` | modificar | Paso `uv run lint-imports` después de `ruff format --check` y antes de `pytest`. |
| `.env.example` | modificar | Agregar `LISTINGS_DIR` y `PRICE_MODEL_PATH` con sus valores por defecto (no son secretos). |
| `src/autoprice_copilot/schema.py` | modificar | `CarFeatures` (campos sin precio + validadores) y `CarListing(CarFeatures)` (agrega `price`, `currency`, `source`). |
| `src/autoprice_copilot/config.py` | crear | `Settings` (pydantic-settings): `price_model`, `listings_dir`, `price_model_path`. |
| `src/autoprice_copilot/wiring.py` | crear | `build_price_model(settings) -> PriceModel`: elige `BaselinePriceModel` o `AutoPriceRadarModel` según `PRICE_MODEL`. |
| `src/autoprice_copilot/data/__init__.py` | crear | Paquete de mapeos (solo docstring). |
| `src/autoprice_copilot/data/kagglex_cohort4.py` | crear | Todo lo específico de este dataset: id y revisión, descarga con `datasets.load_dataset`, normalización de transmisión y combustible, millas → km y mapeo fila cruda → `CarListing`. |
| `src/autoprice_copilot/data/storage.py` | crear | `save_listings` / `load_listings`: guardar y leer `list[CarListing]` en Parquet. Al leer, cada fila se vuelve a validar con `CarListing`. |
| `src/autoprice_copilot/pricing/__init__.py` | crear | Paquete (solo docstring, **sin reexportar** adaptadores; ver decisión 9). |
| `src/autoprice_copilot/pricing/base.py` | crear | El puerto: `PriceModel` (Protocol), `PriceEstimate` (Pydantic) y `PriceModelNotAvailableError`. |
| `src/autoprice_copilot/pricing/baseline.py` | crear | `BaselinePriceModel`: entrenamiento, métricas, `estimate`, `save` y `load`. Es el único módulo que importa `sklearn` y `joblib`. |
| `src/autoprice_copilot/pricing/radar.py` | crear | `AutoPriceRadarModel`: stub documentado que lanza `NotImplementedError`. |
| `scripts/download_data.py` | crear | Punto de entrada delgado: llama a `data/` para descargar, mapear y guardar, y registra en el log el resumen (filas leídas, mapeadas, descartadas, distribución de transmisión). |
| `scripts/train_price_model.py` | crear | Punto de entrada delgado: lee los anuncios, entrena el baseline, guarda el modelo y escribe las métricas en `data/models/baseline_metrics.json` y en el log. |
| `tests/fixtures/kagglex_cohort4_sample.csv` | crear | ~30 filas **escritas a mano** con las columnas crudas del dataset. Cubren los casos borde del mapeo (cada tipo de transmisión, combustibles vacíos o `–`, precio 0, año imposible). |
| `tests/conftest.py` | crear | Fixtures compartidas: filas crudas del CSV, anuncios mapeados y un baseline entrenado con ellos. |
| `tests/test_schema.py` | modificar | Pruebas de `CarFeatures` y de la herencia; las 29 actuales siguen. |
| `tests/test_config.py` | crear | Valores por defecto, lectura de variables de entorno y rechazo de valores inválidos. |
| `tests/test_data_kagglex_cohort4.py` | crear | Mapeo, normalizaciones, descarte de filas inválidas y descarga con `load_dataset` mockeado. |
| `tests/test_data_storage.py` | crear | Ida y vuelta de Parquet y rechazo de un archivo con filas inválidas. |
| `tests/test_pricing_baseline.py` | crear | Contrato de `estimate`, rango, moneda, métricas, guardar y cargar. |
| `tests/test_pricing_radar.py` | crear | El stub cumple el Protocol y lanza `NotImplementedError` con un mensaje claro. |
| `tests/test_wiring.py` | crear | Selección por configuración y error claro si falta el archivo del modelo. |
| `docs/DATOS.md` | crear | Dataset, URL, revisión, licencia, filas, columnas originales, mapeo, supuestos y métricas del baseline. |
| `README.md` / `README.es.md` | modificar | Pasos `download_data.py` y `train_price_model.py`, y la frase de honestidad de la spec: "datos de EE.UU. como proxy; esquema listo para datos mexicanos de AutoPrice Radar". Siguen siendo mínimos. |
| `docs/flujo/fase-1/04-implementacion.md` | crear (al implementar) | Reporte de implementación. |
| `docs/explicaciones/fase-1.md` | crear (al implementar) | Explicación en español sencillo, sección "Arquitectura y principios en esta fase" y preguntas de entrevista. |

**No se crean** `rag/`, `providers/`, `tools/`, `agent/`, `mcp_server/`, `api/` ni `app/`. Nacen en su fase.

## Decisiones técnicas

### 1. Dataset: `vumichien/kagglex-cohort4` fijado por revisión
- **Elegido:** ver "Investigación del dataset". Se usan **las dos particiones del origen**: `train` para entrenar y `validation` para medir. El id y la revisión son constantes de `data/kagglex_cohort4.py`, porque pertenecen al mapeo: cambiar de dataset obliga a escribir otro mapeo, no a cambiar una variable.
- **Por qué fijar la revisión:** si el autor del dataset sube cambios, las métricas de `docs/DATOS.md` dejarían de ser reproducibles. Es el mismo principio que `uv.lock`, aplicado a los datos.
- **Descartados:** `KTHESAT/...` (transmisión vacía: el campo es obligatorio y todo quedaría como `other`; además mezcla autos nuevos); `rebrowser/...` (solo uso no comercial y depende de los términos de servicio de un tercero; queda como **respaldo** si se rechaza la propuesta); `RafaelJaime/...` (euros, fuera del esquema, y sin filas visibles); juntar la partición de validación con la de entrenamiento y hacer un split propio (el origen ya trae uno etiquetado; rehacerlo es trabajo sin beneficio).

### 2. Separación `CarFeatures` / `CarListing` por herencia
- `CarFeatures` se queda con `model_config` (`extra="forbid"`, `frozen=True`, `str_strip_whitespace=True`), los campos de la tabla de la spec, `_blank_to_none` y `_check_year`. `CarListing(CarFeatures)` agrega `price` (`gt=0`, `allow_inf_nan=False`), `currency` y `source`, y hereda la configuración y los validadores.
- Consecuencias que se prueban: un `CarListing` **es** un `CarFeatures`; `CarFeatures(price=...)` falla por `extra="forbid"`, así que no hay forma de colar un precio en la entrada del modelo.
- **Descartados:** composición (`CarListing` con un campo `features: CarFeatures`), porque cambia la forma plana del anuncio y la spec pide herencia explícitamente; dos modelos independientes con campos duplicados (viola DRY y pueden divergir).

### 3. Mapeo del dataset (`data/kagglex_cohort4.py`)

| Columna cruda | Campo | Regla |
|---|---|---|
| `brand` | `make` | tal cual (el esquema quita espacios) |
| `model` | `model` | tal cual. En este dataset el texto incluye la versión ("Highlander SE", "X3 xDrive30i"); **no se separa** (ver duda 4) |
| — | `version` | `None` |
| `model_year` | `year` | entero |
| `milage` | `mileage_km` | `round(millas × 1.609344)`. Supuesto: viene en millas (duda 2) |
| `transmission` | `transmission` | tabla de abajo |
| `fuel_type` | `fuel_type` | minúsculas; `–`, `not supported`, vacío o nulo → `None` |
| — | `city`, `cosmetic_condition` | `None` (no se inventa) |
| `target` | `price` | número |
| — | `currency` | `"USD"` (supuesto, duda 2) |
| — | `source` | `"vumichien/kagglex-cohort4"` |
| `id`, `engine`, `ext_col`, `int_col`, `accident`, `clean_title` | — | se descartan: el esquema no tiene esos campos (duda 5) |

**Transmisión** (texto libre → `manual` / `automatic` / `other`), con reglas por palabras completas y sin distinguir mayúsculas:
- `manual` si aparece `M/T`, `manual` o `Mt`, **y** no aparece ninguna marca de automática.
- `automatic` si aparece `A/T`, `automatic`, `CVT` o `DCT`, **y** no aparece ninguna marca de manual.
- `other` en cualquier otro caso: si aparecen las dos (`6 Speed At/Mt`), si no se puede saber (`Transmission w/Dual Shift Mode`, `Transmission Overdrive Switch`, `6-Speed`, `F`, `–`, `SCHEDULED FOR OR IN PRODUCTION`).

Con las estadísticas de la partición `train`, esto da aproximadamente 9 % `manual`, 12 % `other` y el resto `automatic`. La distribución real la registra `download_data.py` y va a `docs/DATOS.md`.

- **Filas inválidas:** cada fila se valida con `CarListing`. Si falla, se descarta, se cuenta y se registra en el log el motivo resumido. Nunca se "arregla" un valor para que pase. El script termina con error si se descarta más del 5 % (constante `MAX_SKIPPED_FRACTION`), porque eso indicaría un mapeo roto y no ruido.
- **Atípicos:** no se filtran en esta fase (hay precios de hasta 2.95 M). El modelo usa logaritmo del precio (decisión 6), que reduce su efecto sin borrar datos reales. Se documenta.
- **Descartado:** `pandas` para mapear (con `apply`). Una función pura `map_row(raw: Mapping) -> CarListing` es más fácil de probar y de leer, y 54 k filas se procesan en segundos.

### 4. Descarga: `datasets` dentro de `data/`, script delgado
- `data/kagglex_cohort4.py` expone `download_listings(revision=...) -> dict[str, MappingResult]`, que llama a `datasets.load_dataset(SOURCE_ID, revision=REVISION)` y mapea cada partición. `scripts/download_data.py` solo configura el log, llama a esa función y a `storage.save_listings`.
- **Por qué no en el script:** la spec permite `datasets` en `data/` y en `scripts/`. Dentro de `src/` la lógica se puede importar y probar de forma normal, con `load_dataset` mockeado. Un script fuera del paquete obligaría a cargarlo en las pruebas por ruta de archivo.

### 5. Almacenamiento: Parquet en `data/listings/{train,validation}.parquet`
- `pandas.DataFrame.to_parquet` (con `pyarrow`). Al leer, cada fila pasa por `CarListing.model_validate`: lo que llega al modelo de precio y, en la fase 2, a `search_similar_listings`, siempre cumple el esquema.
- **Descartados:** CSV (pierde tipos: los `None` y los enteros vuelven como texto o `NaN`); JSONL (sirve, pero es más grande y más lento); guardar con `datasets` (ataría el almacenamiento a la librería de descarga).

### 6. `BaselinePriceModel`: `HistGradientBoostingRegressor` sobre el logaritmo del precio
- **Variables (X):** `make`, `model`, `transmission`, `fuel_type` (categóricas) y `year`, `mileage_km` (numéricas). `version`, `city` y `cosmetic_condition` no entran porque en este dataset siempre son `None`; se documenta que AutoPrice Radar podría usarlas. La lista vive en una constante.
- **Pipeline:** `OrdinalEncoder` (desconocidos y nulos como valor faltante, con `max_categories` para que `model`, que tiene más de mil valores, no supere el límite de 255 categorías del modelo) → `HistGradientBoostingRegressor` con `categorical_features` y `random_state` fijo. Todo envuelto en `TransformedTargetRegressor(func=np.log, inverse_func=np.exp)`.
- **Por qué logaritmo:** los autos se deprecian en porcentaje, no en pesos fijos, y los precios tienen una cola muy larga. Con el logaritmo, un error de 10 % pesa igual en un auto barato que en uno caro.
- **Por qué este modelo:** capta la depreciación no lineal y las interacciones (una marca de lujo pierde valor más rápido), maneja categorías y valores faltantes de forma nativa y no necesita escalar variables. Sigue siendo un solo estimador de scikit-learn.
- **Descartados:** `Ridge` con one-hot (más simple de explicar, pero supone efectos aditivos y la mayoría de las interacciones se pierden; se menciona en la explicación como alternativa); `RandomForest` (más pesado de guardar y más lento sin mejora esperada); XGBoost/LightGBM (dependencia extra, y la spec pide scikit-learn).

### 7. Rango del precio: cuantiles de los residuos
- Durante el entrenamiento se calculan predicciones **fuera de muestra** sobre `train` (`cross_val_predict`, 5 particiones) y los cuantiles 10 y 90 del residuo en logaritmo (`log(real) − log(predicho)`). Se guardan junto con el modelo.
- `estimate` devuelve `precio × exp(q10)` y `precio × exp(q90)`, ajustados para que siempre se cumpla `mínimo ≤ estimado ≤ máximo`.
- Es un rango empírico de aproximadamente 80 %. Se mide su **cobertura real** en `validation` (qué porcentaje de precios reales cae dentro) y se reporta en `docs/DATOS.md`.
- **Descartados:** dos modelos extra con pérdida de cuantil (triplica el entrenamiento y el archivo guardado); un ±X % fijo (no está respaldado por los datos); intervalos conformales con una librería (`mapie`: otra dependencia para lo mismo).

### 8. Métricas y su registro
- Sobre `validation`, en la escala original del precio: **MAE** y **R²** (las que pide la spec), más el MAE de un `DummyRegressor` que siempre predice la mediana (la referencia mínima a superar) y la cobertura del rango.
- `train_price_model.py` escribe `data/models/baseline_metrics.json` y las muestra en el log. El desarrollador las copia a `docs/DATOS.md` junto con la revisión del dataset y la versión de scikit-learn.
- **Descartado:** que el script edite `docs/DATOS.md` solo. Generar Markdown desde código es más código y más pruebas, para algo que se corre una vez por fase.

### 9. Puerto `PriceModel` en `pricing/base.py`
- `PriceModel` es un `Protocol` con `@runtime_checkable` y un solo método `estimate(features: CarFeatures) -> PriceEstimate` (SOLID I). `runtime_checkable` permite comprobar en las pruebas que los dos adaptadores cumplen el contrato (SOLID L).
- `PriceEstimate` (Pydantic, `frozen`): `estimated_price`, `min_price`, `max_price` (> 0, finitos), `currency` (el mismo `Literal` de `schema.py`) y `model_name`. Un validador exige `min ≤ estimado ≤ máximo`.
- `pricing/__init__.py` **no** reexporta nada. Si reexportara `BaselinePriceModel`, cualquier `import autoprice_copilot.pricing` cargaría `sklearn`, y las tools de la fase 2 (que solo pueden ver el puerto) lo arrastrarían sin querer.
- **Descartados:** clase base abstracta (`ABC`): obliga a heredar, y el Protocol permite que el modelo de Radar viva en otro repositorio sin importar este; un `dataclass` para `PriceEstimate` (no valida, y en la fase 2 se serializa a JSON para el LLM).

### 10. Errores: `NotImplementedError` en Radar y `PriceModelNotAvailableError` al cargar
- `AutoPriceRadarModel.estimate` lanza `NotImplementedError` con un mensaje claro ("AutoPrice Radar model is not connected yet; set PRICE_MODEL=baseline"), como dice la spec. Se construye sin error, así que el cableado funciona y la falla aparece al usarlo; la fase 2 la convierte en error estructurado para el LLM.
- `BaselinePriceModel.load(path)` lanza `PriceModelNotAvailableError` (excepción propia, en `pricing/base.py`) si el archivo no existe, con la instrucción de correr `download_data.py` y `train_price_model.py`. `wiring.py` falla en el arranque, no en la primera pregunta.
- El docstring del Protocol documenta que `estimate` puede lanzar `NotImplementedError` cuando la implementación aún no está conectada. Así los dos adaptadores tienen el mismo contrato de errores (SOLID L).
- **Descartados:** que Radar lance la excepción propia (contradice la letra de la spec); una jerarquía de excepciones (YAGNI con dos casos).

### 11. Guardar el modelo con `joblib`
- `save(path)` guarda un solo objeto con el pipeline, los cuantiles, la moneda, `model_name`, el id y la revisión del dataset. `load(path)` lo valida al leerlo.
- `joblib` usa `pickle`, que puede ejecutar código al cargar: solo se carga el archivo que genera nuestro propio script en `data/models/` (fuera de git). Se dice en el docstring y en `docs/DATOS.md`.
- Si hay anuncios con más de una moneda en el entrenamiento, `train` lanza `ValueError`. Mezclar USD y MXN en una regresión no tiene sentido.
- **Descartados:** `skops` (formato seguro, pero otra dependencia y más fricción para un archivo propio); ONNX (exportar el pipeline completo es mucho más complejo).

### 12. `config.py` con pydantic-settings, sin `env_file`
- `Settings(BaseSettings)` con `price_model: Literal["baseline", "radar"] = "baseline"`, `listings_dir: Path = Path("data/listings")` y `price_model_path: Path = Path("data/models/baseline_price_model.joblib")`. Las variables que no son de esta fase (`NVIDIA_API_KEY`, etc.) se ignoran.
- **No se configura `env_file`:** `CLAUDE.md` dice que las llaves se leen solo desde variables de entorno. Para usar el `.env` en local está `uv run --env-file .env ...`. Se documenta en el README.
- **Descartados:** `os.environ` a mano (sin validación ni tipos); agregar ya los campos de proveedores y modelos de LLM (YAGNI, son de la fase 2); un singleton con `lru_cache` (`wiring.py` recibe `Settings` por parámetro, lo que facilita las pruebas).

### 13. `wiring.py`
- Una función `build_price_model(settings: Settings) -> PriceModel` con un `if` por opción. Es el único lugar fuera de los scripts que importa adaptadores concretos.
- **Descartados:** un registro de plugins o un diccionario de fábricas (dos opciones no lo justifican: KISS); un contenedor de inyección de dependencias (librería extra sin beneficio).

### 14. Contratos de `import-linter`
`root_package = "autoprice_copilot"` e `include_external_packages = true`. Contratos para los módulos que **existen** en esta fase:

| Contrato | Tipo | Qué asegura |
|---|---|---|
| Núcleo sin dependencias internas | `forbidden` | `schema` y `config` no importan nada del proyecto (`data`, `pricing`, `wiring`) |
| Adaptadores independientes | `independence` | `data` y `pricing` no se importan entre sí |
| Adaptadores no ven el composition root | `forbidden` | `data` y `pricing` no importan `wiring` |
| `sklearn` y `joblib` solo en `pricing` | `forbidden`, `allow_indirect_imports = true` | `schema`, `config`, `data` y `wiring` no los importan directamente |
| `datasets` solo en `data` | `forbidden`, `allow_indirect_imports = true` | `schema`, `config`, `pricing` y `wiring` no lo importan directamente |

- `allow_indirect_imports = true` en los de librerías porque `wiring → pricing.baseline → sklearn` es justo la cadena permitida: lo prohibido es importar la librería **directamente** fuera de su adaptador.
- **Descartado:** escribir ya los contratos de `rag`, `providers`, `tools`, `agent`, `api` y `mcp_server`. `import-linter` puede fallar si un contrato nombra módulos que no existen, y escribir reglas para código que no existe es YAGNI. Cada fase agrega los contratos de sus módulos.
- Los scripts de `scripts/` quedan fuera del análisis (no están en el paquete). `train_price_model.py` importa `pricing.baseline` directamente: entrenar es un paso offline de construcción del modelo, no un uso del puerto, así que no pasa por `wiring.py`. Lo dejo explícito por la regla de "Composition root".

### 15. Dependencias
- **Runtime:** se agregan `pydantic-settings`, `datasets`, `scikit-learn`, `joblib`, `numpy`, `pandas` y `pyarrow`. Algunas ya llegan como transitivas, pero se declaran todas las que el código importa o necesita directamente, para no depender de lo que traiga otra librería.
- **Dev:** `import-linter`.
- **Descartado:** un grupo opcional `data` para `datasets`. Como vive en `src/autoprice_copilot/data/`, el paquete fallaría al importarse sin él. KISS.

### 16. Rama, commits y PR
- Rama `fase-1-datos-precio` desde `main`. Un PR hacia `main` al terminar la implementación.
- Commits previstos (Conventional Commits): `chore: anchor data/ ignore to repo root` (primero, para que `src/.../data/` se pueda rastrear) → `refactor(schema): split CarFeatures from CarListing` → `feat(config): add settings from environment` → `feat(data): map kagglex-cohort4 to CarListing` → `feat(data): store listings as parquet` → `feat(pricing): add PriceModel port and Radar stub` → `feat(pricing): add baseline price model` → `feat(wiring): select price model from settings` → `feat(scripts): add download and training scripts` → `ci: enforce import-linter contracts` → `docs: add DATOS.md, phase 1 notes and explanation`.

### Reglas de "Arquitectura y principios" que este plan rompe o tensiona
- **Ninguna se rompe.** Dos puntos que se podrían leer como excepciones, explicados arriba: `scripts/train_price_model.py` usa el adaptador concreto sin pasar por `wiring.py` (decisión 14), y los contratos de `import-linter` cubren solo los módulos que existen (decisión 14).

## Plan de pruebas

Nada usa red ni llaves. Lo externo es **la descarga de Hugging Face**: se mockea `load_dataset` en `data/kagglex_cohort4.py` con `monkeypatch`, devolviendo las filas del CSV de `tests/fixtures/`. El modelo se entrena de verdad sobre las ~30 filas del fixture (tarda menos de un segundo), así que las pruebas de `pricing/` no necesitan mocks.

**`tests/test_schema.py`** (las 29 actuales siguen, apuntando a `CarListing`), más:
- `CarFeatures` válido sin precio, moneda ni fuente.
- `CarFeatures` rechaza `price` (y `currency`) por `extra="forbid"`.
- `CarFeatures` aplica las mismas reglas que antes: año, kilometraje, transmisión y opcionales vacíos → `None` (parametrizado).
- `isinstance(listing, CarFeatures)` es verdadero.

**`tests/test_config.py`**:
- Valores por defecto (`price_model == "baseline"`, rutas por defecto).
- `PRICE_MODEL=radar` y `PRICE_MODEL_PATH=...` desde el entorno (`monkeypatch.setenv`).
- `PRICE_MODEL=xgboost` → `ValidationError`.

**`tests/test_data_kagglex_cohort4.py`**:
- Una fila cruda completa → `CarListing` con `currency == "USD"`, `source` correcto, `version`, `city` y `cosmetic_condition` en `None`.
- Millas → km: `10_000` → `16_093`.
- Transmisión, parametrizado con todos los casos de la decisión 3 (`A/T`, `6-Speed M/T`, `6 Speed Mt`, `CVT-F`, `7-Speed DCT Automatic`, `6 Speed At/Mt`, `Transmission w/Dual Shift Mode`, `–`, vacío...).
- Combustible: `Gasoline` → `gasoline`; `–`, `not supported`, vacío y nulo → `None`.
- Filas inválidas del fixture (precio 0, año 1850, marca vacía) se descartan y se cuentan; las válidas siguen.
- Si se descarta más del 5 %, se lanza un error claro.
- `download_listings` con `load_dataset` mockeado: devuelve las dos particiones mapeadas y llama a `load_dataset` con el id y la **revisión fijada** (se verifica el argumento).

**`tests/test_data_storage.py`**:
- `save_listings` + `load_listings` en `tmp_path` devuelve anuncios iguales a los originales, incluidos los `None`.
- Un Parquet con una fila que viola el esquema (escrito a mano con pandas) → `ValidationError` al leer.

**`tests/test_pricing_baseline.py`** (baseline entrenado sobre el fixture en `conftest.py`):
- `estimate` devuelve `PriceEstimate` con `min_price ≤ estimated_price ≤ max_price`, todos > 0.
- `test_estimate_price_returns_range_in_training_currency`: la moneda es la de los datos de entrenamiento.
- Acepta un `CarListing` (herencia) y da el mismo resultado que con sus `CarFeatures`.
- Una marca y un modelo que no aparecen en el entrenamiento, y un `fuel_type=None`, no lanzan error.
- Entrenar con monedas mezcladas → `ValueError`.
- Las métricas traen `mae`, `r2`, `median_baseline_mae` y `range_coverage`, todas finitas, con la cobertura entre 0 y 1.
- `save` + `load` en `tmp_path` dan la misma estimación; `load` de una ruta inexistente → `PriceModelNotAvailableError`.
- `isinstance(model, PriceModel)`.

**`tests/test_pricing_radar.py`**:
- `isinstance(AutoPriceRadarModel(), PriceModel)`.
- `estimate` lanza `NotImplementedError` y el mensaje menciona `PRICE_MODEL=baseline`.

**`tests/test_wiring.py`**:
- `price_model="radar"` → `AutoPriceRadarModel`.
- `price_model="baseline"` con un modelo guardado en `tmp_path` → `BaselinePriceModel` que estima.
- `price_model="baseline"` sin archivo → `PriceModelNotAvailableError` con el mensaje que indica qué script correr.

**Verificación adicional** (se pega la salida en `04-implementacion.md`):
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports` (todos los contratos en `KEPT`) y `uv run pytest`.
- Comprobar que los contratos funcionan: agregar temporalmente `import sklearn` en `schema.py`, ver que `lint-imports` falla y revertir (sin commit).
- Corrida real de `download_data.py` y `train_price_model.py` en local (con internet, sin llaves), con los conteos y las métricas resultantes.
- `git check-ignore -v data/listings/train.parquet` (ignorado) y `git check-ignore -v src/autoprice_copilot/data/storage.py` (no ignorado, código de salida 1).
- CI del PR en verde en 3.11 y 3.12.

## Riesgos y dudas

1. **Origen y licencia del dataset (para el usuario o el coordinador).** La ficha de `vumichien/kagglex-cohort4` declara `apache-2.0`, pero no dice de dónde salen los datos. Por el nombre y las columnas parece ser la copia de los datos de una competencia de Kaggle (KaggleX, cohorte 4). Las competencias de Kaggle suelen tener reglas propias de uso de datos, y quien la subió quizá no tenía derecho a ponerle `apache-2.0`. También es posible que sean datos **sintéticos** generados a partir de un dataset real más pequeño (es común en las competencias de Kaggle), aunque no lo pude confirmar. Opciones:
   - **(a) Recomendada:** usarlo como dice la spec y decir en `docs/DATOS.md` y en el README, con honestidad, que la licencia es la que declara la ficha, que el origen no está documentado y que podría ser sintético.
   - **(b)** Usar `rebrowser/carguruscom-dataset` (datos reales documentados, licencia `cc-by-nc-4.0`: sirve para un portafolio no comercial, pero la ficha remite a los términos de servicio de CarGurus). El mapeo cambia (64 columnas, transmisión en texto libre) y sí habría ciudad.
   - Necesito que se decida en `03-decision.md`. No implemento sin esa decisión.
2. **Moneda y unidad del kilometraje no declaradas.** Asumo USD y millas porque los datos son de EE.UU. (marcas, rangos de precio, el formato de los textos), pero la ficha no lo dice. Va como supuesto explícito en `docs/DATOS.md`. Si un revisor tiene evidencia de lo contrario, se cambia la constante del mapeo.
3. **`Transmission w/Dual Shift Mode` (~12 % de las filas) va a `other`.** En la práctica casi siempre es una automática con modo manual, pero el texto no lo dice, y la regla del proyecto es no inventar datos. Si el coordinador prefiere `automatic`, es un cambio de una línea y una prueba.
4. **`model` incluye la versión** ("Highlander SE"). Separarlas requeriría una lista de modelos por marca o reglas frágiles ("Grand Cherokee Limited"). Se deja el texto completo en `model` y `version=None`. Efectos: más de mil categorías para el modelo de precio (se maneja con `max_categories`) y, en la fase 2, la búsqueda de similares tendrá que comparar por texto. Se documenta.
5. **`accident` y `clean_title` se descartan** aunque probablemente influyen en el precio, porque `CarFeatures` no tiene esos campos y yo no modifico la spec. Si el usuario quiere aprovecharlos, sería un cambio en `docs/PROYECTO.md` (por ejemplo, un campo opcional de historial). Lo dejo anotado; no lo resuelvo.
6. **Calidad esperada del baseline.** Con estos datos (atípicos de hasta 2.95 M, sin `accident` ni `clean_title`) el MAE en dólares puede verse alto. Por eso se reporta junto al MAE de la mediana y a la cobertura del rango. El objetivo de la fase es la **interfaz** y un modelo honesto y medido, no ganar la competencia.
7. **Peso de dependencias y compatibilidad con 3.11.** `datasets`, `pandas`, `pyarrow` y `scikit-learn` alargan `uv sync` en CI. Verifico al implementar que `uv lock` resuelve versiones con wheels para 3.11 y 3.12. Si alguna versión reciente no soporta 3.11, se fija la anterior y se documenta.
8. **Límite de categorías de `HistGradientBoostingRegressor`.** No admite más de 255 categorías por variable; `model` tiene muchas más. Se resuelve agrupando las poco frecuentes con `max_categories` del `OrdinalEncoder`. Lo verifico con los datos reales; si no basta, lo reporto antes de cambiar de enfoque.
9. **Comportamiento de `import-linter` con módulos que no existen.** Por eso solo se escriben contratos para módulos existentes (decisión 14). Si la versión que se instale se comporta distinto, lo documento.
10. **`pickle` en el archivo del modelo.** Riesgo de seguridad solo si alguien carga un archivo ajeno. Mitigación descrita en la decisión 11.

## Fuera de alcance

- Tools `estimate_price` y `search_similar_listings`, function calling, proveedores de LLM, IDs de modelo y sus variables en `Settings` (fase 2).
- Dataset o documentos para el RAG, embeddings, Chroma y `search_docs` (fase 3).
- Agente LangGraph, evals y comparación de proveedores (fase 4); MCP (fase 5); otros proveedores (fase 6); FastAPI, Streamlit, Docker y README final (fase 7).
- Contratos de `import-linter` para módulos que todavía no existen.
- Implementar `AutoPriceRadarModel` de verdad, ajustar hiperparámetros, búsqueda de hiperparámetros, filtrado de atípicos o comparar varios modelos de ML.
- Separar `model`/`version`, usar `accident`/`clean_title` o cualquier campo nuevo en el esquema (requiere cambiar `docs/PROYECTO.md`).
- Convertir precios a pesos o inventar ciudades.
- `pre-commit`, mypy/pyright, `pytest-socket`, `.gitattributes` y Python 3.13 en la matriz.
