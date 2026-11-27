# Fase 0 — Veredicto del coordinador (código)

## Ronda 1

> Coordinador: Claude Code (`--agent coordinador`).
> Rama revisada: `fase-0-esqueleto` contra `main` (`git diff main...fase-0-esqueleto`: 7 commits, 13 archivos, `135d4dd..43485d6`).
> Documentos: `04-implementacion.md`, `05-revision-codigo-antigravity.md`, `03-decision.md`, `docs/PROYECTO.md` (incluido el cambio del usuario `f1e8c7c`, "split CarFeatures from CarListing in spec").

### 1. Veredicto

**CAMBIOS REQUERIDOS (menores)**

El código es correcto, mínimo y fiel a la especificación y a `03-decision.md`. No hay defectos en `schema.py`, ni secretos, ni archivos prohibidos modificados, ni dependencias de más. No se aprueba todavía por dos motivos:

- El CI **no ha corrido en GitHub**. Es un entregable de la fase 0 y hoy solo está comprobado en local.
- `ruff` revisa y puede **reescribir** archivos `.md` protegidos (`CLAUDE.md`, `docs/PROYECTO.md`, `.claude/`, `.agents/`). Lo verifiqué yo con `ruff format --check -v .`.

Los cambios son pequeños. Se aplican con `/fase-corrige 0` y después se hace una ronda corta de 05 y 06.

### 2. Resultado de pytest y ruff (corridos por el coordinador, uv 0.13.9, Python 3.12.10)

```text
$ uv run pytest
collected 29 items
tests\test_schema.py .............................                       [100%]
============================= 29 passed in 0.20s ==============================

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
23 files already formatted
```

Los 23 archivos son 3 `.py` y 20 `.md`. Entre los `.md` están `CLAUDE.md`, `docs/PROYECTO.md`, `.claude/**`, `.agents/**`, todos los de `docs/flujo/fase-0/` (incluido el `05` sin rastrear) y `docs/explicaciones/fase-0.md`.

### 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| R1 | Excluir `*.md` de ruff (`extend-exclude = ["*.md"]`) | **Aceptada** | Lo verifiqué: ruff 0.17 incluye los `.md`. Un `uv run ruff format .` sin `--check` podría reescribir `docs/PROYECTO.md` o `CLAUDE.md`, que nadie salvo el usuario debe tocar. Además, cualquier bloque de Python de ejemplo en un documento de flujo podría tumbar el CI. Ruff está para el código, no para la documentación. |
| R2 | Probar los cuatro opcionales en `test_blank_optional_string_becomes_none` | **Aceptada** | Cuesta dos argumentos y dos `assert`. Protege justo el refactor de la fase 1 (`CarFeatures`/`CarListing`), donde ese validador se va a mover. |
| O1 | Quitar la ruta local `C:\Users\linkp\...` de `04-implementacion.md` | **Aceptada** | No es un secreto, pero expone el usuario de Windows en un repo público de portafolio, y ya hay ronda de cambios. Se usa `<ruta-al-repo>`. |
| O2 | Confirmar el CI en GitHub Actions | **Aceptada y obligatoria** | La fase 0 entrega "CI". Sin una corrida real no está verificado que existan `actions/checkout@v7` y `astral-sh/setup-uv@v10`, ni que funcione en `ubuntu-latest`. Es condición para aprobar. |

### Cambios del desarrollador respecto al plan

| # | Cambio | Decisión | Razón |
|---|---|---|---|
| D1 | `uv` lo instaló el agente, no el usuario | **Aceptado** | El usuario lo pidió explícitamente; su instrucción manda sobre la decisión. El resultado es el pedido. |
| D2 | READMEs en el commit de tooling | **Aceptado** | Razón técnica válida: `uv_build` necesita el `readme` declarado para que cada commit se pueda instalar. |
| D3 | `fail-fast: false` en la matriz | **Aceptado** | Hace falta para reportar los dos jobs (instrucción 11). Una línea. |
| D4 | `authors` sin correo | **Aceptado** | Buena decisión de privacidad. |
| D5 | `CarListing` plano pese al cambio de spec `f1e8c7c` | **Aceptado** | La propia tabla de fases asigna la separación `CarFeatures`/`CarListing` a la fase 1 ("si la fase 0 solo creó `CarListing`"). Hacerla ahora sería trabajo sin plan aprobado. |
| D6 | Sin `protected_namespaces=()` | **Aceptado** | Se verificó con `pytest -W error` que no hay advertencia (C3 de la decisión). |
| D7 | Riesgo 3 (`core.autocrlf`, sin `.gitattributes`) | **No se hace** | El repositorio guarda LF, el CI corre en Linux y ruff detecta el fin de línea de cada archivo. No hay problema real que resolver. |

