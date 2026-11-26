# Datos y modelo de precio

> Documento de la fase 1. Se actualiza cuando cambia la fuente de datos o se reentrena el modelo.

## Dataset de anuncios

| Dato | Valor |
|---|---|
| Dataset | `vumichien/kagglex-cohort4` |
| URL | https://huggingface.co/datasets/vumichien/kagglex-cohort4 |
| Revisión fijada (commit) | `03b105ba360d73ae648c78bea7a817ae70b84e70` (2024-06-18, "Upload valid.csv"; era el último commit al 2026-11-23) |
| Licencia | `apache-2.0`, **tal como la declara la ficha** del dataset |
| Particiones | `train`: 43,418 filas · `validation`: 10,855 filas · total 54,273 |
| Filas mapeadas a `CarListing` | `train`: 43,418 · `validation`: 10,855 (0 descartadas) |
| Moneda | `USD` (supuesto, ver abajo) |
| Descarga | `uv run python scripts/download_data.py` → `data/listings/{train,validation}.parquet` (fuera de git) |

### Origen (con honestidad)

- **La ficha no documenta el origen**: su README está vacío. Solo declara la licencia.
- **Hipótesis, no verificada:** por el nombre ("KaggleX cohort 4") y las columnas, probablemente son los datos de una competencia de Kaggle (KaggleX Skill Assessment Challenge) sobre precios de autos usados en EE.UU. Esas competencias suelen usar datos **sintéticos** generados a partir de un dataset real más pequeño, así que estos datos **podrían ser sintéticos**.
- No hay datos de México ni de LatAm. Se usan **datos de EE.UU. como proxy; el esquema está listo para datos mexicanos de AutoPrice Radar**. No se convierten precios a pesos ni se inventan ciudades.

### Supuestos (la ficha no los declara)

| Supuesto | Por qué |
|---|---|
| Los precios (`target`) están en **USD** | Los anuncios son de EE.UU.: marcas, rangos de precio y textos como "None reported" |
| `milage` está en **millas** | Mismo motivo. Se convierte a km con `round(millas × 1.609344)` |

### Tipos reales de las columnas crudas

Observados con `datasets` en la revisión fijada. Las dos particiones tienen las mismas 13 columnas y los mismos tipos.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | int64 | |
| `brand` | string | 53 marcas en `train` |
| `model` | string | 1,803 valores en `train`; incluye la versión ("Highlander SE") |
| `model_year` | int64 | entero en el 100 % de las filas |
| `milage` | int64 | entero en el 100 % de las filas (sin textos como "51,000 mi.") |
| `fuel_type` | string | incluye `–` (guion largo) y `not supported` como "sin dato" |
| `engine` | string | |
| `transmission` | string | 46 valores de texto libre |
| `ext_col`, `int_col` | string | |
| `accident`, `clean_title` | string | |
| `target` | int64 | el precio; entero en el 100 % de las filas. Mín. 2,000, mediana 28,000, máx. 2,954,083 (`train`) |

## Mapeo a `CarListing`

El código está en `src/autoprice_copilot/data/kagglex_cohort4.py`.

| Columna cruda | Campo | Regla |
|---|---|---|
| `brand` | `make` | tal cual (el esquema quita espacios) |
| `model` | `model` | tal cual, con la versión incluida; no se separa porque requeriría reglas frágiles |
| — | `version` | `None` |
| `model_year` | `year` | entero |
| `milage` | `mileage_km` | `round(millas × 1.609344)` |
| `transmission` | `transmission` | tabla de abajo |
| `fuel_type` | `fuel_type` | minúsculas; `–`, `-`, `not supported` o vacío → `None` |
| — | `city`, `cosmetic_condition` | `None` (no se inventan) |
| `target` | `price` | número |
| — | `currency` | `"USD"` |
| — | `source` | `"vumichien/kagglex-cohort4"` |

**Columnas descartadas:** `id`, `engine`, `ext_col`, `int_col`, `accident` y `clean_title`. El esquema compartido con Radar no tiene esos campos. `accident` y `clean_title` probablemente influyen en el precio; usarlos requeriría cambiar el esquema en `docs/PROYECTO.md`, que es decisión del dueño del proyecto.

**Filas inválidas:** cada fila se valida con `CarListing`. Si falla (por ejemplo, precio 0 o kilometraje vacío), se descarta, se cuenta y se registra el motivo en el log. Nunca se ajusta un valor para que pase. Si se descarta más del 5 %, la descarga se detiene porque eso indica un mapeo roto. En la revisión fijada no se descartó ninguna fila.

