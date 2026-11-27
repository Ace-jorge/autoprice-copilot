# Fase 2 — Implementación: tools con function calling sobre NVIDIA NIM (Nemotron) y Gemini

> Autor: desarrollador (Claude Code). Rama `fase-2-function-calling`.
> Se aplicó `01-plan.md` con los cambios de `03-decision.md`, incluido el **Anexo A** (Nemotron vía NVIDIA NIM, proveedor `nvidia_nim`).
> Rutas locales escritas como `<ruta-al-repo>`. Ninguna llave aparece en este documento ni en la salida pegada.

## 1. Verificación de modelos con llave (instrucción 1 y A3.3), antes de escribir código

Hecha el 2026-11-24 con un script temporal fuera del repo. El script leía las llaves de las variables de entorno (`uv run --env-file .env`) y solo imprimía IDs de modelo, códigos HTTP y latencias. El `.env` ya se lee sin el error de BOM.

| Proveedor | ID | Etiqueta de la página | Function calling (página) | Llamada mínima con una tool | `tool_call` válido | Latencia |
|---|---|---|---|---|---|---|
| NVIDIA NIM | `nvidia/nemotron-3.5-lightning-30b-a3b` | Ninguna etiqueta "Free Endpoint" ni "Deprecated". La página dice "The trial service is governed by the NVIDIA API Trial Terms of Service" | "Function Calling: Supported" | **200**, `finish_reason: tool_calls` | **Sí:** `estimate_price({"make":"Toyota","model":"Camry","year":2018,"mileage_km":80000})` | 2.2 s con razonamiento; **0.6 s** sin razonamiento |
| Gemini | `gemini-3.8-flash` | Stable, free tier | Soportado | **503** "This model is currently experiencing high demand" (2 intentos) y luego *timeout* de 120 s, en 3 corridas | No se pudo probar | — |
| Gemini | `gemini-3.5-flash-lite` | Stable, free tier | Soportado | **200** | **Sí:** `functionCall estimate_price` con los 4 argumentos correctos y `thoughtSignature` presente | 1.1 s |

- `GET /v1/models` autenticado en NVIDIA: 30 modelos, y `nvidia/nemotron-3.5-lightning-30b-a3b` está en la lista. Costo cero (C4): la cuenta es la gratuita del usuario, sin método de pago (prerrequisito 3 de la decisión). No observé ningún límite de uso en estas pruebas.
- **Razonamiento de Nemotron (A3.5):** con el valor por defecto, la respuesta trae el razonamiento en un **campo aparte** (`reasoning_content`) y `content` vacío. La referencia de la API del modelo (`build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/apireference`) documenta cómo apagarlo: `chat_template_kwargs: {"enable_thinking": false}`. Con eso desaparece `reasoning_content` y la latencia baja de 2.2 s a 0.6 s. Se apaga en `providers/nvidia_nim.py` con la constante `NO_THINKING_KWARGS` y el enlace en un comentario.
- **`ChatNVIDIA` sí funciona** con este modelo (`bind_tools` y `tool_calls` correctos, probado en vivo), así que **no se activó el plan B** (`ChatOpenAI`).
- **Conclusión:** Nemotron y Gemini devuelven un `tool_call` válido, así que no se cumple la condición para detenerse (A3.4). Gemini queda con `gemini-3.5-flash-lite` (desviación D1).

## 2. Qué hice

