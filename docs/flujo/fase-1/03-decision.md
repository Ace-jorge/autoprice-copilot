# Fase 1 — Decisión del coordinador (plan)

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `docs/flujo/fase-1/01-plan.md`, `docs/flujo/fase-1/02-revision-antigravity.md`, `docs/PROYECTO.md` (incluido `87577cf`), `CLAUDE.md` y `docs/flujo/fase-0/*`.
> Estado del repo verificado (2026-11-23): `main` limpio en `87577cf`, sin PRs abiertos. `uv run pytest` → 29 passed; `uv run ruff check .` → sin errores. `git check-ignore -v src/autoprice_copilot/data/x.py` → **ignorado** por la regla `data/` de `.gitignore` (línea 7): el bug que detecta el plan es real.

## 1. Veredicto

**APROBADO CON CAMBIOS**

El plan es fiel a la especificación y a la fase: separa `CarFeatures`/`CarListing` por herencia (como pide `docs/PROYECTO.md`), deja `wiring.py` como único composition root, no crea módulos de fases futuras, no inventa datos mexicanos ni convierte a pesos, y las pruebas no usan red. Elegir datos fijados por revisión, el logaritmo del precio y medir la cobertura real del rango son decisiones buenas y defendibles.

Los cambios que pido corrigen dos errores lógicos que harían fallar la implementación (transmisión `At/Mt` y fixture contra el umbral del 5 %), un contrato de `import-linter` que deja un hueco respecto a la tabla de reglas, y precisan el pipeline de scikit-learn y el almacenamiento para evitar bugs conocidos.

**Decisión sobre las dudas del plan:**

| Duda | Decisión |
|---|---|
| 1. Dataset | **Opción (a): `vumichien/kagglex-cohort4`**, fijado a un commit. Es el candidato que nombra la spec, declara `apache-2.0` (criterio a) y es el único con todos los campos obligatorios llenos. `rebrowser/carguruscom-dataset` queda descartado: `cc-by-nc-4.0` más los términos de servicio de CarGurus es una dependencia legal peor, no mejor. Honestidad obligatoria en `docs/DATOS.md` y en los dos README (instrucción 14). |
| 2. Moneda y unidad | USD y millas como **supuestos explícitos**, documentados. |
| 3. `Transmission w/Dual Shift Mode` | Queda en `other`. No se adivina. |
| 4. `model` con versión incluida | Se deja el texto completo en `model` y `version=None`. Documentado. |
| 5. `accident` / `clean_title` | Se descartan. Cambiar el esquema es decisión del usuario en `docs/PROYECTO.md`, no de esta fase. |
| 6. Calidad del baseline | Se acepta un MAE alto siempre que supere a la mediana (instrucción 11). |

## 2. Resultado de pytest, ruff y lint-imports

No aplica: es la decisión sobre el **plan**. Estado de partida en `main`: `pytest` 29 passed, `ruff check` sin errores, `lint-imports` todavía no existe. Se corren en `06-veredicto.md` junto con el CI del PR.

