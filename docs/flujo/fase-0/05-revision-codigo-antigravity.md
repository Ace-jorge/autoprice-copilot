# Fase 0 — Revisión de código (Antigravity)

> Revisor: Antigravity. Rama revisada: `fase-0-esqueleto` contra `main` (`f1e8c7c..43485d6`, 7 commits, 13 archivos).
> Referencia: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-0/03-decision.md` y `docs/flujo/fase-0/04-implementacion.md`.

La implementación cumple con `docs/PROYECTO.md` y con todas las instrucciones de `03-decision.md`: el código en `src/autoprice_copilot/schema.py` es limpio, mínimo y fácil de explicar; las 29 pruebas en `tests/test_schema.py` cubren camino principal, fronteras, rechazos, inmutabilidad y hash sin red ni llaves; no hay secretos, código muerto ni archivos prohibidos modificados; y `.gitignore` quedó sin BOM UTF-8 ignorando `.env` y `.env.*` sin ignorar `.env.example`.

Verificación local realizada durante la revisión:
- `.venv\Scripts\ruff.exe check .`: `All checks passed!`
- `.venv\Scripts\ruff.exe format --check .`: `22 files already formatted`
- `.venv\Scripts\pytest.exe -W error`: `29 passed in 0.23s`
- `git check-ignore -v .env .env.local` → ambos ignorados; `git check-ignore .env.example` → `exit=1` (no ignorado).

## Bloqueantes

Ninguno.

## Recomendados

### 1. Excluir archivos Markdown (`*.md`) en la configuración de `ruff`
- **Ubicación:** `pyproject.toml`, sección `[tool.ruff]` (líneas 14–16).
- **Qué está mal:** Con `ruff 0.17.6`, `ruff format --check .` analiza los 19 archivos `.md` del repositorio además de los 3 archivos `.py` (confirmado con `ruff format --check --verbose .`: incluye `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/`, `.agents/`, `docs/flujo/` y `docs/explicaciones/`).
- **Por qué importa:** Primero, cualquier bloque de código Python ilustrativo o abreviado en un documento de revisión, explicación o en `docs/PROYECTO.md` hará fallar el CI en fases futuras. Segundo, si el desarrollador ejecuta `uv run ruff format .` en local, `ruff` podría reescribir `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` o `.agents/`, incumpliendo la regla de no modificar esos archivos.
- **Qué propongo:** Agregar `extend-exclude = ["*.md"]` dentro de `[tool.ruff]` en `pyproject.toml` para que `ruff` solo valide y formatee archivos Python (coincide con la duda #2 que ya señaló el desarrollador en `04-implementacion.md`).

### 2. Probar los cuatro campos opcionales en `test_blank_optional_string_becomes_none`
- **Ubicación:** `tests/test_schema.py`, función `test_blank_optional_string_becomes_none` (líneas 63–68), en relación con `CarListing._blank_to_none` en `src/autoprice_copilot/schema.py` (línea 40).
- **Qué está mal:** La prueba solo pasa strings vacíos y con espacios en `city` y `version`, dejando sin cubrir `fuel_type` y `cosmetic_condition`.
- **Por qué importa:** En la Fase 1 `schema.py` se refactorizará para separar `CarFeatures` y `CarListing`. Si al mover el decorador `@field_validator("version", "fuel_type", "city", "cosmetic_condition", mode="before")` se omitiera por error `fuel_type` o `cosmetic_condition`, la suite actual seguiría pasando en verde.
- **Qué propongo:** Incluir `fuel_type=blank` y `cosmetic_condition=blank` en `test_blank_optional_string_becomes_none` y verificar que los cuatro campos queden en `None`.

## Opcionales

### 1. Evitar rutas locales con usuario en reportes de implementación
- **Ubicación:** `docs/flujo/fase-0/04-implementacion.md` (líneas 78 y 122).
- **Qué está mal:** Las instrucciones de "Cómo correrlo" (línea 78) y la salida pegada de `pytest` (línea 122) contienen la ruta local `C:\Users\linkp\proyectos\autoprice-copilot`.
- **Por qué importa:** No hay ningún secreto ni afecta al código ejecutable, pero en un repositorio público de portafolio conviene no exponer rutas locales con el nombre de usuario de Windows, sobre todo en los comandos de ejemplo.
- **Qué propongo:** Usar un marcador genérico (`<ruta-al-repo>`) en la sección "Cómo correrlo" a partir de la próxima fase (o al actualizar este archivo si se hace ronda de cambios).

### 2. Confirmar el CI en GitHub Actions al subir la rama
- **Ubicación:** `.github/workflows/ci.yml` (líneas 1–42) y `docs/flujo/fase-0/04-implementacion.md` (líneas 146–148).
- **Qué está mal:** El workflow está bien escrito y Python 3.11/3.12 se probaron en local, pero la rama `fase-0-esqueleto` todavía no se ha subido a `origin`, así que el CI aún no ha corrido en GitHub Actions.
- **Por qué importa:** Hasta correrlo en GitHub no queda verificada en vivo la ejecución en `ubuntu-latest` con `actions/checkout@v7`, `astral-sh/setup-uv@v10` y la caché de `uv`.
- **Qué propongo:** Al hacer `git push -u origin fase-0-esqueleto`, verificar que ambos jobs (3.11 y 3.12) terminen en verde mostrando cada uno su versión de Python en el paso `Show Python version` antes de fusionar a `main`.