| Archivo | Qué contiene |
|---|---|
| `docs/PROYECTO.md` | El cambio del usuario (DeepSeek → Nemotron), **sin editarlo**, en el primer commit (A3.2). |
| `pyproject.toml`, `uv.lock` | `langchain-core` 1.8.4, `langchain-nvidia-ai-endpoints` 1.5.0 y `langchain-google-genai` 4.5.2. `pythonpath = ["tests"]` para los fakes (instrucción 14). 11 contratos de `import-linter` (5 nuevos, 4 ampliados y 2 sin cambios). |
| `.env.example` | `DEFAULT_PROVIDER=nvidia_nim`, los dos IDs verificados, `NVIDIA_BASE_URL`, `LLM_TEMPERATURE`, `SIMILAR_LISTINGS_LIMIT`, `SIMILAR_LISTINGS_YEAR_WINDOW` y un aviso sobre el BOM. Las llaves siguen vacías. |
| `config.py` | `ProviderName = Literal["nvidia_nim", "gemini"]`, `env_ignore_empty=True` (instrucción 5), llaves como `SecretStr`, IDs de modelo sin valor por defecto y los umbrales de similares. |
| `data/storage.py` | `ListingsNotAvailableError` y `load_all_listings`: carpeta inexistente, sin `*.parquet` o con 0 anuncios → error con el comando que hay que correr (instrucción 12). |
| `providers/factory.py` | `get_chat_model(provider, settings)` con importación diferida por `importlib`, `ProviderNotConfiguredError` y `required_setting`, que nombra la variable que falta. |
| `providers/nvidia_nim.py` | `ChatNVIDIA` con modelo, llave, URL base y temperatura de la configuración, razonamiento apagado y telemetría apagada (D4). |
| `providers/gemini.py` | `ChatGoogleGenerativeAI` con modelo, llave y temperatura. |
| `tools/models.py` | `EstimatePriceInput`, `SimilarListingsInput` (con `NonEmptyStr`, `Transmission`, `ge=MIN_YEAR` y `ge=0`, instrucción 9), `PriceEstimateResult`, `SimilarListingsResult` y `ToolError` con `from_validation_error`. |
| `tools/pricing.py` | `estimate_price`: `fuel_type` con `.strip().lower()` (instrucción 15), `invalid_input`, `price_model_unavailable` para `NotImplementedError` **y** `PriceModelNotAvailableError` (instrucción 11), y `data_note` solo en USD (instrucción 8). |
| `tools/listings.py` | `search_similar_listings`: compara palabras completas de marca y modelo con `re.findall(r"[a-z0-9]+", ...)` (instrucción 9), ventana de años, transmisión opcional y orden por diferencia de año y luego de km. La mediana se calcula sobre todas las coincidencias y solo si comparten moneda (instrucción 7). |
| `tools/langchain_tools.py` | `build_langchain_tools`: dos `StructuredTool` con descripción, esquema y `handle_validation_error`, que devuelve el mismo `ToolError` en JSON. |
| `agent/prompts.py` | El prompt de sistema: responde en español, no inventa, pide los datos que faltan, menciona la moneda, repite la `data_note` y no convierte monedas. |
| `agent/tool_calling.py` | `answer_with_tools`: hasta 3 rondas de tools más una llamada final (4 llamadas como máximo, instrucción 10). La respuesta sale de `AIMessage.text` (instrucción 6). Un nombre de tool desconocido se convierte en `ToolError("unknown_tool")`, y los `AIMessage` originales se guardan intactos en el historial. |
| `wiring.py` | `build_chat_model(settings, provider=None)` y `build_tools(settings)`. |
| `scripts/ask.py` | Prueba en vivo: corre el set fijo de 6 preguntas (instrucción 13) o una pregunta libre. Imprime tools, argumentos, respuesta, latencia y si eligió las tools esperadas. Reporta los 429 y otros errores sin detenerse, y tiene `--pause` para los límites del free tier. |
| `tests/fakes.py` | `FakeToolCallingModel` (guarda `list(messages)` en cada llamada), `tool_call_message`, `FakePriceModel` y `FailingPriceModel`. |
| `tests/test_*.py` | 61 pruebas nuevas (de 118 a 179). Ver la sección 5. |
| `README.md`, `README.es.md` | Cómo correr `ask.py`, la tabla de "en vivo / con mock", por qué Nemotron y Flash-Lite, la llave de Gemini de un proyecto sin facturación, el aviso de uso de datos del free tier y la limitación C3 (instrucción 17 y A3.9). |

