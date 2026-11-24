# Fase 0 — Revisión del plan (Antigravity)

> Revisor: Antigravity. Plan revisado: `docs/flujo/fase-0/01-plan.md`.
> Referencia: `docs/PROYECTO.md` y `CLAUDE.md`.

El plan está bien acotado al alcance de la Fase 0, cumple las restricciones de `docs/PROYECTO.md` (costo cero, pruebas sin internet ni llaves, esquema `CarListing` fiel a la especificación, sin adelantar fases ni crear carpetas vacías) y justifica con claridad sus decisiones. Hay un punto bloqueante en el diseño del CI y varias mejoras concretas recomendadas.

## Bloqueantes

### 1. Conflicto entre `.python-version` (`3.12`) y la matriz de CI (`3.11` y `3.12`)
- **Ubicación:** `docs/flujo/fase-0/01-plan.md`, tabla "Archivos" (línea 24) y "Decisiones técnicas #3 y #8" (líneas 48–50 y 93).
- **Qué está mal:** El plan propone crear `.python-version` fijado a `3.12` y ejecutar en GitHub Actions una matriz `3.11` / `3.12` con `astral-sh/setup-uv` → `uv sync --locked` → `uv run ...`, sin indicar cómo el workflow sobrescribe `.python-version` para el job de `3.11`.
- **Por qué importa:** En `uv`, el archivo `.python-version` tiene prioridad sobre el intérprete instalado en el runner (incluso si `setup-uv` descarga Python `3.11`). Sin forzar la versión de la matriz, el job de `3.11` usará silenciosamente Python `3.12`, dejando sin verificar la compatibilidad real con `>=3.11` que exige `docs/PROYECTO.md` (línea 88).
- **Qué propongo:** Configurar `UV_PYTHON: ${{ matrix.python-version }}` en el `env:` del job de `.github/workflows/ci.yml` (o pasar `--python ${{ matrix.python-version }}` en `uv sync` y `uv run`) y añadir un paso `uv run python --version` para comprobar en los logs del CI qué versión ejecutó cada job.

## Recomendados

### 1. Rechazar valores no finitos (`inf`, `nan`) en `CarListing.price`
- **Ubicación:** `docs/flujo/fase-0/01-plan.md`, "Decisiones técnicas #5" (línea 68) y "Plan de pruebas" (línea 134).
- **Qué está mal:** La validación planeada para `price: float` es solo `> 0`, sin deshabilitar `inf`/`nan`.
- **Por qué importa:** En Pydantic v2, `Field(gt=0)` acepta `float("inf")` porque `inf > 0` evalúa a `True`. Un valor infinito corrompería el entrenamiento del modelo en `scikit-learn` (fase 1) y rompe la serialización JSON estándar (tool calling en fase 2 y FastAPI en fase 7).
- **Qué propongo:** Declarar `price` con `Field(gt=0, allow_inf_nan=False)` en `src/autoprice_copilot/schema.py` y agregar `float("inf")` y `float("nan")` a los casos parametrizados de rechazo en `tests/test_schema.py`.

### 2. Corregir `.gitignore` (BOM UTF-8 y variantes `.env.*`) como primer commit
- **Ubicación:** `docs/flujo/fase-0/01-plan.md`, "Archivos" (línea 31) y "Decisiones técnicas #10" (línea 118).
- **Qué está mal:** El `.gitignore` actual empieza con un BOM UTF-8 (`EF BB BF`) justo antes de `.env` y mezcla saltos de línea LF/CRLF, pero el plan agenda su corrección recién en el 5.º commit (`chore: add .env.example and update .gitignore`).
- **Por qué importa:** Aunque Git moderno tolera el BOM en `.gitignore`, herramientas auxiliares o versiones antiguas pueden fallar al interpretar la primera regla (`.env`). Además, cubrir solo `.env` deja expuestas variantes comunes como `.env.local`.
- **Qué propongo:** Mover la actualización de `.gitignore` (UTF-8 sin BOM, finales LF, agregando `.env.*` y `!.env.example` junto a los cachés previstos) al primer commit de la rama y verificar con `git check-ignore -v .env`.

### 3. Completar casos borde en `tests/test_schema.py`
- **Ubicación:** `docs/flujo/fase-0/01-plan.md`, "Plan de pruebas" (líneas 124–141).
- **Qué está mal:** El plan de pruebas omite varios comportamientos que la sección "Decisiones técnicas #5" promete: (a) campo opcional con solo espacios (`"   "` → `None`, línea 64); (b) valores frontera válidos (`mileage_km=0`, `year=1900`, `year=año actual + 1`, líneas 65–66); (c) que `CarListing` sea *hashable* (`hash(listing)`, justificación de `frozen=True` en línea 73); y (d) string vacío en `model` y `source` además de `make`.
- **Por qué importa:** Un validador mal ordenado respecto a `str_strip_whitespace=True` puede pasar con `""` y fallar con `"   "`, y los límites de `year` y `mileage_km` son propensos a errores de `<` vs `<=`.
- **Qué propongo:** Añadir esos casos parametrizados a `tests/test_schema.py`; son unas pocas líneas y cierran la cobertura del contrato.

