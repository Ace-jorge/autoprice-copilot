# Fase 0 — Plan: esqueleto del proyecto

> Autor: desarrollador (Claude Code). Estado: pendiente de revisión.
> Se verificó que `docs/PROYECTO.md` existe y se usó como fuente de verdad.

## Objetivo

Dejar el repositorio listo para que las fases 1 a 7 solo agreguen funcionalidad, sin pelear con la configuración:

- Proyecto Python gestionado con **uv** (dependencias y entorno reproducibles con `uv.lock`).
- **ruff** para lint y formato, y **pytest** para pruebas, configurados en `pyproject.toml`.
- **CI en GitHub Actions** que corre lint, formato y pruebas en cada push y pull request, sin llaves ni internet más allá de instalar dependencias.
- `.env.example` con las variables que el proyecto va a necesitar (sin valores reales).
- `src/autoprice_copilot/schema.py` con el modelo Pydantic `CarListing`, que es el contrato compartido con AutoPrice Radar, con sus pruebas.

**Tecnología de la vacante que cubre:** Python (más las prácticas de ingeniería que se esperan de un AI Engineer: empaquetado, lint, pruebas, CI y manejo de secretos).

## Archivos

| Archivo | Acción | Para qué sirve |
|---|---|---|
| `pyproject.toml` | crear | Metadatos del paquete, dependencias (`pydantic`), grupo `dev` (`pytest`, `ruff`), configuración de ruff y pytest, build backend. |
| `uv.lock` | crear (lo genera `uv`) | Fija versiones exactas para que local y CI instalen lo mismo. |
| `.python-version` | crear | Versión de Python que usa uv por defecto en local (`3.12`). |
| `src/autoprice_copilot/__init__.py` | crear | Marca el paquete y expone `__version__`. |
| `src/autoprice_copilot/schema.py` | crear | Modelo `CarListing` (Pydantic v2) con las validaciones del esquema. |
| `tests/__init__.py` | no se crea | No hace falta con el modo de import de pytest que se configura (ver decisiones). |
| `tests/test_schema.py` | crear | Pruebas de `CarListing`: caso válido, opcionales, y rechazos. |
| `.github/workflows/ci.yml` | crear | CI: instala con uv, corre `ruff check`, `ruff format --check` y `pytest`. |
| `.env.example` | crear | Plantilla de variables de entorno, sin valores secretos. |
| `.gitignore` | modificar | Agregar `.pytest_cache/`, `.ruff_cache/`, `dist/`, `*.egg-info/`. Se reescribe sin BOM (hoy el archivo empieza con un BOM UTF‑8). Se mantienen `.env` y `data/`. |
| `README.md` / `README.es.md` | crear | Versión mínima: qué es el proyecto, "en construcción", cómo instalar (`uv sync`) y correr pruebas. El README completo es de la fase 7. |
| `docs/flujo/fase-0/04-implementacion.md` | crear (al implementar) | Reporte de implementación. |
| `docs/explicaciones/fase-0.md` | crear (al implementar) | Explicación en español sencillo + 5 preguntas de entrevista. |

**No se crean** las carpetas `data/`, `pricing/`, `providers/`, `rag/`, `tools/`, `agent/`, `mcp_server/`, `api/` ni `app/`. Cada una nace en su fase con código real; crearlas vacías sería el "código muerto" que la especificación pide evitar.

## Decisiones técnicas

### 1. Layout `src/` con paquete `autoprice_copilot`
- **Elegido:** `src/autoprice_copilot/`, como pide la arquitectura objetivo.
- **Descartado:** paquete en la raíz (`autoprice_copilot/`). Es más fácil importar por accidente el código sin instalar, y las pruebas podrían pasar en local y fallar instaladas.

### 2. Build backend `uv_build`
- **Elegido:** `uv_build` (el que pone `uv init --package` por defecto). No requiere configuración para el layout `src/`.
- **Descartados:** `hatchling` (funciona igual de bien, pero es una dependencia y configuración extra sin beneficio aquí); `setuptools` (más configuración y más legado).

### 3. Versión de Python: `requires-python = ">=3.11"`, `.python-version = 3.12`, CI con matriz 3.11 y 3.12
- La especificación pide 3.11+. En la máquina del usuario está Python 3.12.10, así que local usa 3.12.
- CI prueba **3.11 y 3.12** para que "3.11+" sea una afirmación comprobada y no un supuesto.
- **Descartado:** solo 3.12 en CI (no garantiza el mínimo declarado); 3.13 en la matriz (más tiempo de CI y riesgo de que alguna dependencia de fases futuras, como ChromaDB o sentence-transformers, no tenga ruedas; se puede agregar después).

