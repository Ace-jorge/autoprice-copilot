# Fase 0 explicada: el esqueleto del proyecto

## Qué problema resuelve

Antes de hablar con un LLM, de buscar documentos o de armar un agente, el proyecto necesita **cimientos** que no fallen:

1. **Que cualquiera pueda instalarlo igual.** Si en tu máquina hay una versión de una librería y en la del entrevistador otra, algo puede romperse "sin razón". `uv` y su archivo `uv.lock` lo evitan.
2. **Que los errores se detecten solos.** `ruff` revisa el estilo y errores comunes, `pytest` corre las pruebas y GitHub Actions (el CI) hace las dos cosas cada vez que subes código.
3. **Que los secretos no se filtren.** Las llaves de API viven en `.env`, que git ignora. En el repo solo va `.env.example`, una plantilla vacía.
4. **Que todos hablen el mismo idioma de datos.** El modelo `CarListing` define qué es un "anuncio de auto" para todo el proyecto. Cualquier dataset se traduce primero a `CarListing`, y el resto del código nunca ve las columnas originales.

## Cómo funciona paso a paso

### 1. El proyecto con `uv`

`pyproject.toml` es la "ficha técnica" del paquete:

```toml
[project]
name = "autoprice-copilot"
requires-python = ">=3.11"
dependencies = ["pydantic>=2"]

[dependency-groups]
dev = [
    "pytest>=9.2.0",
    "ruff>=0.17.6",
]
```

- `dependencies` es lo que necesita el programa para funcionar. Por ahora solo `pydantic`.
- `dev` es lo que solo necesitas para desarrollar (pruebas y lint).
- `uv sync` lee esto, crea el entorno virtual `.venv` e instala **exactamente** las versiones de `uv.lock`.

### 2. El esquema `CarListing`

Está en `src/autoprice_copilot/schema.py`. Es una clase de **Pydantic**: describes los campos con sus tipos y Pydantic valida los datos al crear el objeto.

```python
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class CarListing(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    make: NonEmptyStr
    mileage_km: int = Field(ge=0)
    transmission: Literal["manual", "automatic", "other"]
    price: float = Field(gt=0, allow_inf_nan=False)
    currency: Literal["USD", "MXN"]
```

(Fragmento recortado: la clase real tiene los 12 campos.)

Cómo se lee:

- `NonEmptyStr`: texto al que se le quitan los espacios de las orillas y que no puede quedar vacío.
- `Field(ge=0)`: "mayor o igual a 0". `Field(gt=0)`: "mayor que 0".
- `allow_inf_nan=False`: rechaza infinito y "no es un número" (`nan`). Sin esto, `inf` pasaría la regla `> 0` y rompería la regresión de la fase 1.
- `Literal[...]`: solo se aceptan esos valores exactos.
- `extra="forbid"`: si alguien pasa una columna que no existe en el esquema (por ejemplo `odometer`, que es como se llama el kilometraje en algunos datasets de EE.UU.), falla. Así nadie puede "colar" columnas crudas.
- `frozen=True`: una vez creado, el anuncio no se puede modificar. Eso también permite usarlo en un `set` o como llave de diccionario.

Además hay dos validadores propios:

```python
@field_validator("version", "fuel_type", "city", "cosmetic_condition", mode="before")
@classmethod
def _blank_to_none(cls, value: Any) -> Any:
    if isinstance(value, str) and not value.strip():
        return None
    return value
```

Un texto vacío en un campo opcional se convierte en `None`. Así "no hay ciudad" se escribe de una sola forma.

El otro revisa que `year` esté entre 1900 y el año actual + 1, calculando el año **al momento de validar**:

```python
max_year = datetime.date.today().year + 1
```

Si se pusiera `2027` a mano, el código se haría viejo solo.

### 3. Las pruebas

`tests/test_schema.py` crea anuncios válidos e inválidos. Ejemplo de prueba **parametrizada** (una sola función que pytest corre con muchos casos):

```python
@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"transmission": "cvt"}, id="unknown-transmission"),
        pytest.param({"price": float("inf")}, id="infinite-price"),
        pytest.param({"odometer": 1000}, id="extra-raw-column"),
    ],
)
def test_invalid_values_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CarListing(**required_fields(**overrides))
```

`pytest.raises(ValidationError)` significa: "esta prueba pasa **solo si** Pydantic rechaza los datos". También se prueban las **fronteras** (`year=1900`, `mileage_km=0`), que es donde suelen esconderse los errores de `<` contra `<=`.

### 4. El CI

`.github/workflows/ci.yml` le dice a GitHub qué hacer en cada push:

```yaml
strategy:
  matrix:
    python-version: ["3.11", "3.12"]
env:
  UV_PYTHON: ${{ matrix.python-version }}
steps:
  - run: uv sync --locked
  - run: uv run python --version
  - run: uv run ruff check .
  - run: uv run ruff format --check .
  - run: uv run pytest
```

