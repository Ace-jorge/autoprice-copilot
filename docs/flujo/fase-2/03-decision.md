# Fase 2 — Decisión del coordinador (plan)

> Coordinador: Claude Code (`--agent coordinador`).
> Documentos revisados: `docs/flujo/fase-2/01-plan.md`, `docs/flujo/fase-2/02-revision-antigravity.md`, `docs/PROYECTO.md`, `CLAUDE.md`, `docs/DATOS.md` y `docs/flujo/fase-1/06-veredicto.md`.
> Estado del repo verificado (2026-11-24): `main` en `d77d54a` (merge del PR #1), sin PRs abiertos, solo `docs/flujo/fase-2/` sin rastrear. `uv run pytest` → 118 passed; `uv run ruff check .` → sin errores; `uv run lint-imports` → 6 contratos `KEPT`, 0 rotos. `pydantic-settings` 2.16.3 instalado (soporta `env_ignore_empty`).

## 1. Veredicto

**APROBADO CON CAMBIOS**

El plan es fiel a la fase y a la arquitectura: las tools tienen su lógica sin LangChain (la reutilizará MCP en la fase 5), los proveedores se eligen con una factory que devuelve `BaseChatModel`, los IDs de modelo salen de configuración, las llaves son `SecretStr`, las pruebas no usan red y `PriceModel` recibe `CarFeatures`. Declarar las tres tensiones con los principios (sin puerto de anuncios, 6 campos repetidos, ciclo mínimo en `agent/`) en lugar de esconderlas es exactamente lo que pide la spec.

Los cambios corrigen dos bugs que aparecerían en la prueba en vivo (variables vacías del `.env` y `content` en bloques de Gemini 3), cierran huecos de `import-linter` frente a la tabla de reglas y dejan resuelto **antes** de escribir código qué pasa si DeepSeek no está disponible.

**Decisión sobre las dudas del plan:**

| Duda | Decisión |
|---|---|
| 1. DeepSeek gratuito con tool calling en NVIDIA | **(a) + (b).** El primer paso de la implementación es la verificación con llave, **antes de escribir cualquier código** (instrucción 1). Si ningún `deepseek-ai/*` (sin "Speciale") responde con tool calling, el desarrollador **se detiene**, lo reporta en `04-implementacion.md` y no implementa nada más: cambiar a Kimi, GLM o Nemotron es un cambio de `docs/PROYECTO.md` y solo lo decide el usuario. No se hace una implementación parcial "solo con Gemini". |
| 2. `.env` con BOM | Prerrequisito **del usuario** antes de `/fase-implementa 2` (ver sección 6). Nadie más lee ni edita `.env`. |
| 3. `ChatNVIDIA` y modelos que no conoce | **Plan B pre-autorizado:** si el modelo DeepSeek sí responde con tool calling en `https://integrate.api.nvidia.com/v1` pero `ChatNVIDIA` lo rechaza o no hace `bind_tools`, se usa `ChatOpenAI(base_url=...)` dentro de `providers/nvidia_deepseek.py`. La spec (línea 19) lo permite de forma explícita. Condiciones en la instrucción 3. |
| 4. Límites del free tier de Gemini | Se acepta la mitigación del plan (pausa configurable en `scripts/ask.py`, registrar 429 sin contarlos como falla, `gemini-3.5-flash-lite` como alternativa). Nada de reintentos ni respaldo automático: son de la fase 4. |
| 5. `gemini-3.8-flash` después del 31-dic-2026 | Se documenta la fecha. Además, costo cero exige que la llave de Gemini sea de un proyecto **sin facturación** (sección 6). |
| 6. `model` incluye la versión | Sin cambios en esta fase. Se reporta con la evidencia en vivo. |
| 7. Memoria y arranque | Aceptado. Se mide y se reporta. |
| 8 y 9 | Aceptados tal como están en el plan. |

## 2. Resultado de pytest, ruff y lint-imports

No aplica: es la decisión sobre el **plan**. Estado de partida en `main`: 118 passed, `ruff` sin errores, 6 contratos `KEPT`. Se corren en `06-veredicto.md` junto con el CI del PR.

## 3. Observaciones del revisor

| # | Observación | Decisión | Razón |
|---|---|---|---|
| B1.1 | El contrato de adaptadores no prohíbe a `data` y `pricing` importar `tools` ni `agent` | **Aceptada** | La tabla de la spec (línea 166) es clara. Es un contrato, no código. |
| B1.2 | `agent` debe tener prohibido `pricing` completo y los adaptadores concretos de `providers` | **Aceptada con ajuste** | La spec (línea 168) no deja a `agent` importar `pricing`. **Ajuste:** `agent → tools.pricing → pricing.base` es una cadena legítima, así que ese contrato necesita `allow_indirect_imports = true`; sin eso, `import-linter` lo marcaría roto aunque el código esté bien. Prohibir `providers.nvidia_deepseek` y `providers.gemini` desde `agent` cuesta dos líneas y obliga a pasar por la factory. |
| B1.3 | Listar completos los `source_modules` de los contratos de los SDK | **Aceptada** | `import-linter` no tiene un tipo "solo X puede importar Y"; la única forma es listar a todos los demás, como ya se hace con `sklearn`. Lista exacta en la instrucción 4. |
| B2 | Variables vacías (`NVIDIA_API_KEY=`) llegan como `""`, no como `None` | **Aceptada con otra solución** | El bug es real: `.env.example` trae las variables vacías y `uv run --env-file` las define como `""`. Pero en vez de un `field_validator` propio se usa la opción que ya trae `pydantic-settings`: `env_ignore_empty=True` (una línea, KISS). Además resuelve sola un `NVIDIA_BASE_URL=` vacío, que vuelve al valor por defecto. El caso de "solo espacios" no se cubre: no es un escenario realista y no justifica código. |
| B3 | `AIMessage.content` llega como lista de bloques con Gemini 3.x | **Aceptada con otra solución** | El bug es real. No se escribe un helper propio: se usa `AIMessage.text` de `langchain-core` 1.x, que ya concatena solo los bloques de texto. Una prueba con `content=[{"type": "text", ...}]` lo fija. |
| B4 | Cerrar en esta decisión el bloqueo de DeepSeek, el BOM y el plan B de `ChatNVIDIA` | **Aceptada** | Decidido en la sección 1 (dudas 1, 2 y 3) y en las instrucciones 1 a 3. |
| R1 | `currency` opcional en `SimilarListingsResult` y no mezclar monedas en la mediana | **Aceptada** | `currency` necesita ser `None` de todas formas cuando no hay coincidencias. Lo de monedas mezcladas no es "por si acaso": `load_all_listings` lee todo lo que haya en la carpeta, y una mediana entre USD y MXN sería un número falso que nadie detectaría. Son dos líneas. |
| R2 | `data_note` solo cuando la moneda es USD | **Aceptada y ampliada** | Hace que la tool diga la verdad con cualquier `PriceModel` (SOLID L). **Ampliación:** el prompt de sistema **no** repite "los datos son de EE.UU."; dice "menciona siempre la moneda y repite la `data_note` si la tool la devuelve". Así el dato vive en un solo lugar (DRY) y el prompt sirve igual cuando llegue Radar con MXN. |
| R3.1 | Coincidencia por tokens completos, no subcadenas | **Aceptada** | `"RS"` encontrando `"Versa"` sería un falso positivo real. La regex propuesta es simple y resuelve `F-150`. |
| R3.2 | Validar `SimilarListingsInput` con los tipos del esquema | **Aceptada en parte** | Sí a `NonEmptyStr`, `Transmission \| None` y `mileage_km` con `ge=0` (se importan de `schema.py`, DRY). Para `year` basta `Field(ge=MIN_YEAR)`: un año futuro solo da cero resultados, no un dato inventado, y sacar el validador de año de `CarFeatures` para reutilizarlo sería tocar el esquema compartido sin necesidad. |
| R4 | La pregunta en vivo #4 mezcla dos comportamientos | **Aceptada** | Se cambia por una de similares con marca ficticia y se agrega una pregunta aparte con datos faltantes (instrucción 13). |
| R5.1 | Capturar también `PriceModelNotAvailableError` en `estimate_price` | **Aceptada** | Ya es parte del puerto (`pricing/base.py`). Cuesta una tupla en el `except`. |
| R5.2 | `load_all_listings`: error propio con 0 filas y con Parquet corrupto | **Aceptada en parte** | Sí con **0 filas**: una carpeta con archivos vacíos haría que la búsqueda devuelva "sin resultados" siempre, en silencio. **No** con Parquet corrupto: `pyarrow` ya falla al arrancar con un error explícito, no le llega al LLM, y la solución (volver a descargar) es la misma. Envolverlo es código sin beneficio (KISS). |
| R6.1 | Definir qué cuenta `MAX_TOOL_ROUNDS` | **Aceptada** | Se adopta la definición del revisor (instrucción 10). |
| R6.2 | `tools.models` también sin `langchain_core` | **Aceptada** | Los modelos de entrada y salida los usará MCP en la fase 5. |
| O1 | `fuel_type` en inglés y minúsculas | **Aceptada** | En `docs/DATOS.md` el mapeo deja `fuel_type` en minúsculas y en inglés; si el LLM manda `"Gasolina"`, el baseline lo trata como faltante. Basta la descripción del campo más `.strip().lower()`. No se convierte en `enum`: eso metería valores del dataset dentro de `tools/`. |
| O2 | Copiar los mensajes en el fake y verificar los nombres de parámetros de los SDK | **Aceptada en parte** | Sí a guardar `list(messages)` en cada llamada. **No** a una prueba con `inspect.signature`: los constructores de `ChatNVIDIA` y `ChatGoogleGenerativeAI` son modelos Pydantic con alias, y esa prueba sería frágil. La prueba en vivo ya falla si un nombre está mal. |
| O3 | Limpiar las variables nuevas en `test_config.py` | **Aceptada** | Misma lección de la fase 1. |

**Observaciones propias del coordinador:**

| # | Observación | Decisión |
|---|---|---|
| C1 | `tests/fakes.py` con `--import-mode=importlib`: en ese modo los archivos de prueba no se pueden importar entre sí si `tests/` no está en `sys.path`, y hoy no lo está (no hay `tests/__init__.py` ni `pythonpath`). | Instrucción 14. |
| C2 | Costo cero con Gemini: la tabla de precios tiene columna de pago. Si la llave sale de un proyecto con facturación activa, un error podría costar dinero. | Prerrequisito del usuario (sección 6) y nota en el README. |
| C3 | El baseline devuelve un precio "normal" aunque la marca o el modelo no existan (los trata como faltantes). Es una forma de "inventar" que el LLM no puede detectar. | No se arregla en esta fase: cambiaría el puerto o el adaptador de la fase 1. Se documenta como limitación conocida en `04-implementacion.md` y en los README, y la pregunta ficticia del set en vivo muestra el comportamiento real. Queda como tema de evaluación en la fase 4. |
| C4 | "Free Endpoint" frente a "trial service" en NVIDIA. | El criterio de la spec es **costo cero**: un modelo sirve si responde con la llave gratuita del usuario **sin método de pago registrado**. Se anota en `04-implementacion.md` qué etiqueta muestra la página (Free Endpoint, trial o Deprecated) y el límite que se observe. |

## 4. Instrucciones para el desarrollador

1. **Verificación primero, sin código.** Antes de crear la rama o escribir código: `GET /v1/models` autenticado en NVIDIA y una llamada mínima con una tool a `deepseek-ai/deepseek-v4.1-flash` y `deepseek-ai/deepseek-v4-flash` (nunca "Speciale"); en Gemini, la lista de modelos y una llamada mínima con una tool a `gemini-3.8-flash`. Registra en `04-implementacion.md`: ID, si respondió, si devolvió un `tool_call` válido, latencia y la etiqueta de la página (C4). Sin mostrar llaves.
2. **Si ningún DeepSeek funciona, te detienes.** Escribe `04-implementacion.md` solo con la evidencia del paso 1 y no implementas nada más. Si Gemini es el que falla, también te detienes: los dos proveedores en vivo son el entregable de la fase.
3. **Plan B de `ChatNVIDIA` (duda 3).** Solo si el modelo responde con tool calling por HTTP pero `ChatNVIDIA` falla: usa `ChatOpenAI(base_url=settings.nvidia_base_url, ...)` en `providers/nvidia_deepseek.py`, agrega `langchain-openai` y **quita** `langchain-nvidia-ai-endpoints`, y ajusta el contrato de la instrucción 4 para `langchain_openai`. Pega en `04-implementacion.md` el error exacto de `ChatNVIDIA` que lo justifica.
4. **Contratos de `import-linter`** (además de los del plan):
   - Uno solo para adaptadores: `source_modules = [data, pricing, providers]`, `forbidden_modules = [tools, agent, wiring]` (reemplaza `"adapters do not import the composition root"`).
   - `independence` entre `data`, `pricing` y `providers`.
   - `agent` no importa `pricing`, `data`, `wiring`, `providers.nvidia_deepseek` ni `providers.gemini`, con `allow_indirect_imports = true`.
   - `langchain_nvidia_ai_endpoints`: `source_modules` = `schema`, `config`, `data`, `pricing`, `tools`, `agent`, `wiring`, `providers.factory`, `providers.gemini`. Lo mismo para `langchain_google_genai` con `providers.nvidia_deepseek` en lugar de `providers.gemini`. Ambos con `allow_indirect_imports = true`.
   - `langchain_core` prohibido en `tools.pricing`, `tools.listings` y `tools.models`.
   - Pega la salida `BROKEN` de cada contrato nuevo al romperlo a propósito (y revierte sin commit), como en la fase 1.
5. **`config.py`:** agrega `env_ignore_empty=True` a `SettingsConfigDict`. Prueba: `monkeypatch.setenv("NVIDIA_API_KEY", "")` y `NVIDIA_MODEL_ID=""` → `settings.nvidia_api_key is None` y `get_chat_model("nvidia_deepseek", ...)` lanza `ProviderNotConfiguredError` que nombra la variable. Igual con `NVIDIA_BASE_URL=""` → vuelve al valor por defecto.
6. **Texto de la respuesta:** `ToolCallingResult.answer` se toma de `AIMessage.text`, nunca de `.content`. Prueba con `FakeToolCallingModel` respondiendo `content=[{"type": "text", "text": "Hola"}]` → `answer == "Hola"`. El `AIMessage` original sigue intacto en el historial.
7. **`SimilarListingsResult`:** `currency: Currency | None` y `median_price: float | None`. Ambos `None` si no hay coincidencias **o** si las coincidencias tienen más de una moneda. Pruebas para los dos casos.
8. **`data_note`:** `str | None`; la nota de proxy EE.UU. solo cuando `estimate.currency == "USD"`. Prueba con un `FakePriceModel` en MXN → `data_note is None`. El prompt de sistema pide mencionar siempre la moneda y repetir la `data_note` cuando venga; no menciona EE.UU. por su cuenta.
9. **Búsqueda por tokens:** tokeniza marca y modelo con `re.findall(r"[a-z0-9]+", text.lower())` y exige que los tokens pedidos sean subconjunto de los del anuncio. Pruebas: `"RS"` no encuentra `"Versa"`, `"F-150"` encuentra `"F-150 XLT"`, `"F 150"` también, y `"Grand Cherokee"` no encuentra `"Cherokee"`. `SimilarListingsInput` usa `NonEmptyStr`, `Transmission | None`, `mileage_km: int | None = Field(default=None, ge=0)` y `year: int = Field(ge=MIN_YEAR)`; una prueba en `test_tools_langchain.py` con `make=""` devuelve `ToolError("invalid_input")`.
10. **`MAX_TOOL_ROUNDS = 3`** cuenta **rondas de ejecución de tools**: hasta 3 rondas ejecutadas más una llamada final al LLM. Si en esa última llamada el LLM sigue pidiendo tools, no se ejecutan y se devuelve `completed=False`. Una prueba fija exactamente cuántas veces se llamó al modelo (4).
11. **`estimate_price`** convierte `NotImplementedError` **y** `PriceModelNotAvailableError` en `ToolError("price_model_unavailable")`. Una prueba para cada una.
12. **`load_all_listings`** lanza `ListingsNotAvailableError` si la carpeta no existe, no tiene `*.parquet` **o** el total de anuncios es 0. Una prueba para cada caso. Un Parquet corrupto no se envuelve.
13. **Set de preguntas en vivo** (mismo para los dos proveedores): las preguntas 1, 2, 3 y 5 del plan; la #4 cambia a "Muéstrame autos parecidos a un Zentorno Turbo 2020." (espera `search_similar_listings` con `total_matches=0` y una respuesta que no invente precios); y se agrega la #6 "¿Cuánto vale mi Nissan Versa?" (espera **ninguna** tool y que pida año, kilometraje y transmisión). En `04-implementacion.md`, por cada pregunta y proveedor: tools, argumentos, respuesta, latencia y si cumplió lo esperado. Si un proveedor no cumple alguna, se reporta tal cual; no se ajusta el prompt solo para que pase sin decirlo.
14. **Fakes de prueba:** que funcionen con `--import-mode=importlib` sin cambiar ese modo. Opciones válidas: agregar `pythonpath = ["tests"]` a `[tool.pytest.ini_options]` e importar `from fakes import ...`, o definirlos en `conftest.py`. `FakeToolCallingModel` guarda `list(messages)` en cada llamada.
15. **`fuel_type`:** la descripción de `EstimatePriceInput.fuel_type` dice "in English, lowercase, e.g. gasoline, diesel, hybrid" y la tool aplica `.strip().lower()` antes de crear `CarFeatures`. Prueba: `"Gasoline"` llega al puerto como `"gasoline"`.
16. **`test_config.py`** limpia con `monkeypatch.delenv(..., raising=False)` las 9 variables nuevas en la prueba de valores por defecto.
17. **README (`README.md` y `README.es.md`):** qué se probó en vivo (DeepSeek vía NVIDIA y Gemini, con el ID y la fecha) y qué con mocks; que la llave de Gemini debe ser de un proyecto sin facturación; el aviso de uso de datos del free tier; y la limitación C3 (el baseline estima aunque la marca o el modelo no existan).
18. Todo lo demás del plan se mantiene tal cual (decisiones 1 a 14, plan de pruebas, rama `fase-2-function-calling`, commits y un PR hacia `main`).

## 5. Fuera de alcance

- LangGraph, memoria por sesión, respaldo automático entre proveedores, reintentos con espera, `evals/`, `run_evals.py` y la comparación DeepSeek vs Gemini (fase 4).
- RAG, embeddings, Chroma y `search_docs` (fase 3).
- Servidor MCP (fase 5).
- Adaptadores de OpenAI, Anthropic, Bedrock, Vertex AI y Azure AI Foundry. `langchain-openai` solo entra si se activa el plan B de la instrucción 3, y únicamente dentro de `providers/nvidia_deepseek.py`.
- FastAPI, Streamlit, Docker y el README final (fase 7).
- Usar un modelo de NVIDIA que no sea DeepSeek: requiere que el usuario cambie `docs/PROYECTO.md`.
- Un puerto `ListingsRepository`, separar `model` y `version`, mejorar el baseline o detectar marcas o modelos desconocidos en `PriceModel` (C3).
- Modo "thinking", streaming y conteo de tokens.
- Envolver errores de Parquet corrupto (R5.2) y el validador de "solo espacios" en `Settings` (B2).
- Pruebas automáticas contra los proveedores reales.

## 6. Prerrequisitos del usuario (antes de `/fase-implementa 2`)

1. Guardar `.env` como **UTF-8 sin BOM** (en VS Code: abajo a la derecha, "UTF-8 with BOM" → "Save with Encoding" → "UTF-8").
2. Poner en `.env` las llaves reales `NVIDIA_API_KEY` (build.nvidia.com) y `GOOGLE_API_KEY` (Google AI Studio).
3. Confirmar que la llave de Gemini es de un proyecto **sin facturación activa** y que la cuenta de NVIDIA **no tiene método de pago**. Así ningún error puede costar dinero.
4. Comprobar que `uv run --env-file .env python -c "print('ok')"` ya no da `Failed to parse environment file`.

---

# Anexo A — Cambio de DeepSeek a NVIDIA NIM con Nemotron (2026-11-24)

> Motivo: el usuario confirmó con su llave que NVIDIA retiró el endpoint gratuito de DeepSeek y que el modelo Nemotron sí responde gratis. El usuario cambió `docs/PROYECTO.md` (líneas 9, 18, 19, 84, 86, 120, 152, 214 y 216). Verificado con `git diff`: "DeepSeek" solo queda en la línea 19, que explica el cambio, y el proveedor ahora se llama `nvidia_nim`. Este anexo **manda sobre** el resto de la decisión donde se contradigan.

## A1. Veredicto

**APROBADO CON CAMBIOS** (sin cambio). La duda 1 del plan queda resuelta por el usuario: el proveedor de NVIDIA es **NVIDIA NIM con Nemotron**. Las instrucciones 1, 2, 3 y 4 de la sección 4 se reemplazan o ajustan como se indica abajo; las demás siguen igual.

## A2. Por qué se acepta (y no es un recorte de alcance)

| Punto | Razón |
|---|---|
| La tecnología de la vacante se mantiene | Lo que se cubre es **NVIDIA NIM**: la misma API (`integrate.api.nvidia.com/v1`), el mismo cliente (`ChatNVIDIA`) y la misma factory. Solo cambia el ID del modelo, que ya estaba en configuración. |
| Costo cero | El usuario lo probó con su llave gratuita y sin método de pago. |
| Se renombra el proveedor | Dejar `nvidia_deepseek` con un modelo que no es DeepSeek sería un nombre engañoso. Hoy no existe código, así que el cambio no cuesta nada. |
| Volver a DeepSeek | Si NVIDIA vuelve a ofrecerlo gratis, basta cambiar `NVIDIA_MODEL_ID`. El código no cambia. |

## A3. Instrucciones para el desarrollador (reemplazan o ajustan las de la sección 4)

1. **Renombrado total.** El proveedor se llama `nvidia_nim` en todo: `ProviderName = Literal["nvidia_nim", "gemini"]`, `default_provider = "nvidia_nim"`, el módulo es `providers/nvidia_nim.py`, y las pruebas, los mensajes de error y los README usan ese nombre. En el código y en los documentos nuevos de la fase no debe aparecer `nvidia_deepseek` (`grep -ri "nvidia_deepseek" src tests scripts .env.example README*` vacío).
2. **Primer commit de la rama:** el cambio del usuario a `docs/PROYECTO.md`, **tal como está** y sin editarlo: `docs: switch live NVIDIA model from DeepSeek to Nemotron`. Incluye el cambio de formato de las tablas (`|---|` → `| --- |`), que hizo el editor del usuario. Así el cambio de spec entra a `main` por el PR, como todo lo demás.
3. **Instrucción 1 (verificación primero), ajustada:** antes de escribir código se verifica el modelo Nemotron que el usuario puso en `NVIDIA_MODEL_ID`. El script de verificación lee las variables con `uv run --env-file .env` y puede imprimir el **ID del modelo** (no es secreto), nunca las llaves. Se registra en `04-implementacion.md`: ID, etiqueta de su página en build.nvidia.com ("Free Endpoint" o la que tenga), que la página diga "Function Calling: Supported", si respondió a una llamada mínima con una tool, si el `tool_call` vino con argumentos válidos y la latencia. Gemini se verifica igual que antes, con `gemini-3.8-flash`.
4. **Instrucción 2 (cuándo detenerse), reemplazada:** te detienes y lo reportas solo si **Nemotron o Gemini** no devuelven un `tool_call` válido en la verificación. Ya no se buscan modelos DeepSeek ni otros modelos de NVIDIA: elegir otro modelo es una decisión del usuario.
5. **Razonamiento de Nemotron:** algunos Nemotron traen el modo de razonamiento ("thinking") activado por defecto. En la verificación revisa si la respuesta trae razonamiento y dónde (un bloque o campo aparte, o texto `<think>` dentro de `content`).
   - Si hay una forma documentada de apagarlo, se apaga en `providers/nvidia_nim.py` con una constante con nombre y un comentario con el enlace a la documentación. No se agrega una variable de configuración (YAGNI).
   - Si llega en un bloque aparte, `AIMessage.text` ya lo ignora (instrucción 6) y no hay nada que hacer.
   - Si llega mezclado en el texto y no se puede apagar, **no escribas un parser**. Repórtalo en `04-implementacion.md` con un ejemplo y lo decido en `06-veredicto.md`. Esto no bloquea el resto de la fase.
6. **Instrucción 3 (plan B de `ChatNVIDIA`):** sigue igual, pero en `providers/nvidia_nim.py`. La spec (línea 19) mantiene `ChatOpenAI` con `base_url` como opción válida.
7. **Instrucción 4 (contratos):** donde dice `providers.nvidia_deepseek`, léase `providers.nvidia_nim`. Lo demás no cambia.
8. **`.env.example`:** `DEFAULT_PROVIDER=nvidia_nim`, `NVIDIA_MODEL_ID=` con el ID de Nemotron verificado y `GEMINI_MODEL_ID=gemini-3.8-flash`. Las llaves siguen vacías.
9. **README (instrucción 17), ajuste:** dice "NVIDIA NIM (Nemotron)" con el ID y la fecha de la prueba en vivo, y explica en una frase que se usó Nemotron porque NVIDIA retiró el endpoint gratuito de DeepSeek y que el modelo se cambia con `NVIDIA_MODEL_ID`.
10. **Set de preguntas en vivo (instrucción 13):** sin cambios. Se corre contra `nvidia_nim` y `gemini`.

## A4. Fuera de alcance (además de la sección 5)

- Buscar, probar o documentar otros modelos de NVIDIA (DeepSeek, Kimi, GLM u otros Nemotron) más allá del que eligió el usuario.
- Hacer configurable el modo de razonamiento de Nemotron.
- Editar `docs/PROYECTO.md`, incluido el pequeño desajuste de columnas del diagrama de la línea 152 (es cosmético y la spec solo la toca el usuario).
