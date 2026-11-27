# Fase 0 — Implementación

> Autor: desarrollador (Claude Code). Rama: `fase-0-esqueleto` (desde `main` en `f1e8c7c`).
> Base: `01-plan.md` + cambios de `03-decision.md` (APROBADO CON CAMBIOS).

## Qué hice

Commits de la rama, en orden:

| Commit | Contenido |
|---|---|
| `135d4dd` `chore: fix .gitignore encoding and ignore env variants` | **Primer commit** (decisión R2a). `.gitignore` reescrito en UTF‑8 sin BOM y LF. Agrega `.env.*`, `!.env.example`, `.pytest_cache/`, `.ruff_cache/`, `dist/`, `*.egg-info/`. |
| `9530feb` `chore: add uv project, tooling config and minimal READMEs` | `pyproject.toml` (backend `uv_build`, `requires-python >=3.11`, runtime solo `pydantic>=2`, grupo `dev` con `pytest` y `ruff`, config de ruff y pytest), `uv.lock`, `.python-version` (`3.12`), `src/autoprice_copilot/__init__.py`, `README.md`, `README.es.md`. |
| `56acea2` `feat(schema): add CarListing model` | `src/autoprice_copilot/schema.py`. |
| `bc9cae0` `test(schema): cover CarListing validation` | `tests/test_schema.py` (29 pruebas). |
| `694a637` `ci: add GitHub Actions workflow` | `.github/workflows/ci.yml`. |
| `94ba6d5` `chore: add .env.example` | Plantilla de variables, exactamente las de la decisión 9 del plan. |
| (este commit) `docs: add phase 0 implementation notes and explanation` | Este archivo y `docs/explicaciones/fase-0.md`. |

### Checklist contra `03-decision.md` §5

1. Rama `fase-0-esqueleto` desde `main` ✅ (después de que `uv` se instaló y de que `CLAUDE.md`, `docs/` y `.agents/` quedaron en `main` en `379ccdd`).
2. `.gitignore` primero, sin BOM, LF, con todas las entradas pedidas ✅ (salidas abajo).
3. `pyproject.toml`, `uv.lock`, `.python-version` según decisiones 1, 2, 3, 4, 6 y 7 ✅. Sin dependencias extra.
4. `schema.py` según decisión 5 + `price` con `allow_inf_nan=False` ✅. Campos y tipos idénticos a la tabla (ver nota sobre el cambio de spec más abajo). Sin normalizar transmisión ni convertir millas.
5. Pruebas: todo el plan de pruebas + `inf`/`nan`, `city="   "` → `None`, fronteras (`mileage_km=0`, `year=1900`, `year=año actual + 1`), `hash()`, `model=""` y `source=""`, año actual calculado con `datetime.date.today().year` ✅.
6. CI: `permissions: contents: read`, matriz 3.11/3.12 con `UV_PYTHON` a nivel de job, `setup-uv` con `enable-cache: true` sin `cache-dependency-glob`, pasos en el orden pedido, sin secretos, sin `--no-sync` ✅.
7. `.env.example` con `GOOGLE_API_KEY` ✅.
8. READMEs mínimos y honestos (C4) ✅.
9. Código, comentarios, docstrings y nombres de pruebas en inglés ✅.
10. Salidas locales pegadas abajo ✅.
11. CI remoto: **la rama no se ha subido** (ver "Resultado de las pruebas").
12. Este archivo y `docs/explicaciones/fase-0.md` ✅.
13. No se tocaron `CLAUDE.md`, `docs/PROYECTO.md`, `.claude/` ni `.agents/` ✅.

### Verificación del `.gitignore` (instrucción 2)

```text
$ head -c 3 .gitignore | od -c
0000000   #       S
0000003
```
No aparece `357 273 277` (el BOM). `file .gitignore` → `ASCII text`.

