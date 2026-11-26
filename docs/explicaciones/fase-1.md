# Fase 1 explicada: datos reales y un modelo de precio intercambiable

## Qué problema resuelve

El asistente va a responder "¿cuánto vale este auto?". Para eso hacen falta tres cosas:

1. **Datos de verdad.** Unos 54 mil anuncios de autos usados descargados de Hugging Face y traducidos al idioma del proyecto (`CarListing`).
2. **Un modelo que estime precios.** Un modelo de ML sencillo (el *baseline*) entrenado con esos anuncios, que da un precio y un rango ("entre X y Y").
3. **Poder cambiar ese modelo sin romper nada.** El modelo definitivo vendrá de otro proyecto (AutoPrice Radar), que todavía no existe. Por eso el resto del código no conoce el baseline: solo conoce una **interfaz** (`PriceModel`) con un método, `estimate`. Hoy la cumple el baseline; mañana la cumplirá Radar.

Además, la fase deja **reglas de arquitectura que se revisan solas** en el CI (`import-linter`). Si alguien importa algo donde no debe, el CI falla.

## Cómo funciona paso a paso

### 1. El esquema: `CarFeatures` y `CarListing`

Antes había una sola clase con precio obligatorio. Pero si quieres **estimar** el precio, todavía no lo conoces. La solución fue separar en dos clases:

```python
class CarFeatures(BaseModel):
    """What is known about a car without knowing its price."""
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    make: NonEmptyStr
    model: NonEmptyStr
    year: int
    mileage_km: int = Field(ge=0)
    transmission: Transmission
    ...

class CarListing(CarFeatures):
    price: float = Field(gt=0, allow_inf_nan=False)
    currency: Currency
    source: NonEmptyStr
```

- `CarListing` **hereda** de `CarFeatures`: tiene todo lo de `CarFeatures` más el precio. Un anuncio real "es un" conjunto de características, así que se puede estimar el precio de un anuncio y compararlo con lo que piden.
- Por `extra="forbid"`, `CarFeatures(price=...)` falla. No hay forma de colarle el precio a la entrada del modelo por error.

### 2. La descarga y el mapeo

`scripts/download_data.py` llama a `download_listings()`, que está en `src/autoprice_copilot/data/kagglex_cohort4.py`:

```python
SOURCE_ID = "vumichien/kagglex-cohort4"
REVISION = "03b105ba360d73ae648c78bea7a817ae70b84e70"

def download_listings(revision: str = REVISION) -> dict[str, MappingResult]:
    dataset = load_dataset(SOURCE_ID, revision=revision)
    return {split: map_rows(dataset[split]) for split in SPLITS}
```

- `REVISION` es un commit concreto del dataset. Si el autor lo cambia mañana, nosotros seguimos usando la misma versión y las métricas se pueden repetir. Es la misma idea que `uv.lock`, pero aplicada a los datos.
- `map_row` traduce una fila cruda a `CarListing`: `brand` → `make`, millas → km (`× 1.609344`), la transmisión de texto libre → `manual`/`automatic`/`other`, el precio, `currency="USD"` y `source`.
- **No se inventa nada.** La transmisión solo es `automatic` o `manual` si el texto lo dice sin ambigüedad:

```python
_AUTOMATIC_MARKERS = re.compile(r"\b(?:a/t|at|automatic|cvt|dct)\b", re.IGNORECASE)
_MANUAL_MARKERS = re.compile(r"\b(?:m/t|mt|manual)\b", re.IGNORECASE)

if is_automatic and not is_manual:
    return "automatic"
if is_manual and not is_automatic:
    return "manual"
return "other"
```

  `"6 Speed At/Mt"` dice las dos cosas, y `"Transmission w/Dual Shift Mode"` no dice ninguna: las dos quedan en `other`.
- Si una fila no cumple el esquema (precio 0, kilometraje vacío), se **descarta, se cuenta y se registra el motivo**. Si se descarta más del 5 %, el script se detiene, porque eso ya no es "un dato sucio" sino un mapeo roto. Con los datos reales se descartaron 0 filas.

### 3. Guardar los anuncios

`data/storage.py` guarda los anuncios en Parquet (`data/listings/train.parquet` y `validation.parquet`, fuera de git). Al leerlos, **cada fila se vuelve a validar** con `CarListing`:

