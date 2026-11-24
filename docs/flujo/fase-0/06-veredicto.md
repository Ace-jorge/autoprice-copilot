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