(Fragmento simplificado.)

- La **matriz** corre todo dos veces: con Python 3.11 y con 3.12.
- `UV_PYTHON` es necesario porque `.python-version` dice `3.12`. Sin él, el job "3.11" en realidad usaría 3.12 y nadie se daría cuenta. Por eso hay un paso que imprime la versión.
- `--locked` hace que el CI falle si `uv.lock` no coincide con `pyproject.toml`.
- `permissions: contents: read`: el CI solo puede leer el repo (mínimo privilegio).
- No usa ningún secreto: así se demuestra que las pruebas no necesitan llaves.

## Por qué se eligió así

| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| `uv` | `pip` + `requirements.txt`, Poetry | `uv` es muy rápido, maneja versiones de Python y el lockfile en una sola herramienta. |
| Layout `src/` | Paquete en la raíz | Obliga a instalar el paquete para probarlo, así las pruebas ven lo mismo que vería un usuario. |
| Pydantic | `dataclass` | `dataclass` no valida tipos ni rangos; Pydantic sí. Además, en la fase 2 Pydantic genera el JSON Schema de las tools para el function calling. |
| `Literal` | `Enum` | Se serializa como texto simple y el JSON Schema queda limpio. |
| Normalizar datos en el mapeo (fase 1) | Normalizar en el esquema | Cada dataset tiene sus rarezas (millas, "A/T"...). Si viven en su mapeo, cambiar de fuente no toca el esquema. |
| Sin carpetas vacías de fases futuras | Crear toda la estructura ya | Una carpeta vacía es código muerto; cada una nace en su fase. |

**Nota sobre el cambio de especificación:** después de aprobar el plan, la especificación separó el esquema en `CarFeatures` (lo que sabes del auto, **sin** precio) y `CarListing` (características + precio, moneda y origen). La razón es que el modelo de precio estima el precio de un auto del que **todavía no** sabes el precio, así que su entrada no puede exigir `price`. La fase 0 dejó un `CarListing` con todos los campos, y la fase 1 hace la separación.

## 5 preguntas de entrevista

**1. ¿Para qué sirve `uv.lock` si ya tienes `pyproject.toml`?**
`pyproject.toml` dice *qué* necesitas y con qué rango (`pydantic>=2`). `uv.lock` fija la versión **exacta** de cada paquete, incluidas las dependencias de tus dependencias. Así tu máquina, la de otra persona y el CI instalan lo mismo. En el CI uso `uv sync --locked` para que falle si alguien cambió `pyproject.toml` y olvidó actualizar el lock.

**2. ¿Por qué validar los datos con Pydantic y no confiar en el dataset?**
Porque los datos reales vienen sucios: precios en 0, kilometrajes negativos, columnas con otros nombres. Si un dato malo entra, el error aparece mucho después (en la regresión o en una respuesta del LLM) y cuesta encontrarlo. Validar en la entrada hace que falle en el punto exacto y con un mensaje claro. Ejemplo concreto: sin `allow_inf_nan=False`, un precio infinito pasaría la regla `> 0`.

**3. ¿Qué significa `extra="forbid"` y por qué lo usaste?**
Que el modelo rechaza cualquier campo que no esté declarado. Por defecto Pydantic hace lo contrario: **ignora** los campos que no conoce, sin avisar. Lo usé para hacer cumplir una regla de arquitectura: el resto de la app solo trabaja con `CarListing`, nunca con columnas crudas.

Donde más ayuda es en los campos **opcionales**. Si un mapeo se equivoca y pasa `ciudad="Puebla"` en vez de `city="Puebla"`, sin `forbid` Pydantic descartaría `ciudad` en silencio y `city` quedaría en `None`: el dato se pierde y nadie se entera. Con `forbid`, falla de inmediato y señala el campo mal nombrado. (Con un campo obligatorio, como pasar `odometer` en vez de `mileage_km`, fallaría de todas formas porque falta `mileage_km`.)

**4. Tu CI prueba Python 3.11 y 3.12. ¿Cómo sabes que de verdad corre en 3.11?**
Porque `uv` respeta `.python-version` (que dice 3.12) a menos que lo fuerces. Por eso paso la versión de la matriz en la variable `UV_PYTHON` y agregué un paso que imprime `python --version`. En local lo comprobé con `UV_PYTHON=3.11`: uv descargó 3.11.18 y las 29 pruebas pasaron. Sin eso, decir "soporta 3.11+" sería una afirmación no verificada.

**5. ¿Cómo manejas las llaves de API para que no terminen en GitHub?**
Las llaves van en `.env`, que está en `.gitignore`, igual que cualquier variante (`.env.*`). La única excepción es `.env.example`, una plantilla con los nombres de las variables y valores vacíos, para que quien clone el repo sepa qué configurar. El código las leerá solo desde variables de entorno, y el CI no tiene ningún secreto configurado: eso prueba que las pruebas no dependen de llaves reales.