```text
$ git check-ignore -v .env .env.local
.gitignore:2:.env	.env
.gitignore:3:.env.*	.env.local
exit=0          # los dos ignorados

$ git check-ignore .env.example
exit=1          # NO ignorado
```

Nota: con `-v`, `git check-ignore -v .env.example` imprime la regla `.gitignore:4:!.env.example` y sale con código 0, porque `-v` muestra también las reglas de excepción (`!`). La comprobación correcta de "no ignorado" es sin `-v`, que sale con 1. Las pruebas se hicieron con archivos vacíos temporales (`.env.local`, `.env.example`) que se borraron después; no se leyó `.env`.

## Qué cambió respecto al plan y por qué

1. **`uv` lo instaló el agente, no el usuario.** La decisión R5a dice que lo instala el usuario. El usuario me lo pidió explícitamente ("instala uv con winget") y se instaló con `winget install --id=astral-sh.uv -e` (uv 0.13.9). Resultado igual al que pedía la decisión.
2. **Los READMEs entraron en el commit de tooling**, no en un commit `docs:` al final como decía el plan. `pyproject.toml` declara `readme = "README.md"` y `uv_build` falla al construir el paquete si el archivo no existe, así que tienen que llegar juntos para que cada commit sea instalable.
3. **`fail-fast: false` en la matriz del CI.** No estaba en el plan. Sin él, si el job 3.11 falla GitHub cancela el 3.12 y no se puede reportar el resultado de **ambos** jobs, que es lo que pide la instrucción 11. Es una línea.
4. **Versiones de las acciones:** `actions/checkout@v7` y `astral-sh/setup-uv@v10`, las últimas *major* publicadas (consultadas con `gh api .../releases/latest`: `v7.0.1` y `v10.4.0`).
5. **Cotas de las dependencias de desarrollo:** `uv add --dev pytest ruff` escribió `pytest>=9.2.0` y `ruff>=0.17.6`. Las versiones exactas igual las fija `uv.lock`.
6. **`authors` sin correo:** `uv init` pone el correo de `git config`; lo dejé solo con el nombre (`Ace-jorge`) para no publicar el correo en un repo público.
7. **Advertencia del campo `model` (C3):** no apareció. Corrí `uv run pytest -W error` (las advertencias se convierten en errores) y pasaron las 29 pruebas. Por eso **no** se usó `protected_namespaces=()`.

## Riesgos y dudas

1. **Cambio en la especificación después de la decisión (`f1e8c7c`, "split CarFeatures from CarListing").** `docs/PROYECTO.md` ahora define `CarFeatures` (sin precio) y `CarListing(CarFeatures)` (con `price`, `currency`, `source`). La propia tabla de fases dice que la fase 1 hace ese ajuste *"si la fase 0 solo creó `CarListing`"*. Como la decisión aprobada pide implementar el plan tal como está, **la fase 0 crea solo `CarListing` plano**, con los mismos campos, tipos y reglas que tendrá la suma de los dos modelos. La separación queda para la fase 1. Esto además resuelve la observación O1 de la decisión.
2. **ruff 0.17 también revisa los `.md`.** `ruff format --check .` revisa 22 archivos y no 3, porque esta versión formatea los bloques de código Python dentro de Markdown (incluye `CLAUDE.md`, `docs/PROYECTO.md`, `.claude/` y `.agents/`). Hoy todos pasan. Riesgos: (a) un bloque de Python mal formateado en cualquier `.md` hace fallar el CI; (b) correr `uv run ruff format .` sin `--check` podría reescribir archivos que el desarrollador no debe tocar. No cambié la configuración porque no estaba aprobado. Si se quiere limitar ruff a `.py`, se agrega `extend-exclude = ["*.md"]` en `[tool.ruff]`. Lo decide el coordinador.
3. **Finales de línea.** `core.autocrlf=true` en esta máquina: git guarda LF en el repositorio pero puede reescribir los archivos con CRLF en la copia de trabajo al hacer checkout. El repositorio (lo que ve el CI) tiene `.gitignore` en LF. No agregué `.gitattributes` porque no estaba en el plan.