### 4. Dependencias mínimas en fase 0
- **Runtime:** solo `pydantic>=2`. **Dev (grupo `dev` de uv):** `pytest`, `ruff`.
- **Descartado:** instalar ya LangChain, LangGraph, Chroma, etc. Sería adelantar fases y alargar el CI sin usarlas.
- **Descartado:** `pydantic-settings` para cargar configuración. Todavía no hay código que lea variables; entra en la fase que lo necesite (fase 1 con `PRICE_MODEL` o fase 2 con los proveedores).

### 5. `CarListing` (Pydantic v2)
Campos exactamente como la tabla de `docs/PROYECTO.md`. Validaciones:

| Campo | Regla |
|---|---|
| `make`, `model`, `source` | `str`, se quitan espacios en los extremos, no vacío. |
| `version`, `fuel_type`, `city`, `cosmetic_condition` | `str \| None`, por defecto `None`. Un string vacío o solo espacios se convierte en `None` (así no hay dos formas de decir "no hay dato"). |
| `year` | `int`, entre 1900 y el año actual + 1 (los autos se venden con año‑modelo siguiente). El año actual se calcula al validar, no se fija en el código. |
| `mileage_km` | `int`, `>= 0`. |
| `transmission` | `Literal["manual", "automatic", "other"]`. |
| `price` | `float`, `> 0`. |
| `currency` | `Literal["USD", "MXN"]`. |

Configuración del modelo:
- `extra="forbid"`: si alguien pasa una columna cruda del dataset (por ejemplo `odometer`), falla. Esto hace cumplir la regla "toda la app trabaja solo con `CarListing`, nunca con columnas crudas".
- `frozen=True`: un anuncio es un valor, no algo que se edita; además lo hace *hashable* (útil para deduplicar en fases futuras).
- `str_strip_whitespace=True`.

**Descartados:**
- **Normalizar texto crudo de transmisión** (por ejemplo `"A/T"` → `"automatic"`) o **convertir millas a km** dentro del esquema. Eso es responsabilidad del mapeo de cada dataset (`data/`, fase 1). El esquema solo valida el formato final; si cada fuente tiene sus rarezas, deben vivir en su mapeo.
- **`Enum`** en vez de `Literal` para `transmission` y `currency`: con `Literal` el valor serializado es el string tal cual y el JSON Schema queda simple (útil cuando estas estructuras se usen como argumentos de tools en la fase 2). `Enum` agrega una clase sin beneficio hoy.
- **`Decimal` para `price`**: la especificación dice `float` y el uso es estadístico (regresión), no contable.
- **`dataclass`**: no valida tipos ni rangos.

### 6. Configuración de ruff
- `target-version = "py311"`, `line-length = 100`.
- Reglas: `E`, `F` (errores básicos), `I` (orden de imports), `UP` (sintaxis moderna), `B` (bugbear: errores comunes).
- **Descartado:** `select = ["ALL"]`: genera mucho ruido para un proyecto de aprendizaje y obliga a escribir excepciones por todos lados.

### 7. Configuración de pytest
- `testpaths = ["tests"]`, `addopts = "-ra --import-mode=importlib"`.
- Con `importlib` no hace falta `tests/__init__.py` y las pruebas importan el paquete instalado (`uv sync` instala el proyecto en modo editable).

### 8. CI en GitHub Actions
- Disparadores: `push` a `main` y a `fase-*`, y `pull_request`.
- Pasos: `actions/checkout` → `astral-sh/setup-uv` (con caché) → `uv sync --locked` → `uv run ruff check .` → `uv run ruff format --check .` → `uv run pytest`.
- `--locked` hace que el CI falle si `uv.lock` no coincide con `pyproject.toml` (evita "en mi máquina sí funciona").
- Sin `secrets` en el workflow: así se demuestra que las pruebas corren sin llaves.
- **Descartado:** `pre-commit`. Útil, pero es otra herramienta que aprender y configurar; el CI ya cubre la verificación.

### 9. `.env.example`
Variables (todas vacías o con valor no secreto):

```
# Live LLM providers (free tiers)
NVIDIA_API_KEY=
GOOGLE_API_KEY=
DEFAULT_PROVIDER=nvidia_deepseek
# Model IDs are verified and filled in during phase 2
NVIDIA_MODEL_ID=
GEMINI_MODEL_ID=
# Price model
PRICE_MODEL=baseline
```

- Solo las variables que la especificación ya nombra o que las fases 1–2 van a usar seguro. Las de OpenAI, Anthropic, Bedrock, Vertex y Azure se agregan en la fase 6.
- Los IDs de modelo quedan vacíos a propósito: la especificación pide verificarlos en build.nvidia.com y en la documentación de Google antes de fijarlos, y eso corresponde a la fase 2.