```python
rows = pq.read_table(path).to_pylist()
return [CarListing.model_validate(row) for row in rows]
```

Se usa `pyarrow` directo y no `pandas` porque `pandas` convierte los vacíos en `NaN` (un número), y el esquema espera `None`.

### 4. El puerto `PriceModel`

En `pricing/base.py`:

```python
@runtime_checkable
class PriceModel(Protocol):
    def estimate(self, features: CarFeatures) -> PriceEstimate: ...
```

Un `Protocol` es un **contrato por forma**: cualquier clase que tenga un método `estimate` con esa firma "es" un `PriceModel`, sin heredar de nada. `PriceEstimate` trae `estimated_price`, `min_price`, `max_price`, `currency` y `model_name`, y valida que `min ≤ estimado ≤ max`.

### 5. El baseline

`pricing/baseline.py` arma este pipeline de scikit-learn:

```python
encoder = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan,
                         encoded_missing_value=np.nan, max_categories=MAX_CATEGORIES)
columns = ColumnTransformer([
    ("categorical", encoder, list(CATEGORICAL_FEATURES)),   # make, model, transmission, fuel_type
    ("numeric", "passthrough", list(NUMERIC_FEATURES)),     # year, mileage_km
])
regressor = HistGradientBoostingRegressor(categorical_features=[0, 1, 2, 3], random_state=42)
TransformedTargetRegressor(regressor=Pipeline([...]), func=np.log, inverse_func=np.exp)
```

(Fragmento simplificado.) En palabras:

- Las columnas de texto se convierten en números de categoría. Una marca que nunca vio queda como "faltante" y no rompe nada.
- `HistGradientBoostingRegressor` es un conjunto de árboles de decisión: cada árbol corrige los errores del anterior.
- `TransformedTargetRegressor` hace que el modelo aprenda el **logaritmo del precio**. Los autos se deprecian en porcentaje, y así un error del 10 % pesa igual en un auto de 10 mil que en uno de 100 mil.

**El rango.** Durante el entrenamiento, el modelo predice cada auto de `train` **sin haberlo visto** (validación cruzada en 5 partes). Con esos errores calcula entre qué valores cae el 80 % central del error, y lo guarda. Al estimar:

```python
min_price=min(predicted, predicted * math.exp(self.lower_log_residual)),
max_price=max(predicted, predicted * math.exp(self.upper_log_residual)),
```

Con los datos reales, el rango queda en aproximadamente `[0.59 × estimado, 1.68 × estimado]`.

### 6. Medir: ¿el modelo sirve?

`evaluate` mide sobre `validation` (10,855 anuncios que el modelo no vio):

| Métrica | Valor |
|---|---|
| MAE (error medio en USD) | 14,863 |
| MAE de "siempre predecir la mediana" | 23,084 |
| R² | 0.12 |
| Cobertura del rango | 79.6 % |

- El modelo **sí aprende**: se equivoca 36 % menos que la regla tonta de la mediana. La mediana se calcula **solo con `train`**: calcularla con `validation` sería hacer trampa (fuga de datos).
- El rango promete 80 % y cumple 79.6 %: está **bien calibrado**.
- El R² es bajo por unos pocos autos carísimos (hasta 2.95 millones de USD). El 1 % más caro genera el 89 % del error cuadrático. Sin ellos, el R² sube a 0.48. Está documentado en `docs/DATOS.md`, sin esconderlo.

### 7. `config.py` y `wiring.py`: elegir el modelo sin tocar código

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    price_model: Literal["baseline", "radar"] = "baseline"
    price_model_path: Path = Path("data/models/baseline_price_model.joblib")

def build_price_model(settings: Settings) -> PriceModel:
    if settings.price_model == "radar":
        return AutoPriceRadarModel()
    if settings.price_model == "baseline":
        return BaselinePriceModel.load(settings.price_model_path)
    raise ValueError(f"Unsupported price model: {settings.price_model!r}")