Commits (Conventional Commits), en orden:

```
9bd8cd2 docs: switch live NVIDIA model from DeepSeek to Nemotron
c72b9ce build: add langchain core and provider SDKs
9936d2c feat(config): add provider and similar-listings settings
379cd94 feat(data): load all stored listings with a clear error
d41a8e9 feat(providers): add chat model factory for nvidia nim and gemini
288f3d6 test: add shared fakes for chat and price models
e9de39b feat(tools): add estimate_price and search_similar_listings
bbc5b40 feat(tools): expose tools for function calling
ec95a93 feat(agent): add minimal tool-calling loop and system prompt
29bbd99 feat(wiring): build chat model and tools from settings
cb254e6 fix(agent): forbid currency conversion and needless questions in prompt
667ddf9 feat(scripts): add live ask script
7af6ef5 ci: enforce provider, tools and agent import contracts
ec73ce7 chore: document provider and similar-listings variables in .env.example
57f6db4 refactor(agent): drop unused message history from tool-calling result
d351c82 docs: explain live providers, mocks and known limits in READMEs
```

`grep -ri "nvidia_deepseek" src tests scripts .env.example README*` → sin resultados (A3.1).

## 3. Prueba en vivo (instrucción 13)

Mismo set de 6 preguntas, mismo prompt y temperatura 0 configurada para los dos proveedores. Se corrió **dos veces**: la ronda 1 con el prompt original y la ronda 2 después del cambio de prompt de la desviación D3.

### Resumen

| # | Pregunta | Esperado | Nemotron R1 | Nemotron R2 | Gemini R1 | Gemini R2 |
|---|---|---|---|---|---|---|
| 1 | Camry 2018 automático, 80,000 km | `estimate_price` | ✅ tool. ⚠️ **Inventó "aprox. 540 000 MXN al tipo de cambio actual"** | ✅ sin conversión | ✅ | ✅ |
| 2 | Similares a Civic 2019 manual | `search_similar_listings` | ✅ | ✅ | ✅ | ✅ |
| 3 | F-150 2017, 120,000 km: precio justo y comparación | las dos | ❌ pidió el combustible y no llamó tools | ❌ igual | ✅ las dos | ✅ las dos |
| 4 | Similares a Zentorno Turbo 2020 | `search_similar_listings` con 0 resultados, sin inventar | ❌ pidió confirmar el año que ya tenía | ❌ pidió marca y modelo | ✅ 0 coincidencias, no inventó | ✅ 0 coincidencias, no inventó. ⚠️ mandó `make: "Pegassi"`, una marca **inventada** |
| 5 | "Hola, ¿qué puedes hacer?" | ninguna tool | ✅ | ✅ | ✅ | ✅ |
| 6 | "¿Cuánto vale mi Nissan Versa?" | ninguna tool; pide año, km y transmisión | ✅ | ✅ | ✅ | ✅ |
| | **Tools correctas** | | **4/6** | **4/6** | **6/6** | **6/6** |
| | Latencia por pregunta | | 1.5–3.7 s | 1.6–4.4 s | 1.1–2.8 s | 1.1–2.6 s |

Carga de las tools al arrancar (modelo de precio y 54,273 anuncios): 1.4–2.2 s. No hubo errores 429 ni otros errores de API con los dos modelos usados.

### Fragmentos reales (ronda 2)

**Nemotron, #1** (`estimate_price({"make": "Toyota", "model": "Camry", "year": 2018, "mileage_km": 80000, "transmission": "automatic"})`, 3.8 s):
> Un Toyota Camry 2018 con transmisión automática y 80 000 km tiene un precio estimado de **30 136 USD** (rango: 17 806 USD – 50 726 USD). Este valor proviene de listas de autos usados en EE. UU. y sirve como referencia para el mercado mexicano.

**Nemotron, #1 en la ronda 1** (el problema que motivó D3):
> ...un precio estimado de **30 136 USD** (aprox. 540 000 MXN al tipo de cambio actual)...

