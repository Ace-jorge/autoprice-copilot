# Fase 2 — Revisión del plan (Antigravity)

> Revisor: Antigravity.
> Plan revisado: `docs/flujo/fase-2/01-plan.md`.
> Referencias: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/DATOS.md`, `docs/flujo/fase-1/06-veredicto.md` y el estado actual del repositorio (`pyproject.toml`, `.env.example`, `src/autoprice_copilot/schema.py`, `src/autoprice_copilot/config.py`, `src/autoprice_copilot/wiring.py`, `src/autoprice_copilot/pricing/base.py`, `src/autoprice_copilot/data/storage.py`).

## Resumen general

El plan está bien enfocado en la fase 2, respeta el alcance (sin adelantar LangGraph, RAG ni proveedores de la fase 6) y justifica con criterio KISS/YAGNI las decisiones clave (sin `ListingsRepository` prematuro, lógica pura de tools separada de LangChain para reutilizarla en MCP, IDs de modelos fuera del código y pruebas sin red ni llaves). También es acertado detenerse a declarar la falta de confirmación de DeepSeek en NVIDIA antes de escribir el adaptador.

Hay **cuatro bloqueantes**: dos huecos concretos en los contratos de `import-linter` respecto a `docs/PROYECTO.md`, un bug clásico de `pydantic-settings` con variables vacías (como vienen en `.env.example`), el manejo de `AIMessage.content` en formato de bloques de Gemini 3.x / `langchain-google-genai` 4.x, y el cierre operativo del bloqueo de DeepSeek/`.env` en `03-decision.md`. Además se incluyen recomendaciones puntuales para evitar fallos en bordes de las tools y la prueba en vivo.

---

## Bloqueantes

### B1. Los contratos de `import-linter` dejan dos huecos frente a la tabla obligatoria de `docs/PROYECTO.md`
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 11 (líneas 159–168), frente a `docs/PROYECTO.md` (líneas 166 y 168) y `pyproject.toml` (líneas 70–73).
- **Qué está mal:**
  1. La fila de línea 162 prohíbe a `providers` importar `tools`, `agent` y `wiring`, pero no extiende esa prohibición a `data` y `pricing` (en el `pyproject.toml` actual, líneas 70–73, `data` y `pricing` solo tienen prohibido `wiring`). Según `docs/PROYECTO.md` (línea 166), ningún módulo de `data/`, `pricing/` o `providers/` puede importar capas superiores.
  2. La fila de línea 164 solo prohíbe a `agent` importar "adaptadores de `pricing`", lo que permitiría que `agent` importe `pricing.base`. Según `docs/PROYECTO.md` (línea 168), `agent/` solo puede importar `tools/`, `providers/`, `schema` y `config` (nada de `pricing/`).
- **Por qué importa:** Una violación de las reglas de dependencia de `docs/PROYECTO.md` es bloqueante, y `import-linter` en CI debe garantizar automáticamente la tabla completa sin zonas sin cubrir.
- **Qué propongo:**
  1. Reemplazar el contrato `"adapters do not import the composition root"` en `pyproject.toml` por uno único para todos los adaptadores: `source_modules = ["autoprice_copilot.data", "autoprice_copilot.pricing", "autoprice_copilot.providers"]` y `forbidden_modules = ["autoprice_copilot.tools", "autoprice_copilot.agent", "autoprice_copilot.wiring"]`.
  2. En el contrato de `agent`, prohibir `"autoprice_copilot.pricing"` completo (junto con `wiring` y `data`), y prohibir también `providers.nvidia_deepseek` y `providers.gemini` para que `agent` solo pase por el puerto `providers.factory`.
  3. Dejar explícita la lista completa de `source_modules` en los contratos de `langchain_nvidia_ai_endpoints` y `langchain_google_genai` (incluyendo `providers.factory` y el otro adaptador de `providers/`, igual que hace hoy el contrato de `sklearn` con `pricing.base` y `pricing.radar`).

### B2. Variables de entorno vacías (`NVIDIA_API_KEY=`, `NVIDIA_MODEL_ID=`) burlan la comprobación `is None` en `config.py` y `providers/factory.py`
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 1 (línea 89), decisión 12 (líneas 179–180) y `.env.example` (líneas 2–7).
- **Qué está mal:** `.env.example` define `NVIDIA_API_KEY=`, `GOOGLE_API_KEY=`, `NVIDIA_MODEL_ID=` y `GEMINI_MODEL_ID=` como cadenas vacías. En `pydantic-settings`, una variable presente con valor `""` se parsea como `SecretStr("")` o `""` — **no** como `None` (y además `bool(SecretStr(""))` evalúa a `True`). Si `Settings` no normaliza cadenas vacías o de solo espacios a `None`, el flujo más común (copiar `.env.example` a `.env` y llenar solo un proveedor) hará que `get_chat_model` pase una llave o ID vacío al SDK en vez de lanzar `ProviderNotConfiguredError`.
- **Por qué importa:** Rompe el contrato de errores explícitos de la decisión 1 en el escenario real más probable y produce errores confusos del proveedor en lugar de indicar qué variable falta.
- **Qué propongo:** Agregar en `Settings` (`src/autoprice_copilot/config.py`) un `@field_validator(..., mode="before")` (como `_blank_to_none` en `src/autoprice_copilot/schema.py`, líneas 42–48) que convierta `""` o solo espacios en `None` para `nvidia_api_key`, `google_api_key`, `nvidia_model_id` y `gemini_model_id` (y valide que `nvidia_base_url` no esté vacío). Cubrir el caso de variable vacía (`""` y `"   "`) en `tests/test_config.py` y `tests/test_providers.py`.

### B3. `agent/tool_calling.py` no contempla `AIMessage.content` como lista de bloques en Gemini 3.x / `langchain-google-genai` 4.x
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 3 (líneas 99–101), decisión 9 (líneas 141–148) y `tests/test_agent_tool_calling.py` (líneas 249–257).
- **Qué está mal:** El plan no define cómo se extrae el texto final (`ToolCallingResult.answer`) desde `AIMessage.content`. Con `langchain-google-genai` 4.x y modelos Gemini 3.x (en particular cuando el modelo incluye *thought signatures* o bloques estructurados), `AIMessage.content` suele llegar como `list[str | dict]` (por ejemplo `[{"type": "text", "text": "..."}]`) en lugar de un `str` plano.
- **Por qué importa:** Al correr `scripts/ask.py` contra Gemini en vivo, asignar `response.content` directo a un `answer: str` fallará con `ValidationError` (o imprimirá una lista de diccionarios en bruto como respuesta al usuario).
- **Qué propongo:** Añadir en `agent/tool_calling.py` una función auxiliar pequeña (o usar `AIMessage.text` de `langchain-core` 1.x verificando que ignore bloques no textuales) que convierta tanto `str` como `list[str | dict]` a un `str` limpio, manteniendo el `AIMessage` original intacto en el historial de mensajes (decisión 3). Agregar en `tests/test_agent_tool_calling.py` un caso donde `FakeToolCallingModel` responda con `content=[{"type": "text", "text": "..."}]`.

### B4. Cierre operativo del bloqueo de DeepSeek en NVIDIA, el `.env` con BOM y el plan B de `ChatNVIDIA` (Riesgos 1–3)
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, "Verificación de modelos" (líneas 38–44) y "Riesgos y dudas" 1–3 (líneas 278–282).
- **Qué está mal:** La fase 2 no puede implementarse completa mientras no esté confirmado un modelo `deepseek-ai/*` gratuito con tool calling en NVIDIA y mientras `.env` local siga con BOM UTF-8 y llaves de ejemplo. Además, el plan propone detenerse si `ChatNVIDIA` rechaza un modelo nuevo por su catálogo interno (Riesgo 3), aunque `docs/PROYECTO.md` (línea 19) ya autoriza `ChatOpenAI` con `base_url`.
- **Por qué importa:** Sin criterios claros en `03-decision.md` y sin que el usuario corrija `.env` antes de implementar, la fase se traba al inicio o abre una ronda extra evitable.
- **Qué propongo:** Que `03-decision.md` apruebe explícitamente:
  1. Las opciones **(a)** y **(b)** de la duda 1: como prerequisito antes de `/fase-implementa 2`, el usuario guarda `.env` como UTF-8 sin BOM con `NVIDIA_API_KEY` y `GOOGLE_API_KEY` reales; el desarrollador ejecuta primero la verificación con llave y, si ningún `deepseek-ai/*` (no "Speciale") soporta tool calling gratis, se detiene y lo reporta sin cambiar la spec.
  2. Como plan B pre-autorizado para el Riesgo 3: si un modelo DeepSeek sí funciona con tool calling en `https://integrate.api.nvidia.com/v1` pero `ChatNVIDIA` falla por su catálogo interno, permitir usar `ChatOpenAI(base_url=...)` dentro de `providers/nvidia_deepseek.py` (confinando `langchain_openai` a ese adaptador con su contrato de `import-linter`, tal como permite `docs/PROYECTO.md` línea 19) sin tener que reiniciar el flujo.

---

## Recomendados

### R1. Hacer opcional `SimilarListingsResult.currency` y evitar medianas con monedas mezcladas
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 6 (línea 119) y `tests/test_tools_listings.py` (línea 241).
- **Qué está mal:** Para el caso sin coincidencias (`total_matches=0`), el plan especifica `median_price=None`, pero no aclara el valor de `currency`. Si `currency` no acepta `None`, obligaría a fijar `"USD"` en `tools/listings.py` o fallaría la validación. Además, como cada `CarListing` tiene su propia moneda (`USD` o `MXN`), si coincidieran anuncios de monedas distintas, calcular una mediana sobre ambos produciría un número sin sentido.
- **Por qué importa:** Mantiene `tools/listings.py` independiente de la moneda del dataset actual y evita cálculos silenciosamente erróneos en escenarios multi-fuente o de pruebas.
- **Qué propongo:** Definir `currency: Currency | None = None` y `median_price: float | None = None` en `SimilarListingsResult`. Calcular ambos solo cuando hay coincidencias y todas tienen la misma moneda (si hay más de una moneda, dejar `median_price=None` y `currency=None`), y cubrir ambos casos en `tests/test_tools_listings.py`.

### R2. Condicionar `PriceEstimateResult.data_note` a la moneda del estimado (SOLID O/L)
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 6 (línea 118), frente a `docs/PROYECTO.md` (líneas 74–76 y 190–191).
- **Qué está mal:** `estimate_price` devolvería siempre la constante fija `"Estimates come from US listings in USD, used as a proxy for the Mexican market."`, sin importar la moneda que devuelva `PriceModel.estimate(...)`.
- **Por qué importa:** Si mañana se conecta `AutoPriceRadarModel` con datos mexicanos en `MXN` (o un fake en `MXN` en pruebas), `tools/pricing.py` devolvería una nota falsa contradiciendo el propio campo `currency="MXN"`, lo que obligaría a modificar `tools/` al cambiar de modelo (tensión con SOLID O y L).
- **Qué propongo:** Tipar `data_note: str | None = None` en `PriceEstimateResult` y asignar la nota de proxy EE.UU./USD solo cuando `estimate.currency == "USD"`. Verificar con una prueba en `tests/test_tools_pricing.py` que un `FakePriceModel` en `MXN` devuelve `data_note=None`.

### R3. Precisar coincidencia por tokens completos en `search_similar_listings` y validar los campos de `SimilarListingsInput`
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 5 (línea 112), decisión 7 (línea 128) y `tests/test_tools_listings.py` (línea 237).
- **Qué está mal:**
  1. "Todas las palabras del modelo pedido aparecen en el modelo del anuncio" no distingue entre tokens completos y subcadenas (`w in listing_model`); con subcadenas, `"RS"` coincidiría con `"Versa"` y `"3"` con `"350Z"`. Tampoco define cómo trata guiones en modelos reales como `"F-150"` (pregunta en vivo #3) o `"CR-V"`.
  2. Como `search_similar_listings` no construye `CarFeatures`, si `SimilarListingsInput` no valida `NonEmptyStr` en `make`/`model`, rango de `year` (`MIN_YEAR..max_year`), `mileage_km >= 0` y `Transmission | None`, entradas inválidas (`year=1850`, `mileage_km=-500`, `make=""`) devolverían silenciosamente `total_matches=0` en lugar de `ToolError("invalid_input")`.
- **Por qué importa:** Evita falsos positivos en búsquedas reales y asegura un contrato de validación consistente entre las dos tools.
- **Qué propongo:** Tokenizar con `re.findall(r"[a-z0-9]+", text.lower())` y exigir `set(query_tokens) <= set(listing_tokens)`, probando un caso anti-subcadena (`"RS"` no encuentra `"Versa"`) y uno con guion (`"F-150"` / `"F 150"`). Reutilizar en `SimilarListingsInput` los tipos/rangos de `schema.py` (`NonEmptyStr`, rango de `year`, `mileage_km >= 0`, `Transmission | None`) y probar entrada inválida en `tests/test_tools_langchain.py`.

### R4. Ajustar la pregunta en vivo #4 (`Zentorno`) para probar "sin resultados / no inventar" sin ambigüedad
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, plan de pruebas (línea 271) y decisión 10 (línea 153).
- **Qué está mal:** La pregunta `"¿Cuánto vale un auto marca Zentorno 2020?"` omite `model`, `mileage_km` y `transmission`. Según el prompt de la decisión 10, el comportamiento correcto del LLM sería pedir los datos faltantes, no invocar una tool. Además, si llama a `estimate_price` con una marca inexistente, `BaselinePriceModel` devuelve una estimación numérica normal sin ninguna señal de baja confianza (solo codifica `make` como `NaN`), por lo que el LLM no puede saber que es "poco confiable" salvo que consulte `search_similar_listings`.
- **Por qué importa:** Tal como está escrita, la pregunta mezcla dos comportamientos distintos (pedir datos faltantes vs. manejar un auto inexistente) y espera una señal de confianza que `BaselinePriceModel` no produce.
- **Qué propongo:** Redactar la pregunta #4 con marca y modelo ficticios orientada a similares (por ejemplo `"Muéstrame autos parecidos a un Zentorno Turbo 2020"`) para ejercitar de verdad `search_similar_listings` con `total_matches=0` y verificar que el LLM no inventa precios; si se desea probar también la petición de datos faltantes, hacerlo en una pregunta aparte.

### R5. Capturar `PriceModelNotAvailableError` en `estimate_price` y cubrir Parquet vacío o corrupto en `load_all_listings`
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 6 (línea 122), decisión 8 (líneas 136–139) y `src/autoprice_copilot/pricing/base.py` (línea 10).
- **Qué está mal:**
  1. `estimate_price` solo convierte `NotImplementedError` en `ToolError("price_model_unavailable")`, ignorando `PriceModelNotAvailableError` (que ya forma parte del puerto `pricing/base.py`).
  2. `load_all_listings` solo menciona carpeta inexistente o sin archivos `*.parquet`, sin especificar qué ocurre si un Parquet está corrupto o si los archivos existen pero tienen 0 filas.
- **Por qué importa:** Evita que un error previsto del puerto o un archivo de datos dañado escape sin envolver en la excepción del dominio.
- **Qué propongo:** Capturar `(NotImplementedError, PriceModelNotAvailableError)` en `estimate_price`, y en `load_all_listings` lanzar `ListingsNotAvailableError` también si la lectura Parquet falla o si el total de anuncios cargados es 0, con una prueba unitaria para cada caso.

### R6. Precisar la cuenta de `MAX_TOOL_ROUNDS` e incluir `tools/models.py` en el contrato sin `langchain_core`
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 9 (línea 146) y decisión 11 (línea 170).
- **Qué está mal:**
  1. No queda claro si `MAX_TOOL_ROUNDS = 3` limita llamadas al LLM (lo que solo permitiría 2 rondas de tools antes de la respuesta final) o rondas de ejecución de tools.
  2. El contrato de línea 170 verifica que `tools/pricing.py` y `tools/listings.py` no importen `langchain_core`, pero omite `tools/models.py`, que también usará el servidor MCP en la fase 5 sin LangChain.
- **Por qué importa:** Evita ambigüedad / off-by-one en `answer_with_tools` y asegura que los modelos de entrada y salida de las tools permanezcan desacoplados de LangChain.
- **Qué propongo:** Documentar que `MAX_TOOL_ROUNDS` es el máximo de rondas de ejecución de tools (hasta `MAX_TOOL_ROUNDS` ejecuciones + 1 llamada final del LLM para responder; si en esa última sigue pidiendo tools, se corta sin ejecutarlas con `completed=False`). Incluir `autoprice_copilot.tools.models` junto a `tools.pricing` y `tools.listings` en el contrato que prohíbe `langchain_core`.

---

## Opcionales

### O1. Orientar `fuel_type` en inglés y minúsculas en `EstimatePriceInput`
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, decisión 5 (línea 111) y `docs/DATOS.md` (líneas 136–146).
- **Qué se puede mejorar:** `OrdinalEncoder` en `BaselinePriceModel` es sensible a mayúsculas e idioma (`gasoline`, `hybrid`, `diesel`, `e85 flex fuel`, `plug-in hybrid`). Si el usuario pregunta en español y el LLM envía `"gasolina"` o `"Gasoline"`, el modelo lo tratará como dato faltante.
- **Qué propongo:** Mencionar en el `Field(description=...)` de `EstimatePriceInput.fuel_type` los valores esperados en inglés en minúsculas y normalizar con `.lower()` antes de construir `CarFeatures`.

### O2. Copiar mensajes en `FakeToolCallingModel` y comprobar las firmas reales de los SDKs
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, plan de pruebas (líneas 205–206 y 220–222).
- **Qué se puede mejorar:** Si `answer_with_tools` muta la lista `messages` entre rondas, `FakeToolCallingModel` debe guardar `list(messages)` en cada invocación para que las aserciones por ronda no lean la misma lista mutada. Además, como `tests/test_providers.py` reemplaza `ChatNVIDIA` y `ChatGoogleGenerativeAI` con fakes, conviene verificar (por ejemplo al probar en vivo o con `inspect.signature`) que los nombres de parámetros (`api_key`, `google_api_key`, `base_url`) coinciden exactamente con las versiones instaladas de ambos paquetes.

### O3. Limpiar las nuevas variables de entorno en `tests/test_config.py`
- **Referencia:** `docs/flujo/fase-2/01-plan.md`, plan de pruebas (líneas 210–214).
- **Qué se puede mejorar:** Igual que en la fase 1, la prueba de valores por defecto de `Settings` debe limpiar con `monkeypatch.delenv(..., raising=False)` las 9 variables nuevas (`DEFAULT_PROVIDER`, `NVIDIA_API_KEY`, `GOOGLE_API_KEY`, `NVIDIA_MODEL_ID`, `GEMINI_MODEL_ID`, `NVIDIA_BASE_URL`, `LLM_TEMPERATURE`, `SIMILAR_LISTINGS_LIMIT`, `SIMILAR_LISTINGS_YEAR_WINDOW`) para que `pytest` no falle si el desarrollador tiene alguna exportada en su shell.