```

- `Settings` lee variables de entorno (`PRICE_MODEL=radar`). Si pones un valor inválido, falla al arrancar, no a la mitad de una conversación.
- `wiring.py` es el **único** lugar que conoce las clases concretas. Devuelve un `PriceModel`, y quien lo usa (las tools de la fase 2) no sabe ni le importa cuál es.
- Si el baseline no se ha entrenado, `load` lanza `PriceModelNotAvailableError` con el mensaje de qué scripts correr.
- Las dos opciones se nombran y la función termina con un `ValueError`. Hoy `Settings` ya impide llegar ahí, pero si una fase futura agrega una tercera opción en `config.py` y olvida `wiring.py`, el sistema falla con un mensaje claro en vez de usar el baseline en silencio (ronda 2 de la revisión).
- `AutoPriceRadarModel.estimate` lanza `NotImplementedError("... set PRICE_MODEL=baseline ...")`. Es el enchufe para Radar.

### 8. Las reglas de arquitectura en el CI

En `pyproject.toml` hay 6 contratos de `import-linter`. Por ejemplo:

```toml
[[tool.importlinter.contracts]]
name = "sklearn and joblib are imported directly only by the baseline adapter"
type = "forbidden"
source_modules = ["autoprice_copilot.schema", "autoprice_copilot.config", "autoprice_copilot.data",
                  "autoprice_copilot.wiring", "autoprice_copilot.pricing.base", "autoprice_copilot.pricing.radar"]