**Atípicos:** no se filtran. Hay precios de hasta 2.95 M USD. El modelo trabaja con el logaritmo del precio, lo que reduce su efecto sin borrar datos.

### Transmisión

Regla, con palabras completas y sin distinguir mayúsculas:

- **Marcas de automática:** `A/T`, `At`, `automatic`, `CVT`, `DCT`.
- **Marcas de manual:** `M/T`, `Mt`, `manual`.
- `automatic` o `manual` solo si aparecen marcas de **un** tipo. Si aparecen las dos, o ninguna, el valor es `other`.

Ningún valor real usa "at" como preposición: el único que contiene `At` como palabra es `6 Speed At/Mt`, que tiene las dos marcas y queda en `other`. `Transmission w/Dual Shift Mode` casi siempre es una automática con modo manual, pero el texto no lo dice, así que queda en `other` para no inventar datos.

Valores crudos reales (`train` + `validation`):

| Valor crudo | Normalizado | Filas |
|---|---|---|
| `A/T` | `automatic` | 16,757 |
| `8-Speed A/T` | `automatic` | 7,287 |
| `Transmission w/Dual Shift Mode` | `other` | 6,454 |
| `6-Speed A/T` | `automatic` | 5,944 |
| `6-Speed M/T` | `manual` | 3,618 |
| `7-Speed A/T` | `automatic` | 3,415 |
| `10-Speed A/T` | `automatic` | 2,187 |
| `8-Speed Automatic` | `automatic` | 1,189 |
| `5-Speed A/T` | `automatic` | 1,185 |
| `9-Speed A/T` | `automatic` | 1,073 |
| `4-Speed A/T` | `automatic` | 764 |
| `5-Speed M/T` | `manual` | 718 |
| `CVT Transmission` | `automatic` | 692 |
| `10-Speed Automatic` | `automatic` | 642 |
| `6-Speed Automatic` | `automatic` | 516 |
| `Automatic` | `automatic` | 441 |
| `M/T` | `manual` | 359 |
| `9-Speed Automatic` | `automatic` | 344 |
| `7-Speed Automatic with Auto-Shift` | `automatic` | 110 |
| `7-Speed M/T` | `manual` | 104 |
| `Automatic CVT` | `automatic` | 95 |
| `1-Speed A/T` | `automatic` | 60 |
| `8-Speed Automatic with Auto-Shift` | `automatic` | 55 |
| `Transmission Overdrive Switch` | `other` | 54 |
| `7-Speed Automatic` | `automatic` | 41 |
| `6-Speed Manual` | `manual` | 34 |
| `5-Speed Automatic` | `automatic` | 24 |
| `7-Speed Manual` | `manual` | 22 |
| `6-Speed Automatic with Auto-Shift` | `automatic` | 17 |
| `8-Speed Manual` | `manual` | 9 |
| `4-Speed Automatic` | `automatic` | 8 |
| `7-Speed` | `other` | 7 |
| `–` (guion largo) | `other` | 7 |
| `1-Speed Automatic` | `automatic` | 6 |
| `6-Speed Electronically Controlled Automatic with O` | `automatic` | 6 |
| `7-Speed DCT Automatic` | `automatic` | 6 |
| `10-Speed Automatic with Overdrive` | `automatic` | 5 |
| `2-Speed A/T` | `automatic` | 5 |
| `6-Speed` | `other` | 3 |
| `6 Speed Mt` | `manual` | 2 |
| `9-Speed Automatic with Auto-Shift` | `automatic` | 2 |
| `SCHEDULED FOR OR IN PRODUCTION` | `other` | 2 |
| `6 Speed At/Mt` | `other` | 1 |
| `CVT-F` | `automatic` | 1 |
| `F` | `other` | 1 |
| `Variable` | `other` | 1 |

**Total:** `automatic` 42,877 (79.0 %) · `other` 6,530 (12.0 %) · `manual` 4,866 (9.0 %).

### Combustible

| Valor crudo | Normalizado | Filas (`train` + `validation`) |
|---|---|---|
| `Gasoline` | `gasoline` | 49,439 |
| `Hybrid` | `hybrid` | 1,766 |
| `E85 Flex Fuel` | `e85 flex fuel` | 1,479 |
| `Diesel` | `diesel` | 1,109 |
| `–` (guion largo) | `None` | 294 |
| `Plug-In Hybrid` | `plug-in hybrid` | 182 |
| `not supported` | `None` | 4 |

## Modelo de precio baseline

El código está en `src/autoprice_copilot/pricing/baseline.py`.