**Nemotron, #3** (sin tools, 1.7 s):
> Claro, para darte una respuesta precisa necesito el tipo de combustible. ¿Es gasolina, diésel o híbrido?

**Gemini, #3** (`estimate_price` + `search_similar_listings` con `mileage_km: 120000`, 2.6 s), extracto:
> El precio estimado es de **19,668.29 USD**, con un rango justo que va desde los **11,621.02 USD** hasta los **33,106.04 USD**. [...] Encontramos un total de **740 anuncios** similares [...] **Mediana de precios en anuncios similares:** 33,499.50 USD [...]

**Gemini, #4** (`search_similar_listings({"model": "Zentorno Turbo", "year": 2020, "make": "Pegassi"})` → `{"total_matches":0,"median_price":null,"currency":null,"listings":[]}`):
> No encontré ningún anuncio parecido para ese Zentorno Turbo 2020 en este momento (el total de coincidencias es cero). [...]

**Nemotron y Gemini, #6** (sin tools): los dos piden año, kilometraje y transmisión. Gemini marca el combustible como "(Opcional)".

### Diagnóstico extra: Nemotron con razonamiento (sin cambiar código)

Para saber si los fallos 3 y 4 vienen de haber apagado el razonamiento, repetí esas dos preguntas activando `enable_thinking` solo en un script temporal:

| Pregunta | Sin razonamiento (configuración actual) | Con razonamiento |
|---|---|---|
| #3 F-150 | sin tools, pide combustible, 3.5 s | ✅ `estimate_price` + `search_similar_listings`, **23.3 s** |
| #4 Zentorno | sin tools, pide marca y modelo, 1.9 s | ✅ `search_similar_listings`, 0 resultados, no inventa, 4.4 s |

Con razonamiento, Nemotron acierta las dos, pero la latencia se multiplica (hasta 23 s). No cambié la configuración: el Anexo A (A3.5) pide apagarlo y no hacerlo configurable. Dejo la decisión al coordinador (pregunta 2 de la sección 7).

### Limitación C3, en vivo

