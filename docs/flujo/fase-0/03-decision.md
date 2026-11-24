# Fase 0 — Decisión del coordinador (plan)

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `docs/flujo/fase-0/01-plan.md`, `docs/flujo/fase-0/02-revision-antigravity.md`, `docs/PROYECTO.md`, `CLAUDE.md`.
> Estado del repo verificado: `main` tiene un commit (`7d1c124`, con `.claude/` y `.gitignore`), hay remoto `origin` en GitHub, y `CLAUDE.md`, `docs/` y `.agents/` siguen sin rastrear. `uv` **no** está instalado (`uv: command not found`). Python local: 3.12.10. El `.gitignore` confirma BOM UTF-8 al inicio y un `\r\n` suelto en la última línea.

## 1. Veredicto

**APROBADO CON CAMBIOS**

El plan es fiel a la especificación: no adelanta fases, no crea carpetas vacías, mantiene las pruebas sin red ni llaves y define `CarListing` exactamente como dice la tabla de `docs/PROYECTO.md`. Lo que falta es que la matriz de CI pruebe de verdad Python 3.11, y unos endurecimientos baratos (valores no finitos, `.gitignore`, casos borde). Con las instrucciones de abajo se puede implementar.

## 2. Resultado de pytest y ruff

No aplica: esta es la decisión sobre el **plan**; todavía no hay código. Se correrán en `06-veredicto.md`.

## 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| B1 | `.python-version = 3.12` hace que el job 3.11 de la matriz corra en 3.12 sin avisar | **Aceptada** (bloqueante) | Es correcta: `uv` respeta `.python-version` salvo que se le fuerce la versión. Sin arreglarlo, "3.11+" sería una afirmación falsa en el README y en una entrevista. Se resuelve con `UV_PYTHON` desde la matriz y un paso que imprima la versión. |
| R1 | Rechazar `inf`/`nan` en `price` con `allow_inf_nan=False` | **Aceptada** | Una línea. `inf > 0` pasa la validación `gt=0` y rompería la regresión de la fase 1 y la serialización JSON de las fases 2 y 7. |
| R2a | Arreglar `.gitignore` (sin BOM, LF) y que sea el **primer** commit de la rama | **Aceptada** | Verifiqué el BOM y el `\r\n`. Proteger secretos es lo primero, antes de crear `.env.example`. |
| R2b | Ignorar `.env.*` con excepción `!.env.example` | **Aceptada** | Cubre `.env.local`, `.env.prod`, etc. sin costo. La excepción evita ignorar la plantilla. |
| R3 | Casos borde en pruebas (opcional con solo espacios, fronteras de `year` y `mileage_km`, `hash()`, vacíos en `model` y `source`) | **Aceptada** | Prueba lo que el plan ya promete. Las fronteras son donde aparecen los errores de `<` contra `<=`. |
| R4a | `permissions: contents: read` en el workflow | **Aceptada** | Mínimo privilegio, una línea, buena práctica que se puede defender en entrevista. |
| R4b | `uv run --no-sync` después de `uv sync --locked` | **Rechazada** | Redundante. Si `uv.lock` no cuadra con `pyproject.toml`, `uv sync --locked` ya hace fallar el job antes de llegar a `uv run`; si cuadra, `uv run` no cambia nada. Agrega una bandera que el usuario tendría que explicar sin beneficio real. El CI usa los mismos comandos que `CLAUDE.md` (`uv run ruff ...`, `uv run pytest`). |
| R5a | Definir quién instala `uv` | **Aceptada** | Lo instala **el usuario** (ver "Antes de implementar"). Instalar software en el sistema es decisión del dueño de la máquina, no del agente. |
| R5b | `CLAUDE.md`, `docs/` y `.agents/` se suben a `main` antes de crear la rama | **Aceptada** | Así el diff de la fase 0 contiene solo trabajo de la fase 0. Lo hace el usuario. |
| R5c | Confirmar `GOOGLE_API_KEY` | **Aceptada** | Es la variable que lee por defecto `langchain-google-genai`. Se fija ahora para no tener que cambiarla en la fase 2. |
| O1 | Tensión entre `CarListing.price` obligatorio y `PriceModel.estimate(listing)`, que estima el precio de un auto del que todavía no se conoce el precio | **Aceptada como pendiente de la fase 1** (no se toca en la fase 0) | Es un hallazgo real de diseño. En la fase 0, `price` queda obligatorio como dice la especificación. Antes de `/fase-plan 1`, **el usuario** decide si cambia `docs/PROYECTO.md` (por ejemplo, un modelo de entrada sin precio). Nadie inventa precios centinela como `price=1.0`. |
| O2a | Código, comentarios, docstrings y nombres de pruebas en inglés | **Aceptada** | Ya lo exige `docs/PROYECTO.md`; solo se recuerda. |
| O2b | `enable-cache: true` en `setup-uv` | **Aceptada** | Explícito y barato. |
| O2c | `cache-dependency-glob: "uv.lock"` | **Rechazada** | El valor por defecto de `setup-uv` ya incluye `uv.lock` y `pyproject.toml`. Fijarlo solo a `uv.lock` es configuración extra que además cubre menos. |

### Observaciones propias del coordinador