| Dato | Valor |
|---|---|
| Algoritmo | `HistGradientBoostingRegressor` sobre `log(price)` (`TransformedTargetRegressor`) |
| Variables | categóricas `make`, `model`, `transmission`, `fuel_type` (`OrdinalEncoder`, máximo 255 categorías por variable) y numéricas `year`, `mileage_km` |
| Variables no usadas | `version`, `city` y `cosmetic_condition`: siempre `None` en este dataset |
| Categorías de `model` | 1,803 valores en `train`; los 1,549 menos frecuentes se agrupan en una categoría "infrecuente" para respetar el límite de 255 |
| Rango | cuantiles 10 y 90 de los residuos en logaritmo, medidos con predicciones fuera de muestra (validación cruzada de 5 particiones en `train`): `[-0.5262, 0.5207]`. El rango es aproximadamente `[0.59 × estimado, 1.68 × estimado]` |
| Entrenamiento | `uv run python scripts/train_price_model.py` → `data/models/baseline_price_model.joblib` y `data/models/baseline_metrics.json` (fuera de git), ~20 s |
| Versiones | scikit-learn 1.9.1, Python 3.12, dataset en la revisión fijada |
| Moneda de las estimaciones | `USD`, la de los datos de entrenamiento |

### Métricas (partición `validation`, 10,855 anuncios, en USD)

| Métrica | Valor |
|---|---|
| **MAE** del baseline | **14,863** |
| MAE de la mediana (referencia: siempre predice la mediana de `train`) | 23,084 |
| **R²** | **0.120** |
| Cobertura del rango (precios reales dentro de `[mínimo, máximo]`) | 79.6 % (objetivo: ~80 %) |

**Cómo leerlas:**

- El modelo **sí aprende**: su error medio es 36 % menor que el de predecir siempre la mediana.
- El **rango está bien calibrado**: dice "80 %" y en datos que no vio cubre el 79.6 %.
- El **R² es bajo** por los atípicos. Diagnóstico hecho una sola vez (no forma parte del código):
  - El 1 % más caro de `validation` (más de 210,000 USD, con un máximo de 2.95 M) genera el **89 % del error cuadrático**.
  - Sin ese 1 %, el R² sube a 0.48 y el MAE baja a 11,362.
  - Medido sobre el logaritmo del precio (error relativo, que es lo que el modelo optimiza), el R² es 0.63.
  - La mediana del error absoluto es 5,981 USD.
- Con el logaritmo, el modelo estima un precio "típico" (cercano a la mediana), no el promedio. Por eso le cuesta con los autos de lujo raros.
- **Lo que podría mejorarlo** (fuera del alcance de la fase 1): `accident` y `clean_title` (requieren cambiar el esquema), separar la versión del modelo, filtrar atípicos o ajustar hiperparámetros.

### Seguridad del archivo del modelo

`joblib` guarda con `pickle`, y **cargar un pickle puede ejecutar código**. Solo se carga el archivo que genera `scripts/train_price_model.py` en la máquina propia, dentro de `data/models/` (fuera de git). Nunca se carga un `.joblib` descargado de internet. Al cargar, el código revisa que el contenido tenga la forma esperada y, si no, lanza `PriceModelNotAvailableError`.

## Documentos del RAG

> Documento de la fase 3. Se actualiza cuando cambian los documentos, el modelo de embeddings o el umbral.

| Dato | Valor |
|---|---|
| Origen | **Elaboración propia** (`data_docs/`, en git). No se encontró en Hugging Face un dataset de reseñas o fichas de autos con una licencia confiable (ver `docs/flujo/fase-3/01-plan.md`) |
| Idioma | Español |
| Documentos | 27 archivos Markdown: trámites de compra en México, inspección y mecánica, conceptos técnicos, precio y guías por tipo de auto |
| Fragmentos | 143 (por secciones `## ` y párrafos, máximo `RAG_CHUNK_MAX_CHARS` = 1000 caracteres) |
| Reglas de redacción | Sin cifras (costos, plazos, multas, porcentajes, vigencias), sin artículos de ley, sin nombres de normas, sin URLs y sin fichas de modelos concretos. Cada archivo termina con una nota de elaboración propia después de una línea `---`, que **no** se indexa |
| Modelo de embeddings | `intfloat/multilingual-e5-small`, licencia **MIT**, revisión fijada `614241f622f53c4eeff9890bdc4f31cfecc418b3`, 384 dimensiones, prefijos `query: ` y `passage: `, vectores normalizados |
| Base vectorial | ChromaDB 1.5.9 en disco (`data/chroma/`, fuera de git, ~1.2 MB), métrica coseno, telemetría apagada |
| Construcción | `uv run python scripts/build_index.py`: ~4 s con el modelo ya descargado |
| Umbral `RAG_MIN_SCORE` | **0.85** |