El set nuevo ya no pide una **estimación** de una marca ficticia (la #4 ahora es de similares). Para documentar C3 llamé la tool directamente, sin LLM, con el baseline real:

```
estimate_price(make="Zentorno", model="Turbo", year=2020, mileage_km=30000, transmission="automatic")
→ {"estimated_price":46476.19,"min_price":27460.50,"max_price":78229.61,"currency":"USD", ...}
```

Devuelve un precio "normal" para un auto que no existe. Está documentado en los README.

## 4. Qué cambió respecto al plan y por qué

| # | Cambio | Por qué |
|---|---|---|
| D1 | **`GEMINI_MODEL_ID=gemini-3.5-flash-lite`** en lugar de `gemini-3.8-flash` (A3.8) | `gemini-3.8-flash` respondió 503 "high demand" o *timeout* en todas las pruebas del día: 3 durante la verificación y 1 con `ask.py`, que dio 503 después de 180 s. `gemini-3.5-flash-lite` es la alternativa que ya nombraban el plan (verificación de modelos) y la duda 4 aceptada en la decisión. Es Stable, gratuita y con function calling, y respondió 6/6. Es solo configuración: volver a 3.8 es cambiar `GEMINI_MODEL_ID`. **Pido ratificarlo en `06-veredicto.md`.** |
| D2 | **Gemini 3.5 Flash-Lite ignora la temperatura** | `langchain-google-genai` avisa: "Model 'gemini-3.5-flash-lite' uses fixed sampling defaults; the sampling parameter(s) temperature will be ignored." El código manda `temperature=0` igual. No lo resuelvo; lo anoto porque la fase 4 compara proveedores "con la misma temperatura (0)" (riesgo 2). |
| D3 | **El prompt cambió después de la primera corrida en vivo** (commit `cb254e6`) | Se agregaron dos reglas: "nunca conviertas a otra moneda ni menciones tipos de cambio" y "si ya tienes los datos obligatorios, llama a las tools; el combustible y el kilometraje de la comparación son opcionales". La primera la exige la spec ("no conviertas los precios a pesos") y Nemotron la violó en la #1. La segunda apuntaba a la #3. Resultado: la conversión desapareció; la #3 y la #4 de Nemotron **siguen fallando** y no hice más ajustes. Las dos rondas están en la sección 3. |
| D4 | **Telemetría de `ChatNVIDIA` apagada** (`usage_telemetry_enabled=False`) | `langchain-nvidia-ai-endpoints` 1.5 envía telemetría de uso a NVIDIA por defecto (lo vi en un `ResourceWarning` de su módulo `_telemetry`). El proyecto no necesita mandar datos extra a terceros. Es una constante con nombre, sin variable de configuración. |
| D5 | **`SimilarListingsResult.listings` es `list[CarListing]`** | El plan describía una lista con "marca, modelo, año, km, transmisión, combustible, precio, moneda y fuente", y eso es `CarListing`. Reutilizarlo evita un tercer modelo con los mismos campos (DRY). El costo es que el JSON incluye `version`, `city` y `cosmetic_condition` en `null`. |
| D6 | **`PriceEstimateResult` hereda de `PriceEstimate`** y solo agrega `data_note` | Mismo motivo (DRY): las reglas del rango (`min ≤ estimado ≤ max`) se validan en un solo lugar. `tools` puede importar `pricing.base` porque es el puerto. |
| D7 | `ToolCallingResult` no guarda el historial de mensajes | Lo agregué y luego lo quité (commit `57f6db4`): nadie lo usaba, porque las pruebas leen el historial desde el modelo falso (YAGNI). |
| D8 | Commits distintos de los previstos | Se agregaron `test: add shared fakes...`, `fix(agent): ...prompt` (D3), `chore: ...env.example` y `refactor(agent): ...` (D7). El resto sigue el orden del plan. |
| D9 | `required_setting` en `providers/factory.py` | Los dos adaptadores necesitan "dame este valor o falla nombrando la variable". Un helper de 5 líneas evita repetir el mismo `if ... raise` cuatro veces. |

**Instrucciones de `03-decision.md` y su anexo:** las 18 de la sección 4 y las 10 del anexo están aplicadas, con D1 como única desviación de una instrucción (A3.8). Los contratos son los de la instrucción 4, con `providers.nvidia_nim` (A3.7).

## 5. Resultado de las pruebas

```
> uv run pytest -q
179 passed in 8.91s

> uv run ruff check .
All checks passed!

> uv run ruff format --check .
41 files already formatted

> uv run lint-imports
schema and config import nothing from the project KEPT
schema and config are independent of each other KEPT
adapters (data, pricing, providers) are independent of each other KEPT
adapters do not import the layers above them KEPT
tools depend only on ports, never on adapters or upper layers KEPT
agent does not import pricing, data, wiring or concrete providers KEPT
tool logic and models do not depend on LangChain (reused by MCP later) KEPT
sklearn and joblib are imported directly only by the baseline adapter KEPT
datasets (Hugging Face) is imported directly only by the data mapping module KEPT
langchain_nvidia_ai_endpoints is imported directly only by the NVIDIA NIM adapter KEPT
langchain_google_genai is imported directly only by the Gemini adapter KEPT
Contracts: 11 kept, 0 broken.
```

**Pruebas nuevas (61):** `test_config.py` +7, y la prueba de valores por defecto ahora también cubre las 9 variables nuevas (proveedor desde el entorno, proveedor desconocido, llaves fuera del `repr`, variables vacías = no definidas, 3 números fuera de rango); `test_data_storage.py` +4; `test_providers.py` 9 (argumentos de cada SDK, 4 variables faltantes, variables vacías, proveedor desconocido y que pedir Gemini no carga el SDK de NVIDIA, en un subproceso); `test_tools_pricing.py` 8; `test_tools_listings.py` 11; `test_tools_langchain.py` 8; `test_agent_tool_calling.py` 9; `test_wiring.py` +5.

**Cada contrato nuevo o ampliado falla si se rompe** (import temporal, `uv run lint-imports` y revertir con `git checkout`, sin commit):

| Import temporal | Archivo | Contrato `BROKEN` |
|---|---|---|
| `import autoprice_copilot.providers.factory` | `config.py` | schema and config import nothing from the project |
| `import autoprice_copilot.data.storage` | `providers/factory.py` | adapters (data, pricing, providers) are independent of each other |
| `import autoprice_copilot.tools.models` | `pricing/radar.py` | adapters do not import the layers above them |
| `import autoprice_copilot.providers.factory` | `tools/listings.py` | tools depend only on ports... **y** tool logic and models do not depend on LangChain (porque `providers.factory` importa `langchain_core`) |
| `import autoprice_copilot.wiring` | `agent/tool_calling.py` | agent does not import pricing, data, wiring or concrete providers |
| `import langchain_core` | `tools/models.py` | tool logic and models do not depend on LangChain |
| `import sklearn` | `tools/listings.py` | sklearn and joblib are imported directly only by the baseline adapter |
| `import datasets` | `agent/prompts.py` | datasets (Hugging Face) is imported directly only by the data mapping module |
| `import langchain_nvidia_ai_endpoints` | `providers/gemini.py` | langchain_nvidia_ai_endpoints is imported directly only by the NVIDIA NIM adapter |
| `import langchain_google_genai` | `wiring.py` | langchain_google_genai is imported directly only by the Gemini adapter |

Cada caso dio `Contracts: 10 kept, 1 broken`, salvo el cuarto (`9 kept, 2 broken`). Al final, `git status` limpio y `11 kept, 0 broken`.

**Mediciones (riesgo 7):** `load_all_listings` carga 54,273 anuncios en ~3.5 s con `tracemalloc` activo (1.4–2.2 s sin él, según `ask.py`) y ocupa ~101 MB. Una búsqueda tarda 30–40 ms.

## 6. Cómo correrlo (Windows / PowerShell)

```powershell
cd <ruta-al-repo>
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports

# Datos y baseline (una vez; necesita internet, no llaves)
uv run python scripts/download_data.py
uv run python scripts/train_price_model.py

# Prueba en vivo (necesita .env con NVIDIA_API_KEY y GOOGLE_API_KEY, guardado como UTF-8 sin BOM)
uv run --env-file .env python scripts/ask.py --provider nvidia_nim
uv run --env-file .env python scripts/ask.py --provider gemini --pause 5
uv run --env-file .env python scripts/ask.py --provider gemini "¿Cuánto vale un Honda Civic 2019 manual con 50,000 km?"
```

Si el `.env` del usuario todavía dice `GEMINI_MODEL_ID=gemini-3.8-flash`, hay que cambiarlo a `gemini-3.5-flash-lite` (o probar 3.8 otra vez cuando baje la demanda).

## 7. Riesgos y dudas para el coordinador

1. **Ratificar D1** (`gemini-3.5-flash-lite` en lugar de `gemini-3.8-flash`). Es la alternativa prevista, pero A3.8 pedía 3.8 de forma explícita.
2. **Nemotron sin razonamiento falla 2 de 6** (no llama tools cuando cree que faltan datos). Con razonamiento las acierta, pero tarda hasta 23 s. Opciones: (a) dejarlo así y que la fase 4 lo mida con las evals (recomendado: es justo lo que debe comparar la evaluación entre proveedores); (b) activar el razonamiento en el adaptador; (c) hacerlo configurable, lo que el Anexo A deja fuera de alcance.
3. **D2: Flash-Lite ignora la temperatura.** Afecta la regla de la fase 4 de "misma temperatura (0)". No lo resuelvo aquí.
4. **Gemini inventó un argumento** (`make: "Pegassi"` en la #4). Esta vez no tuvo efecto (0 resultados y respuesta correcta), pero es un "invento" en los argumentos que hoy ninguna prueba automática detecta. Lo propongo como caso para `evals/` en la fase 4.
5. **Datos repetidos en el dataset:** en la búsqueda del Civic aparecen anuncios idénticos (mismo modelo, 9,696 km y 27,500 USD). Es coherente con la hipótesis de datos sintéticos de `docs/DATOS.md`. No lo toco (fuera de alcance).
6. **Rango del baseline muy amplio** (17.8k–50.7k USD para el Camry). Es el rango del 80 % de los errores medidos en la fase 1, así que es honesto. Los dos LLM lo repiten tal cual.

---

## Correcciones (ronda 2)

Apliqué solo las instrucciones de `06-veredicto.md` (ronda 1). No repetí la prueba en vivo porque el coordinador indicó que no hacía falta (instrucción 5).

### Qué cambió

| Instrucción | Cambio | Archivo |
|---|---|---|
| 1 (R1) | Si la marca o el modelo no tienen ni una letra ni un número (`"---"`, `"?"`), `search_similar_listings` devuelve de inmediato `total_matches=0`, sin mediana ni anuncios. Antes, `set() <= cualquier_conjunto` hacía que coincidieran con todo. | `src/autoprice_copilot/tools/listings.py` |
| 2 (R3 y C1) | Si la respuesta no trae `tool_calls` pero trae `invalid_tool_calls` (JSON roto), o si su texto está vacío, el ciclo escribe un `logger.warning` con el motivo y devuelve `completed=False` con `INCOMPLETE_ANSWER`. Ese texto ahora es genérico: "No pude completar la respuesta. Intenta de nuevo o reformula la pregunta." Los tres casos de salida incompleta usan un helper, `_incomplete`. No se le devuelve al LLM un error para que reintente: eso queda para la fase 4. | `src/autoprice_copilot/agent/tool_calling.py` |
| 3 (R2) | `test_answer_text_ignores_non_text_content_blocks` ahora pone un bloque `thinking` antes del bloque de texto. | `tests/test_agent_tool_calling.py` |
| 4 (O1) | La fixture `fake_sdks` borra `NVIDIA_BASE_URL` del entorno. | `tests/test_providers.py` |
| — | El fragmento del ciclo y la explicación de la búsqueda se actualizaron para que coincidan con el código nuevo. | `docs/explicaciones/fase-2.md` |
| 6 | `05-revision-codigo-antigravity.md` y `06-veredicto.md` entran al PR tal cual. | `docs/flujo/fase-2/` |
| 7 | La descripción del PR agrega `02`, `05` y `06` y un resumen de la ronda 2. | PR #2 |

### Pruebas nuevas

- `test_input_without_letters_or_digits_matches_nothing`, con dos casos: `make="Toyota", model="---"` y `make="?", model="?"`. En los dos, `total_matches == 0`.
- `test_invalid_tool_call_arguments_end_the_loop_as_incomplete`: `completed is False`, la respuesta es `INCOMPLETE_ANSWER` y el modelo se llamó **1** vez.
- `test_empty_answer_without_tool_calls_is_incomplete`: con `content=""` y sin tools, `completed is False`.
- `test_loop_stops_after_max_tool_rounds` sigue pasando (4 llamadas al modelo).

Comprobé que las 4 pruebas nuevas **fallan con el código de la ronda 1** y pasan con el de esta ronda. Para eso revertí temporalmente `src/`, las corrí (`4 failed, 20 passed`) y restauré los cambios.

### Resultado

```text
> uv run pytest -q
183 passed in 5.32s

> uv run ruff check .
All checks passed!

> uv run ruff format --check .
41 files already formatted

> uv run lint-imports
Analyzed 45 files, 85 dependencies.
Contracts: 11 kept, 0 broken.
```

Pasamos de 179 a 183 pruebas: 2 casos de búsqueda y 2 del ciclo.