| # | Observación | Decisión |
|---|---|---|
| C1 | Riesgo 7 del plan ("no hay remoto") ya no aplica: existe `origin` en GitHub. | El CI se puede ver en verde cuando el usuario suba la rama. |
| C2 | Riesgo 2 (`CLAUDE.md` ya existe y es entregable de la fase 0). | Se da por cumplido tal como está. El desarrollador no lo modifica. |
| C3 | Riesgo 5 (campo `model` y prefijo `model_` de Pydantic). | No se usa `protected_namespaces=()` "por si acaso". Solo si aparece una advertencia real al correr las pruebas, y se documenta en `04-implementacion.md`. |
| C4 | README mínimo en la fase 0. | Permitido, pero breve y honesto: qué es, "en construcción", `uv sync`, `uv run pytest`. Sin diagrama, sin tabla de proveedores y sin prometer funciones que todavía no existen. |

## 4. Antes de implementar (lo hace el usuario)

1. Instalar `uv`: `winget install --id=astral-sh.uv -e`. Abrir una terminal nueva y comprobar con `uv --version`.
2. Hacer commit en `main` de `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-0/01-plan.md`, `02-revision-antigravity.md`, `03-decision.md` y `.agents/`, **sin modificarlos**. Mensaje sugerido: `docs: add project spec, agent rules and phase 0 plan`.

El desarrollador **no** empieza `/fase-implementa 0` hasta que `uv --version` funcione y `git status` en `main` no muestre esos archivos como `??`.

## 5. Instrucciones para el desarrollador

1. Crea la rama `fase-0-esqueleto` desde `main` (después de los pasos 1 y 2 del usuario).
2. **Primer commit** (`chore: fix .gitignore encoding and ignore env variants`): reescribe `.gitignore` en UTF-8 **sin BOM** y con finales **LF**. Debe contener al menos `.env`, `.env.*`, `!.env.example`, `data/`, `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.ruff_cache/`, `dist/`, `*.egg-info/`. Verifica y pega en `04-implementacion.md` la salida de:
   - `head -c 3 .gitignore | od -c` (no debe aparecer `357 273 277`)
   - `git check-ignore -v .env .env.local` (los dos ignorados)
   - `git check-ignore -v .env.example` (debe salir con código 1, es decir, **no** ignorado)
3. Crea `pyproject.toml`, `uv.lock` y `.python-version` como dice el plan (decisiones 1, 2, 3, 4, 6 y 7): `requires-python = ">=3.11"`, `.python-version` = `3.12`, backend `uv_build`, runtime solo `pydantic>=2`, grupo `dev` solo con `pytest` y `ruff`. No agregues otras dependencias.
4. Implementa `src/autoprice_copilot/schema.py` según la decisión 5 del plan, más `price` con `allow_inf_nan=False`. Campos y tipos **idénticos** a la tabla de `docs/PROYECTO.md`. Sin normalizar transmisión ni convertir millas dentro del esquema.
5. `tests/test_schema.py` cubre todo el "Plan de pruebas" del plan **y además**:
   - rechazo de `price=float("inf")` y `price=float("nan")`
   - opcional con solo espacios (`city="   "`) → `None`
   - fronteras válidas: `mileage_km=0`, `year=1900`, `year=<año actual + 1>`
   - `hash(listing)` funciona y dos anuncios iguales tienen el mismo hash
   - `model=""` y `source=""` rechazados, igual que `make=""`
   - el año actual se calcula en la prueba (`datetime.date.today().year`), nunca fijo
6. `.github/workflows/ci.yml`:
   - `permissions: contents: read`
   - matriz `python-version: ["3.11", "3.12"]` y `env: UV_PYTHON: ${{ matrix.python-version }}` a nivel de job
   - `astral-sh/setup-uv` con `enable-cache: true` (sin `cache-dependency-glob` personalizado)
   - pasos: `uv sync --locked` → `uv run python --version` → `uv run ruff check .` → `uv run ruff format --check .` → `uv run pytest`
   - sin `secrets` ni variables de llaves
   - **sin** `--no-sync`
7. `.env.example` exactamente con las variables de la decisión 9 del plan (`GOOGLE_API_KEY` confirmado). Valores vacíos salvo `DEFAULT_PROVIDER=nvidia_deepseek` y `PRICE_MODEL=baseline`.
8. `README.md` (inglés) y `README.es.md` (español), mínimos y honestos (ver C4).
9. Todo el código, comentarios, docstrings y nombres de pruebas en **inglés**.
10. Antes de cerrar, corre en local y pega la salida en `04-implementacion.md`: `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`. Todo en verde.
11. Si el usuario sube la rama, anota en `04-implementacion.md` el resultado del CI en **ambos** jobs (3.11 y 3.12), incluida la línea de `python --version` de cada uno. Si no se subió, dilo explícitamente.
12. Escribe `docs/flujo/fase-0/04-implementacion.md` y `docs/explicaciones/fase-0.md` (español sencillo + 5 preguntas de entrevista).
13. No modificas `CLAUDE.md`, `docs/PROYECTO.md`, `.claude/` ni `.agents/`.

## 6. Fuera de alcance de la fase 0

- Descarga de datos, mapeos a `CarListing`, `docs/DATOS.md`, `tests/fixtures/`, `PriceModel` y baseline (fase 1).
- **Resolver la tensión `price` obligatorio contra `estimate()` (O1)**: lo decide el usuario en `docs/PROYECTO.md` antes de `/fase-plan 1`.
- Cargar configuración desde el entorno en código (`pydantic-settings`), proveedores de LLM e IDs de modelo verificados (fase 2).
- RAG, Chroma, embeddings (fase 3); LangGraph y evals (fase 4); MCP (fase 5); otros proveedores (fase 6); FastAPI, Streamlit, Docker y README final (fase 7).
- `pre-commit`, mypy/pyright, `pytest-socket`, Python 3.13 en la matriz y `uv run --no-sync`.
- Carpetas vacías de fases futuras.