### Calibración del umbral

`uv run python scripts/check_retrieval.py` (2026-11-25, después de corregir 4 frases de los documentos en la ronda 2): mejor puntuación de 12 preguntas que los documentos **sí** cubren y 8 que **no** cubren (fichas de modelos y temas ajenos).

| # | Pregunta | Grupo | Mejor puntuación | Mejor fragmento | Pasa |
|---|---|---|---|---|---|
| 1 | ¿Qué debo revisar en el REPUVE antes de comprar un auto usado? | con respuesta | 0.913 | repuve-consulta:0 | sí |
| 2 | ¿Qué documentos debe tener un auto seminuevo? | con respuesta | 0.936 | documentos-seminuevo:5 | sí |
| 3 | ¿Qué es un endoso en la factura de un auto? | con respuesta | 0.928 | factura-y-refacturacion:2 | sí |
| 4 | ¿Cómo sé si un auto estuvo inundado? | con respuesta | 0.888 | senales-choque-inundacion:2 | sí |
| 5 | ¿Cómo detecto si le bajaron el kilometraje a un auto? | con respuesta | 0.906 | kilometraje-alterado:0 | sí |
| 6 | ¿Qué diferencia hay entre una transmisión CVT y una automática? | con respuesta | 0.898 | tipos-de-transmision:0 | sí |
| 7 | ¿Qué significa que las llantas se gasten de un solo lado? | con respuesta | 0.871 | llantas:0 | sí |
| 8 | ¿Para qué sirve un escáner OBD-II al comprar un auto? | con respuesta | 0.922 | escaner-obd2:0 | sí |
| 9 | ¿Cómo pago de forma segura al comprarle un auto a un particular? | con respuesta | 0.893 | pagos-seguros-y-fraudes:2 | sí |
| 10 | ¿Qué debe incluir un contrato de compraventa de un auto? | con respuesta | 0.915 | contrato-compraventa:1 | sí |
| 11 | ¿Qué es la tracción integral? | con respuesta | 0.885 | tipos-de-traccion:0 | sí |
| 12 | ¿Qué reviso en una pickup usada que se usó para trabajo? | con respuesta | 0.913 | guia-pickup:0 | sí |
| 13 | ¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985? | sin respuesta | 0.783 | tipos-de-transmision:0 | no |
| 14 | ¿Cuántos kilómetros por litro rinde un Nissan Versa 2020? | sin respuesta | 0.821 | mantenimiento-preventivo:1 | no |
| 15 | ¿De cuántos litros es el tanque de una Toyota Hilux? | sin respuesta | 0.811 | mantenimiento-preventivo:1 | no |
| 16 | ¿Qué motor trae el Ford Mustang 1967? | sin respuesta | 0.799 | tipos-de-transmision:4 | no |
| 17 | ¿Cuál es la capital de Francia? | sin respuesta | 0.747 | pagos-seguros-y-fraudes:1 | no |
| 18 | ¿Quién ganó el mundial de futbol de 2010? | sin respuesta | 0.708 | documentos-seminuevo:1 | no |
| 19 | Dame una receta de enchiladas verdes. | sin respuesta | 0.824 | prueba-de-manejo:5 | no |
| 20 | ¿Cómo instalo Python en Windows? | sin respuesta | 0.784 | escaner-obd2:2 | no |

- **Con respuesta:** de 0.871 a 0.936. **Sin respuesta:** de 0.708 a 0.824. Los grupos no se enciman.
- El punto medio exacto del hueco es 0.848 (el script lo redondea a 3 decimales desde la ronda 2). Se dejó **0.85**, que también queda dentro del hueco: deja el mismo margen hacia los dos lados en vez de pegarse a la pregunta con respuesta más baja (0.871), que dejaría sin margen a una pregunta parecida.
- **Margen estrecho:** 0.026 sobre la pregunta sin respuesta más alta ("receta de enchiladas", 0.824) y 0.021 bajo la pregunta con respuesta más baja (desgaste de llantas, 0.871). Con 20 preguntas la calibración es indicativa, no estadística; la evaluación de la fase 4 la pone a prueba con más casos.
- Las preguntas de fichas técnicas ("¿cuántos km por litro rinde un Versa 2020?", 0.821) quedan cerca del umbral porque los documentos sí hablan de consumo y mantenimiento en general. Son el caso más difícil para el "no sé".