## Cómo correrlo (Windows / PowerShell)

Si la terminal se abrió antes de instalar `uv`, ciérrala y abre una nueva.

```powershell
cd <ruta-al-repo>
git switch fase-0-esqueleto
uv sync --locked
uv run python --version
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Para simular el job de Python 3.11 del CI sin tocar el `.venv` del proyecto:

```powershell
$env:UV_PYTHON = "3.11"
$env:UV_PROJECT_ENVIRONMENT = "$env:TEMP\autoprice-venv311"
uv sync --locked
uv run python --version
uv run pytest
Remove-Item Env:UV_PYTHON, Env:UV_PROJECT_ENVIRONMENT
```

## Resultado de las pruebas

### Local, Python 3.12 (el de `.python-version`)

```text
$ uv --version
uv 0.13.9 (6b2d39dcc 2026-11-17 x86_64-pc-windows-msvc)

$ uv sync --locked
Resolved 13 packages in 1ms
Checked 13 packages in 3ms

$ uv run python --version
Python 3.12.10

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
22 files already formatted   # 20 antes de agregar los dos .md de esta fase

$ uv run pytest
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0
rootdir: <ruta-al-repo>
configfile: pyproject.toml
testpaths: tests
collected 29 items

tests\test_schema.py .............................                       [100%]

============================= 29 passed in 0.22s ==============================
```

### Local, Python 3.11 (simulando el job 3.11 con `UV_PYTHON=3.11`)

```text
$ uv sync --locked
Using CPython 3.11.18
Installed 13 packages
$ uv run python --version
Python 3.11.18
$ uv run pytest -q
29 passed in 2.39s
```

Esto confirma que `UV_PYTHON` sí le gana a `.python-version` (observación B1).

### CI en GitHub

**No se ha ejecutado: la rama `fase-0-esqueleto` no se subió a `origin`.** Cuando el usuario haga `git push -u origin fase-0-esqueleto`, el workflow corre los dos jobs; hay que anotar aquí el resultado de cada uno y su línea de `python --version` (instrucción 11).

---

## Correcciones (ronda 2)

> Base: `06-veredicto.md`, ronda 1 (CAMBIOS REQUERIDOS, menores). Misma rama `fase-0-esqueleto`.

### Cambios aplicados

| # (veredicto §4) | Cambio | Commit |
|---|---|---|
| 1 (R1) | `extend-exclude = ["*.md"]` en `[tool.ruff]` de `pyproject.toml`. Ruff ya no revisa ni puede reescribir `.md`. | `1d3ad2a` `chore(ruff): exclude markdown from lint and format` |
| 2 (R2) | `test_blank_optional_string_becomes_none` pasa `blank` (`""` y `"   "`) a los **cuatro** opcionales y comprueba que los cuatro quedan en `None`. | `8aa0109` `test(schema): cover all optional blank fields` |
| 3 (C1) | Respuesta a la pregunta 3 de `docs/explicaciones/fase-0.md` reescrita: Pydantic ignora campos desconocidos por defecto, así que `ciudad="Puebla"` en vez de `city` se perdería en silencio; con `forbid` falla. Se aclara que con un obligatorio (`odometer` en vez de `mileage_km`) fallaría de todas formas. La viñeta de `extra="forbid"` de la sección 2 no hablaba de pérdida silenciosa, así que no se cambió. | `c9c970d` `docs(explicaciones): correct extra="forbid" interview answer` |
| 4 (O1) | Las dos apariciones de la ruta local en este archivo (sección "Cómo correrlo" y la salida de `pytest`) ahora dicen `<ruta-al-repo>`. | este commit |
| 7 | `05-revision-codigo-antigravity.md` y `06-veredicto.md` en un commit aparte, **sin modificarlos**. | `c736160` `docs: add phase 0 code review and coordinator verdict (round 1)` |

`schema.py`, `CLAUDE.md`, `docs/PROYECTO.md`, `.claude/` y `.agents/` no se tocaron.

### Verificación de la ruta local (punto 4)

```text
$ git grep -n -F 'Users\linkp'
exit=1          # sin coincidencias en archivos rastreados
$ git grep -n -i 'linkp'
exit=1
```

**Duda para el coordinador:** `git grep` sale limpio en la copia de trabajo, pero los archivos `05-revision-codigo-antigravity.md` (línea 36) y `06-veredicto.md` (líneas 43 y 69) **citan la misma ruta** `C:\Users\linkp\...` al describir la observación O1. La instrucción 7 pide subirlos sin modificarlos, así que esas tres apariciones **sí quedan en la rama**. No las cambié: son archivos del revisor y del coordinador. Si se quieren limpiar, lo tiene que hacer quien los escribió.

### Resultado de las pruebas (local, Python 3.12.10)

```text
$ uv sync --locked
Resolved 13 packages in 1ms
Checked 13 packages in 1ms