## 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| B1 | La regla de transmisión clasifica `6 Speed At/Mt` como `manual` | **Aceptada** (bloqueante) | Es correcto: con palabras completas, `Mt` coincide y no hay ninguna marca de automática, así que la regla del plan contradice su propio ejemplo. Se agrega `At` como marca de automática (palabra completa, sin distinguir mayúsculas), lo que deja `At/Mt` en `other` y además clasifica bien valores como `8-SPEED AT`. El riesgo de la preposición inglesa "at" se elimina verificando los 45 valores reales (instrucción 4). |
| B2 | Un fixture de ~30 filas con 3 inválidas (10 %) choca con `MAX_SKIPPED_FRACTION = 0.05` | **Aceptada** (bloqueante) | Es correcto: la prueba de camino feliz de `download_listings` fallaría o empujaría a relajar la regla real. El CSV del fixture queda solo con filas válidas (también alimenta el entrenamiento); las inválidas se prueban con filas armadas dentro de la prueba. El umbral se recibe como parámetro con valor por defecto en la constante, para probar el error sin trucos. |
| B3 | El pipeline no dice `ColumnTransformer` ni la configuración exacta de `OrdinalEncoder` | **Aceptada** (como precisión, no como error de diseño) | El plan ya hablaba de categóricas, pero un pipeline mal armado codificaría `year` y `mileage_km` como categorías. Fijar la configuración en el plan cuesta una línea y evita una ronda de corrección. Detalle en la instrucción 9. |
| B4 | Los contratos permiten que `schema` y `config` se importen entre sí | **Aceptada** (bloqueante) | La tabla de reglas dice "nada del proyecto". Hoy nada lo viola, pero el contrato debe expresar la regla completa; si no, `lint-imports` da una garantía falsa. Un contrato `independence` entre los dos lo cierra. |
| R1 | `pyarrow` directo en `storage.py` para no convertir `None` en `NaN` | **Aceptada** para `storage.py`; **a criterio del desarrollador** para `baseline.py` | `pa.Table.from_pylist` / `pq.read_table(...).to_pylist()` devuelve tipos nativos de Python (`None`, `int`, `str`), que es justo lo que Pydantic espera, y es menos código que pasar por un `DataFrame`. En `baseline.py` `pandas` es razonable para dar nombres de columna al `ColumnTransformer`; si al final ningún módulo lo importa, no se declara. No se fuerza quitarlo: llega de todas formas como dependencia de `datasets`. |
| R2 | Conversión defensiva de tipos en `map_row` | **Aceptada** (simplificada) | Real: el CSV entrega todo como texto y el dataset real entrega números; la misma función debe aceptar ambos, y una fila sucia debe descartarse y contarse, no tumbar el script. No se exige una lista de casos exóticos (`bool`): basta con texto numérico, número, vacío, `None`, no numérico y `NaN`. Ojo: en Pydantic v2 `ValidationError` hereda de `ValueError`, así que basta con capturar `(ValueError, TypeError)` **por fila**, contando y registrando el motivo. Eso no es `except Exception: pass`. |
| R3a | El `DummyRegressor` de mediana se ajusta en `train`, se evalúa en `validation` | **Aceptada** | Ajustarlo en `validation` sería fuga de datos y la comparación sería mentira. Es una línea, pero hay que dejarla explícita. |
| R3b | Validar el mínimo de filas antes de `cross_val_predict` | **Aceptada** | Error explícito (`ValueError` con mensaje claro) en vez de un error críptico de scikit-learn. Barato y es una regla de clean code de la spec. |
| R3c | Con `min_samples_leaf=20` y ~30 filas el modelo del fixture predice una constante | **Aceptada solo como documentación** | Es cierto, pero las pruebas de `pricing/` verifican el **contrato** (tipos, rango, moneda, errores, guardar/cargar), no la calidad. No se cambian hiperparámetros para las pruebas ni se agranda el fixture. La prueba de que el modelo aprende es la corrida real: MAE del baseline menor que el MAE de la mediana (instrucción 11). Se anota en `04-implementacion.md`. |
| R4 | Scripts leen rutas desde `Settings`, `extra="ignore"` explícito y limpiar el entorno en `test_config.py` | **Aceptada** | "Configuración sobre código" aplica también a los scripts; la ruta de métricas se deriva de `settings.price_model_path.parent`. `extra="ignore"` documenta la intención. Sin `monkeypatch.delenv`, la prueba de valores por defecto falla en cualquier máquina que tenga `PRICE_MODEL` exportada. |
| R5 | Archivo de modelo corrupto o incompleto en `load` | **Aceptada parcialmente** | Se exige validar el **contenido** cargado (que sea el objeto esperado, con sus claves) y lanzar `PriceModelNotAvailableError` si no lo es, con una prueba. **No** se exige atrapar todos los errores posibles de bytes truncados de `pickle`: la lista de excepciones es larga y ambigua, y ese caso solo se da si alguien edita a mano un archivo que genera nuestro script. KISS. |
| R6 | Opción (a) para el dataset y `Dual Shift Mode` como `other` | **Aceptada** | Coincide con mi decisión (sección 1). |
| O1 | `dataset_revision` como parámetro de `train` y `sklearn_version` en el artefacto | **Aceptada**, salvo el `logger.warning` propio | Pasar la revisión como parámetro no es opcional en la práctica: `pricing/` no puede importar constantes de `data/` (contrato de independencia), así que el script se la entrega. Guardar la versión de scikit-learn es una línea útil. El aviso propio al cargar se **rechaza**: scikit-learn ya emite `InconsistentVersionWarning` al cargar un modelo de otra versión; repetirlo es duplicación. |
| O2 | Prohibir `sklearn`/`joblib` también en `pricing.base` y `pricing.radar` | **Aceptada** | En la fase 2 `tools/` va a importar `pricing.base`. Si el puerto llegara a importar `sklearn`, las tools lo arrastrarían. Proteger el puerto desde hoy cuesta dos líneas en el contrato. |
| O3 | Verificar los tipos reales de `milage` y `target` en la descarga | **Aceptada** | Se registran en `docs/DATOS.md`. Si aparecen textos como `"51,000 mi."`, se reporta antes de cambiar el mapeo. |

### Observaciones propias del coordinador