### Observación propia del coordinador

| # | Observación | Decisión |
|---|---|---|
| C1 | En `docs/explicaciones/fase-0.md`, la respuesta a la pregunta 3 dice que, si un mapeo pasa `odometer` **en vez de** `mileage_km`, `extra="forbid"` evita "perder el dato en silencio". Es impreciso: en ese caso falla de todas formas porque falta `mileage_km`, que es obligatorio. Donde `forbid` evita una pérdida silenciosa es en los **campos opcionales**: `ciudad="Puebla"` en vez de `city` se descartaría sin aviso y `city` quedaría en `None`. | **Corregir.** El usuario tiene que poder defender esto en una entrevista con el ejemplo correcto. |

### 4. Instrucciones para el desarrollador (`/fase-corrige 0`)

1. En `pyproject.toml`, sección `[tool.ruff]`, agrega `extend-exclude = ["*.md"]`. Verifica que `uv run ruff format --check .` reporte **3 files** y que `uv run ruff check .` siga en verde. Pega las dos salidas.
2. En `tests/test_schema.py`, `test_blank_optional_string_becomes_none` pasa `blank` a los **cuatro** opcionales (`version`, `fuel_type`, `city`, `cosmetic_condition`) y comprueba que los cuatro quedan en `None`.
3. En `docs/explicaciones/fase-0.md`, reescribe la respuesta a la pregunta 3 (y la viñeta de `extra="forbid"` de la sección 2 si repite la idea) con el ejemplo correcto de C1: un campo opcional mal nombrado (`ciudad` en vez de `city`) que sin `forbid` se perdería en silencio.
4. En `04-implementacion.md`, cambia todas las apariciones de `C:\Users\linkp\proyectos\autoprice-copilot` por `<ruta-al-repo>`. Comprueba con `git grep -n "Users\\\\linkp"` que no queda ninguna en la rama.
5. Agrega al final de `04-implementacion.md` una sección **"Ronda 2"** con los cambios de los puntos 1 a 4 y la salida de `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .` y `uv run pytest`. **No borres** la ronda 1.
6. CI en GitHub: el **usuario** sube la rama (`git push -u origin fase-0-esqueleto`). En la "Ronda 2" anota, para **cada** job (3.11 y 3.12), si quedó en verde y la línea que imprimió el paso `Show Python version`. Si algún job falla, corrígelo y explica la causa. Sin esto no se aprueba la fase.
7. Haz commit de `docs/flujo/fase-0/05-revision-codigo-antigravity.md` y `06-veredicto.md` **sin modificarlos**, en un commit `docs:` aparte.
8. Commits con Conventional Commits, uno por tema (por ejemplo `chore(ruff): exclude markdown from lint and format`, `test(schema): cover all optional blank fields`, `docs: ...`).
9. No toques `schema.py` (salvo que el CI revele un fallo real), `CLAUDE.md`, `docs/PROYECTO.md`, `.claude/` ni `.agents/`.

### 5. Fuera de alcance de la fase 0

- Separar `CarFeatures` y `CarListing`: es de la **fase 1**, como dice la especificación.
- `.gitattributes`, modo estricto de Pydantic (por ejemplo, rechazar `"2019"` como texto o `True` como entero), Python 3.13 en la matriz, `pre-commit`, mypy/pyright y `pytest-socket`.
- Cualquier dependencia nueva, carpeta de fases futuras o carga de configuración desde el entorno.
- Merge a `main`: lo hace el usuario cuando la ronda 2 quede **APROBADA**.

---

## Ronda 2

> Cambios revisados: `43485d6..f13c2e2` (`git diff 43485d6..fase-0-esqueleto`) y la rama completa contra `main` (14 commits).
> Documentos: `04-implementacion.md` (sección "Correcciones (ronda 2)") y `05-revision-codigo-antigravity.md` (sección "Ronda 2", todavía sin commit en la copia de trabajo).
> La rama está en `origin` (`origin/fase-0-esqueleto` = `f13c2e2`).

### 1. Veredicto

**APROBADO**