### 4. Usar `uv run --no-sync` y permisos mínimos en el workflow de CI
- **Ubicación:** `docs/flujo/fase-0/01-plan.md`, "Decisiones técnicas #8" (líneas 91–96).
- **Qué está mal:** Tras `uv sync --locked`, el plan ejecuta `uv run ruff ...` y `uv run pytest` sin `--no-sync` (o `--locked`) y no especifica el bloque `permissions` en el workflow.
- **Por qué importa:** Sin `--no-sync`, cada `uv run` vuelve a comprobar la sincronización del entorno; con `--no-sync` después de `uv sync --locked`, el CI usa exactamente el entorno recién validado. Declarar `permissions: contents: read` aplica principio de mínimo privilegio en GitHub Actions.
- **Qué propongo:** Ejecutar `uv run --no-sync ruff check .`, `uv run --no-sync ruff format --check .` y `uv run --no-sync pytest` tras `uv sync --locked`, y declarar `permissions: contents: read` en `.github/workflows/ci.yml`.

### 5. Cerrar las dudas operativas antes de `/fase-implementa 0`
- **Ubicación:** `docs/flujo/fase-0/01-plan.md`, "Riesgos y dudas" (líneas 146–150).
- **Qué está mal:** Quedan tres puntos abiertos que bloquean o ensucian la ejecución si no se definen en `03-decision.md`: instalación de `uv`, destino de los archivos sin rastrear (`CLAUDE.md`, `docs/`, `.agents/`) y nombre de la variable de Gemini.
- **Por qué importa:** Incluir archivos base sin rastrear dentro de `fase-0-esqueleto` mezclaría la configuración inicial del repositorio con el diff de la Fase 0; y dejar indefinido `GOOGLE_API_KEY` obligaría a retrabajo en la Fase 2.
- **Qué propongo:** Que `03-decision.md` resuelva explícitamente: (a) instalar `uv` (o confirmar que el usuario lo instaló) antes de implementar; (b) que el usuario haga commit de `CLAUDE.md`, `docs/PROYECTO.md` y `.agents/` en `main` antes de crear `fase-0-esqueleto`; y (c) confirmar `GOOGLE_API_KEY` en `.env.example` (es la variable por defecto de `langchain-google-genai`).

## Opcionales

### 1. Prever para Fase 1 el encaje entre `CarListing.price` obligatorio y `PriceModel.estimate`
- **Ubicación:** `docs/PROYECTO.md` (líneas 50 y 60) y `docs/flujo/fase-0/01-plan.md`, "Decisiones técnicas #5" (línea 68).
- **Qué está mal:** No es un defecto del plan de Fase 0 (que respeta correctamente `docs/PROYECTO.md`), pero existe una tensión en la especificación: `CarListing.price` es obligatorio y `> 0`, mientras que `PriceModel.estimate(listing: CarListing)` en Fase 1 y el tool `estimate_price` en Fase 2 tendrán que estimar el precio de un auto cuando el usuario aún no conoce su precio.
- **Por qué importa:** Conviene resolverlo con el usuario antes de diseñar la Fase 1 (por ejemplo, si `price` pasa a `float | None` o si se añade un modelo de entrada sin precio en `schema.py` actualizando `docs/PROYECTO.md`) para no improvisar valores centinela como `price=1.0`.
- **Qué propongo:** Mantener `CarListing.price` obligatorio en Fase 0 tal como dicta `docs/PROYECTO.md`, y llevar esta pregunta al inicio del diseño de Fase 1.

### 2. Explicitar idioma inglés en código y configuración de caché en `setup-uv`
- **Ubicación:** `docs/flujo/fase-0/01-plan.md`, "Archivos" (líneas 25–28) y "Decisiones técnicas #8" (línea 93).
- **Qué está mal:** El plan no menciona explícitamente que docstrings, comentarios y nombres de pruebas en `src/` y `tests/` van en inglés (`docs/PROYECTO.md`, línea 96), ni los parámetros de caché de `astral-sh/setup-uv`.
- **Por qué importa:** Tenerlo presente evita correcciones menores en la revisión de código y asegura que la caché de `uv` en CI se invalide correctamente al cambiar `uv.lock`.
- **Qué propongo:** Verificar al implementar que todo código/comentario/test esté en inglés, y usar `enable-cache: true` con `cache-dependency-glob: "uv.lock"` en `astral-sh/setup-uv`.