### 10. Rama y commits
- Rama `fase-0-esqueleto` desde `main`.
- Commits previstos (Conventional Commits): `chore: add uv project and tooling config`, `feat(schema): add CarListing model`, `test(schema): cover CarListing validation`, `ci: add GitHub Actions workflow`, `chore: add .env.example and update .gitignore`, `docs: add minimal READMEs and phase 0 notes`.

## Plan de pruebas

En la fase 0 **no hay nada externo que mockear**: no hay LLM, ni descarga de datos, ni red. Las pruebas son de unidad sobre `CarListing`.

`tests/test_schema.py`:

1. **Camino principal:** un anuncio válido completo se crea y conserva sus valores.
2. **Opcionales:** un anuncio solo con campos obligatorios deja `version`, `fuel_type`, `city`, `cosmetic_condition` en `None`.
3. **String vacío en opcional → `None`.**
4. **Espacios:** `"  Nissan "` queda como `"Nissan"`.
5. **Rechazos (parametrizado, cada uno debe lanzar `ValidationError`):**
   - `transmission="cvt"` (fuera de `manual/automatic/other`)
   - `currency="EUR"`
   - `mileage_km=-1`
   - `price=0` y `price=-100`
   - `year=1899` y `year=<año actual + 2>`
   - `make=""` / `make="   "`
   - falta un campo obligatorio (por ejemplo sin `price`)
   - campo extra no definido (por ejemplo `odometer=1000`)
6. **Inmutable:** asignar `listing.price = 1` lanza error.
7. **Ida y vuelta:** `CarListing.model_validate(listing.model_dump()) == listing` (lo usarán el mapeo y la API).

Verificación adicional: el CI pasa en verde en 3.11 y 3.12 sin secretos configurados.

## Riesgos y dudas

1. ~~**`uv` no está instalado en esta máquina.**~~ **Resuelto:** el usuario autorizó instalarlo y se instaló con `winget install --id=astral-sh.uv -e` (uv 0.13.9). Las terminales que ya estaban abiertas deben reiniciarse para que `uv` aparezca en el PATH.
2. **`CLAUDE.md` del proyecto ya existe** y es uno de los entregables de la fase 0, pero mis instrucciones me prohíben modificarlo. Propongo darlo por cumplido tal como está. Si el coordinador o el revisor quieren agregarle algo (por ejemplo, el comando de CI), lo tendría que editar el usuario.
3. **Archivos sin commit en `main`:** `CLAUDE.md`, `docs/` y `.agents/` están sin rastrear (`??`). Necesitan estar en git para que la rama de la fase 0 y el CI los tengan. **Duda para el coordinador:** ¿los sube el usuario a `main` antes de empezar, o los incluyo sin cambios en un primer commit de la rama (`chore: track project spec and agent docs`)? Incluirlos no es modificarlos, pero prefiero que se decida explícitamente.
4. **Nombre de la variable de Gemini:** la especificación no la nombra. Propongo `GOOGLE_API_KEY` porque es la que lee por defecto `langchain-google-genai`. Si se prefiere `GEMINI_API_KEY`, se cambia ahora y no en la fase 2.
5. **Campo `model` en Pydantic:** Pydantic v2 reserva el prefijo `model_` para sus métodos. El campo `model` (sin guion bajo) no debería chocar, pero si alguna versión emite advertencia, se configura `protected_namespaces=()` y se documenta. Lo verifico al implementar.
6. **Rango de `year`:** 1900 como mínimo es una cota de sanidad, no un filtro de datos. Si el dataset de la fase 1 trae autos más antiguos o valores raros, el filtrado de atípicos se decide en esa fase, no se ajusta el esquema en silencio.
7. **Repositorio remoto:** no hay `remote` configurado. El CI solo se puede ver en verde cuando el usuario cree el repo en GitHub y haga push. Mientras tanto verifico en local los mismos comandos que corre el CI.

## Fuera de alcance

- Descarga de datos, mapeo a `CarListing`, `docs/DATOS.md`, `tests/fixtures/` con el dataset mini y el modelo de precio (fase 1).
- Cargar configuración desde variables de entorno en código, proveedores de LLM y verificación de IDs de modelo (fase 2).
- RAG, Chroma, embeddings (fase 3); agente LangGraph y evals (fase 4); MCP (fase 5); adaptadores de otros proveedores (fase 6).
- FastAPI, Streamlit, Dockerfile y README completo con diagrama (fase 7).
- `pre-commit`, chequeo de tipos (mypy/pyright) y bloqueo de red en pruebas (`pytest-socket`). Se pueden proponer en fases que tengan código de red.