$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
3 files already formatted      # antes: 22–23 (incluía los .md)

$ uv run pytest
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0
configfile: pyproject.toml
testpaths: tests
collected 29 items

tests\test_schema.py .............................                       [100%]

============================= 29 passed in 0.15s ==============================
```

El número de pruebas sigue en 29: el cambio del punto 2 agrega `assert` dentro de una prueba que ya existía, no pruebas nuevas.

### CI en GitHub (punto 6)

El usuario pidió subir la rama y se subió con `git push -u origin fase-0-esqueleto`.

**Primera corrida: falló** ([run 45301596483](https://github.com/Ace-jorge/autoprice-copilot/actions/runs/45301596483), commit `4306e35`). Los dos jobs fallaron en "Set up job", antes de ejecutar cualquier paso:

```text
##[error]Unable to resolve action `astral-sh/setup-uv@v10`, unable to find version `v10`
```

- **Causa:** `astral-sh/setup-uv` no publica una etiqueta flotante de versión mayor (`v10`), solo etiquetas exactas (`v10.0.0` … `v10.4.0`); se comprobó con `gh api repos/astral-sh/setup-uv/git/matching-refs/tags/v10`. En la ronda 1 se usó `@v10` suponiendo que existía, como sí pasa con `actions/checkout@v7`. Justo es lo que el coordinador quería verificar con la corrida real (O2).
- **Corrección:** `astral-sh/setup-uv@v10.4.0` (la última publicada), con un comentario en el workflow que explica por qué va con versión exacta. Commit `c78948a` `fix(ci): pin setup-uv to an exact release tag`. `actions/checkout@v7` se deja igual porque esa etiqueta sí existe.

**Segunda corrida: en verde** ([run 45301709753](https://github.com/Ace-jorge/autoprice-copilot/actions/runs/45301709753), commit `c78948a`).

| Job | Resultado | `Show Python version` | ruff check | ruff format --check | pytest |
|---|---|---|---|---|---|
| Lint and tests (Python 3.11) | ✅ verde (10 s) | `Python 3.11.18` | `All checks passed!` | `3 files already formatted` | `29 passed in 0.23s` |
| Lint and tests (Python 3.12) | ✅ verde (9 s) | `Python 3.12.16` | `All checks passed!` | `3 files already formatted` | `29 passed in 0.26s` |

El job 3.11 imprime `3.11.18`, no 3.12: `UV_PYTHON` le gana a `.python-version` también en el CI (observación B1 de la decisión). El runner fue `ubuntu-latest` (imagen `ubuntu-26.04`) y la corrida no usó ningún secreto.

Este último cambio a `04-implementacion.md` se sube en un commit `docs:` aparte; ese commit vuelve a disparar el CI, pero no toca código.