Las nueve instrucciones de la ronda 1 se cumplieron. La corrida real en GitHub hizo justo lo que se esperaba de ella: encontró un fallo que en local no se veía (`astral-sh/setup-uv@v10` no existe como etiqueta flotante). El desarrollador diagnosticó la causa, la corrigió con la versión exacta `v10.4.0` y documentó todo con los enlaces a las dos corridas. Los dos jobs quedaron en verde y el de 3.11 imprime `Python 3.11.18`, lo que demuestra que `UV_PYTHON` funciona también en el CI (B1).

### 2. Resultado de pytest y ruff (corridos por el coordinador, Python 3.12.10)

```text
$ uv run pytest
tests\test_schema.py .............................                       [100%]
============================= 29 passed in 0.15s ==============================

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
3 files already formatted        # ronda 1: 23 (incluía .md); ahora solo los .py
```

Búsqueda de secretos en `git diff main...fase-0-esqueleto` (`nvapi-`, `AIza`, `sk-`, correos): sin coincidencias.

**CI en GitHub:** los resultados (run `45301709753`, ambos jobs en verde) vienen del reporte del desarrollador con enlace. Como coordinador solo uso git, pytest y ruff, así que **el usuario** confirma en la pestaña *Actions* que esa corrida y la del último commit (`f13c2e2`, solo docs) están en verde antes del merge.

### 3. Observaciones del revisor (ronda 2)

| # | Observación | Decisión | Razón |
|---|---|---|---|
| — | Sin bloqueantes, recomendados ni opcionales; confirma los cinco cambios | **Aceptada** | La verifiqué por mi cuenta con el diff: `extend-exclude`, los cuatro opcionales en la prueba, la respuesta 3 corregida, `setup-uv@v10.4.0` y las rutas en `04`. Coincide. |
| — | Nota: la ruta local sigue citada en la ronda 1 de `05` | **Se deja así** | Ver la duda del desarrollador abajo. |

### Revisión de los cambios del desarrollador (ronda 2)

| # | Punto | Decisión | Razón |
|---|---|---|---|
| D8 | `setup-uv@v10` → `@v10.4.0` con comentario | **Aceptado** | Arreglo mínimo y con la causa verificada. Fijar la versión exacta además hace el CI más reproducible: es el mismo principio que `uv.lock`, aplicado a las acciones. `actions/checkout@v7` se queda igual porque esa etiqueta sí existe y el CI lo comprobó. |
| D9 | La viñeta de `extra="forbid"` de la sección 2 de la explicación no se cambió | **Aceptado** | Lo verifiqué: esa viñeta habla de "colar columnas crudas", no de pérdida silenciosa. La instrucción 3 decía "si repite la idea", y no la repite. |
| D10 | Duda: la ruta `C:\Users\...` sigue citada en la ronda 1 de `05` y `06` | **Se deja así** | (a) No es un secreto: solo es el usuario de Windows. (b) Esos textos ya están en el historial de git (`c736160`); editarlos ahora no los borra de ahí y reescribir el historial está prohibido. (c) Las rondas anteriores no se reescriben. Desde la fase 1 los documentos de flujo usan `<ruta-al-repo>`. |

### 4. Instrucciones para el desarrollador

1. Haz commit de `docs/flujo/fase-0/05-revision-codigo-antigravity.md` (ronda 2) y `docs/flujo/fase-0/06-veredicto.md` (ronda 2) **sin modificarlos**, en un commit `docs: add phase 0 round 2 review and approval`, y súbelo a `fase-0-esqueleto` solo si el usuario lo autoriza.
2. No hagas más cambios de código en esta fase.
3. El **usuario** confirma en *Actions* que el último commit de la rama está en verde y hace el merge de `fase-0-esqueleto` a `main` (por PR o merge normal; sin `--force`, sin borrar historial).
4. Desde la fase 1, en los documentos de flujo usa `<ruta-al-repo>` en lugar de rutas locales.

### 5. Fuera de alcance de la fase 0

- Separar `CarFeatures` y `CarListing`, `download_data.py`, `docs/DATOS.md`, `PriceModel` y baseline: **fase 1**, después de `/fase-plan 1` y su `03-decision.md`.
- Reescribir rondas anteriores o el historial de git para quitar la ruta local.
- `.gitattributes`, modo estricto de Pydantic, Python 3.13, `pre-commit`, mypy/pyright y `pytest-socket`.