| # | Observación | Decisión |
|---|---|---|
| C1 | Origen del dataset. Las columnas (`brand`, `model`, `model_year`, `milage`, `engine`, `ext_col`, `int_col`, `accident`, `clean_title`) tienen la forma de las competencias de Kaggle de precios de autos usados, que suelen usar datos sintéticos generados a partir de un dataset real. | Es una **hipótesis**, no un hecho. En `docs/DATOS.md` se escribe como "origen no documentado en la ficha; probablemente derivado de una competencia de Kaggle y posiblemente sintético; no verificado". No se afirma más de lo que se sabe. |
| C2 | Nombres de las particiones. El repo trae `train.csv` y `valid.csv`; `datasets` normalmente mapea `valid` a `validation`, pero hay que confirmarlo. | Se verifica en la corrida real y se usa el nombre que devuelva `load_dataset`, como constante del mapeo. |
| C3 | `data/__init__.py` no debe reexportar `kagglex_cohort4`. | Igual que en `pricing/`: si lo reexportara, usar `data.storage` cargaría `datasets` sin necesidad. Solo docstring. |
| C4 | `scripts/train_price_model.py` usa `BaselinePriceModel` directamente, sin `wiring.py`. | **Aceptado** como dice el plan: entrenar es construir el adaptador, no usar el puerto. Se explica en `docs/explicaciones/fase-1.md` porque es una pregunta probable de entrevista. |
| C5 | `train` con monedas mezcladas lanza `ValueError`. | Aceptado. Es la forma correcta de respetar "la moneda de `PriceEstimate` es la de los datos". |

## 4. Instrucciones para el desarrollador