forbidden_modules = ["sklearn", "joblib"]
allow_indirect_imports = true
```

Lo probé a propósito: agregué `import sklearn` en `schema.py` y `lint-imports` falló con `BROKEN`. `allow_indirect_imports = true` existe porque `wiring → pricing.baseline → sklearn` es justo la cadena permitida: lo prohibido es importar la librería **directamente** fuera de su adaptador.

## Por qué se eligió así

- **Dataset `vumichien/kagglex-cohort4`:** es el que sugiere la especificación, declara licencia `apache-2.0` y es el único candidato que encontré con todos los campos llenos, incluida la transmisión. El de Cars.com tenía la transmisión vacía y el de CarGurus es solo para uso no comercial. **Honestidad:** la ficha no dice de dónde salen los datos; probablemente vienen de una competencia de Kaggle y podrían ser sintéticos. Así está escrito en `docs/DATOS.md` y en los README.
- **`HistGradientBoosting` y no una regresión lineal:** capta que un auto de lujo se deprecia distinto que uno popular (interacciones) y maneja categorías y valores faltantes sin trucos. Una regresión lineal sería más fácil de explicar, pero supone que cada factor suma por separado.
- **Rango por cuantiles de errores reales, no "±15 %":** el ±15 % sería inventado; el rango del baseline sale de errores medidos y luego se comprueba (79.6 %).
- **`joblib` para guardar el modelo:** es lo estándar en scikit-learn. Tiene un riesgo: usa `pickle`, que puede ejecutar código al cargar. Por eso solo se carga el archivo que genera nuestro script, y `load` revisa que el contenido tenga la forma esperada.
- **Sin `env_file` en `Settings`:** la regla del proyecto es que las llaves se lean solo de variables de entorno. Para usar un `.env` local está `uv run --env-file .env ...`.

## Arquitectura y principios en esta fase

| Principio | Dónde está | Por qué |
|---|---|---|
| **Puertos y adaptadores** | `pricing/base.py` (puerto `PriceModel`); `pricing/baseline.py` y `pricing/radar.py` (adaptadores) | El resto del código depende del contrato, no del modelo concreto. Cambiar a Radar = otra clase, sin tocar a quien la usa. |
| **Composition root** | `wiring.py` | El único que decide qué implementación se usa, según `config.py`. |
| **SOLID D (inversión de dependencias)** | `build_price_model` devuelve `PriceModel` | Las tools de la fase 2 recibirán un `PriceModel` ya armado. En las pruebas se les puede pasar uno falso. |
| **SOLID L (sustitución)** | `isinstance(..., PriceModel)` en las pruebas de los dos adaptadores | Los dos cumplen el mismo contrato y documentan los mismos errores. |
| **SOLID I (interfaces pequeñas)** | `PriceModel` tiene un solo método | Para conectar Radar solo hace falta `estimate`. |
| **Separación de responsabilidades** | Columnas crudas solo en `data/kagglex_cohort4.py`; `sklearn` solo en `pricing/baseline.py`; `datasets` solo en `data/kagglex_cohort4.py` (`data/storage.py` lee Parquet sin cargarlo) | Verificado por `import-linter` en el CI. |
| **Configuración sobre código** | `config.py`; los scripts leen sus rutas de `Settings()` | Cambiar rutas o modelo = cambiar una variable de entorno. |
| **YAGNI** | Contratos solo para módulos que existen; `Settings` sin campos de proveedores; nada reexportado en `pricing/__init__.py` ni `data/__init__.py` | Nada "por si acaso". Además, si `pricing/__init__.py` reexportara el baseline, importar el puerto cargaría scikit-learn. |
| **KISS** | `wiring.py` son dos `if`; el mapeo es una función pura `map_row` | Dos opciones no justifican un registro de plugins. |
| **Errores explícitos** | `PriceModelNotAvailableError`, `TooManyInvalidRowsError`, `ValueError` con mensaje en `train` y en `build_price_model` | Mensajes que dicen qué pasó y qué hacer, en vez de un error críptico de scikit-learn. |

**La excepción que se discutió (C4 de `03-decision.md`):** `scripts/train_price_model.py` usa `BaselinePriceModel` directamente, sin pasar por `wiring.py`. No rompe la regla: `wiring.py` sirve para **usar** un modelo a través del puerto, y entrenar es **construir** el adaptador. Es como una fábrica de motores: la fábrica sí conoce el motor concreto que arma; el coche solo conoce "un motor que cumple estas medidas".

## Preguntas de entrevista

**1. ¿Por qué separaste `CarFeatures` de `CarListing` y por qué con herencia?**
Porque el modelo de precio se usa justo cuando **no** conoces el precio. Si la entrada exigiera `price`, habría que inventar un precio falso para poder pedir una estimación. Con herencia, `CarListing` es "características + precio", así que también puedo estimar un anuncio real y comparar el estimado con lo que piden. Y como `CarFeatures` prohíbe campos extra, no hay forma de que el precio se cuele en la entrada del modelo.

**2. ¿Cómo cambiarías el baseline por el modelo real de AutoPrice Radar?**
Implemento `AutoPriceRadarModel.estimate` (o una clase nueva con ese método), y en `wiring.py` ya existe la opción `PRICE_MODEL=radar`. Nada más cambia: las tools, el agente y la API solo conocen el `Protocol` `PriceModel`. Eso es el principio abierto/cerrado: agrego un adaptador sin modificar a quien lo usa. Y si Radar trae datos mexicanos, solo hace falta un mapeo nuevo en `data/` hacia el mismo `CarListing`.

**3. Tu R² es 0.12. ¿No es un modelo malo?**
El R² castiga el error al cuadrado, y unos pocos autos de hasta 2.95 millones de USD dominan la suma: el 1 % más caro genera el 89 % del error cuadrático. Las métricas que importan para el uso real cuentan otra historia: el MAE es 36 % menor que el de predecir siempre la mediana, el error típico (mediana) es de unos 6 mil USD y el rango cubre el 79.6 % de los precios reales cuando promete 80 %. Es un baseline honesto y medido. Para mejorarlo usaría `accident` y `clean_title`, que hoy no están en el esquema compartido.

**4. ¿Cómo calculas el rango de precio y cómo sabes que es confiable?**
Durante el entrenamiento hago validación cruzada: cada auto de `train` se predice con un modelo que no lo vio. Con esos errores (en logaritmo) tomo los percentiles 10 y 90 y los guardo. Al estimar, multiplico el precio por esos factores. Lo confiable es que **lo mido**: en `validation`, que el modelo nunca vio, el 79.6 % de los precios reales cayó dentro del rango, casi exactamente el 80 % prometido.

**5. ¿Qué hace `import-linter` y por qué no basta con una regla escrita en la documentación?**
Revisa el grafo de imports del paquete contra contratos escritos en `pyproject.toml`; por ejemplo, que solo `pricing/baseline.py` importe scikit-learn o que `data/` y `pricing/` no se importen entre sí. Corre en el CI, así que una regla que se rompe hace fallar el PR, en vez de depender de que alguien se acuerde en la revisión. Lo comprobé rompiendo una regla a propósito: `lint-imports` dio `BROKEN` y código de salida 1.