1. Crea la rama `fase-1-datos-precio` desde `main`. **Primer commit:** cambia `data/` por `/data/` en `.gitignore`. Pega en `04-implementacion.md` la salida de `git check-ignore -v data/listings/train.parquet` (ignorado) y `git check-ignore -v src/autoprice_copilot/data/storage.py` (código de salida 1).
2. Implementa el plan (`01-plan.md`) con las decisiones 1 a 16, más los cambios de esta lista. Usa el dataset `vumichien/kagglex-cohort4` fijado a un commit concreto; verifica el hash en Hugging Face antes de fijarlo y pégalo en `04-implementacion.md`.
3. `schema.py`: `CarFeatures` con los campos, `model_config` y validadores actuales (sin `price`, `currency`, `source`); `CarListing(CarFeatures)` agrega esos tres. Las 29 pruebas actuales siguen pasando sin debilitarlas.
4. **Transmisión (B1):** marcas de automática = `A/T`, `At`, `automatic`, `CVT`, `DCT`; marcas de manual = `M/T`, `Mt`, `manual`; palabras completas y sin distinguir mayúsculas. Las dos o ninguna → `other`. Agrega `6 Speed At/Mt` → `other` y `8-SPEED AT` → `automatic` a la prueba parametrizada. En `docs/DATOS.md` incluye la tabla de **los valores crudos reales** de `transmission` con su valor normalizado y su conteo, y confirma que ninguno usa "at" como preposición.
5. **Fixture y umbral (B2):** `tests/fixtures/kagglex_cohort4_sample.csv` solo con filas **válidas**. Las inválidas (precio 0, año 1850, marca vacía, `milage` vacío o no numérico) se arman dentro de `tests/test_data_kagglex_cohort4.py`. La función que aplica el umbral recibe `max_skipped_fraction: float = MAX_SKIPPED_FRACTION`; prueba que pasar el umbral lanza un error claro.
6. **`map_row` (R2):** acepta números o texto numérico en `model_year`, `milage` y `target`. Vacío, `None`, no numérico o `NaN` → la fila se descarta. El mapeo por lotes captura `(ValueError, TypeError)` **por fila**, cuenta el descarte y registra el motivo resumido con `logging`. Ningún valor se "arregla" para que pase.
7. **Contratos de `import-linter` (B4 y O2):** además de los cinco del plan, agrega un contrato `independence` entre `autoprice_copilot.schema` y `autoprice_copilot.config`, y pon `autoprice_copilot.pricing.base` y `autoprice_copilot.pricing.radar` en los módulos que no pueden importar `sklearn` ni `joblib`. Pega en `04-implementacion.md` la salida de `uv run lint-imports` con todos en `KEPT` y la prueba de que fallan (instrucción 16).
8. **Almacenamiento (R1):** `data/storage.py` usa `pyarrow` directamente (`Table.from_pylist`, `parquet.write_table`, `parquet.read_table(...).to_pylist()`) y valida cada fila con `CarListing` al leer. La prueba de Parquet inválido también lo escribe con `pyarrow`. Declara en `pyproject.toml` solo las librerías que el código importa.
9. **Pipeline (B3):** `TransformedTargetRegressor(regressor=Pipeline[ColumnTransformer → HistGradientBoostingRegressor], func=np.log, inverse_func=np.exp)`. El `ColumnTransformer` aplica `OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan, encoded_missing_value=np.nan, max_categories=<constante ≤ 255>)` solo a `make`, `model`, `transmission` y `fuel_type`, y `"passthrough"` a `year` y `mileage_km`. `HistGradientBoostingRegressor` recibe cuáles columnas de **salida** son categóricas y un `random_state` fijo. Las listas de columnas y la constante de categorías viven en constantes con nombre. Verifica con los datos reales que no se pasa el límite de categorías; si pasa, lo reportas antes de cambiar de enfoque.
10. **Entrenamiento (R3a, R3b, O1):** `train` lanza `ValueError` si hay menos filas que particiones de validación cruzada (constante `CV_FOLDS`) o monedas mezcladas, y recibe `dataset_revision: str` como parámetro (el `source` lo toma de los anuncios). `pricing/` no importa nada de `data/`. El `DummyRegressor(strategy="median")` se ajusta con `train` y se evalúa con `validation`. El artefacto guardado incluye `sklearn_version`. No agregues un aviso propio de versión.
11. **Corrida real:** corre `download_data.py` y `train_price_model.py` en local y pega en `04-implementacion.md`: filas leídas, mapeadas y descartadas por partición; tipos reales observados de `milage` y `target` (O3); nombres reales de las particiones (C2); MAE, R², MAE de la mediana y cobertura del rango en `validation`. Si el MAE del baseline **no** es menor que el de la mediana, te detienes y lo reportas: el modelo no está aprendiendo.
12. **`load` (R5):** si el archivo no existe o su contenido no es el objeto esperado (tipo o claves), lanza `PriceModelNotAvailableError` con la instrucción de qué script correr. Prueba los dos casos en `tmp_path`. No atrapes de forma genérica los errores de `pickle`.
13. **Config y scripts (R4):** `Settings` con `SettingsConfigDict(extra="ignore")` y sin `env_file`. Los dos scripts leen sus rutas de `Settings()`; las métricas van a `settings.price_model_path.parent / "baseline_metrics.json"`. La prueba de valores por defecto borra `PRICE_MODEL`, `LISTINGS_DIR` y `PRICE_MODEL_PATH` con `monkeypatch.delenv(..., raising=False)`.
14. **Honestidad de los datos:** `docs/DATOS.md` incluye dataset, URL, commit fijado, licencia declarada en la ficha (`apache-2.0`), número de filas por partición, columnas originales, tabla de mapeo, conversión millas→km (`1.609344`), supuestos (USD y millas no declarados en la ficha), el origen como hipótesis (C1), columnas descartadas y por qué, el aviso de `pickle`/`joblib`, la versión de scikit-learn y las métricas. `README.md` y `README.es.md` dicen: "datos de EE.UU. como proxy; esquema listo para datos mexicanos de AutoPrice Radar" y que la licencia es la declarada en la ficha con origen no documentado. Siguen mínimos.
15. CI: agrega `uv run lint-imports` después de `ruff format --check` y antes de `pytest`. Las pruebas siguen sin red: ninguna llama a `load_dataset` real (se mockea en el módulo de `data/`).
16. Verificación antes del PR, con salida pegada en `04-implementacion.md`: `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports`, `uv run pytest`; prueba de que los contratos fallan (agregar temporalmente `import sklearn` en `schema.py` **y** `import autoprice_copilot.schema` en `config.py`, ver ambos fallos y revertir sin commit).
17. Abre el PR de `fase-1-datos-precio` hacia `main` y escribe su número y el estado del CI (3.11 y 3.12) en `04-implementacion.md`. Escribe `docs/explicaciones/fase-1.md` en español sencillo, con la sección "Arquitectura y principios en esta fase", el porqué de C4 y preguntas de entrevista.

## 5. Fuera de alcance

- Tools `estimate_price` y `search_similar_listings`, function calling, proveedores de LLM y sus variables en `Settings` (fase 2).
- RAG: documentos, embeddings, Chroma, `search_docs` (fase 3). Agente, evals y comparación de proveedores (fase 4). MCP (fase 5). Otros proveedores (fase 6). API, Streamlit, Docker y README final (fase 7).
- Contratos de `import-linter` para módulos que todavía no existen.
- Implementar `AutoPriceRadarModel` de verdad.
- Búsqueda de hiperparámetros, filtrado de atípicos, comparar modelos de ML o agrandar el fixture para medir calidad.
- Separar `model`/`version`, usar `accident`/`clean_title` o agregar campos al esquema (requiere que el usuario cambie `docs/PROYECTO.md`).
- Convertir precios a pesos o inventar ciudades.
- Formatos alternativos al pickle (`skops`, ONNX) y aviso propio de versión de scikit-learn.
- `pre-commit`, mypy/pyright, `pytest-socket` y Python 3.13 en la matriz.
