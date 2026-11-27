# Fase 2 — Plan: tools con function calling sobre DeepSeek (NVIDIA) y Gemini

> Autor: desarrollador (Claude Code). Estado: pendiente de revisión.
> Fuentes: `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/fase-0/*`, `docs/flujo/fase-1/*` (en especial C3 de `06-veredicto.md`, que dejó para esta fase el error de `load_listings`), `docs/explicaciones/fase-1.md` y `docs/DATOS.md`.
> Rutas locales escritas como `<ruta-al-repo>`.

## Objetivo

Que un LLM real pueda **responder preguntas de precio llamando a nuestras funciones**:

1. **Dos tools** en `tools/`, implementadas una sola vez y sin depender de LangChain en su lógica:
   - `estimate_price`: recibe las características de un auto y devuelve el precio estimado con su rango, usando el puerto `PriceModel` de la fase 1.
   - `search_similar_listings`: busca anuncios reales parecidos (misma marca, modelo y años cercanos) y devuelve los más cercanos con su precio y la mediana.
2. **Factory de proveedores** `get_chat_model(provider, settings)` en `providers/`, que devuelve un `BaseChatModel` de `langchain_core` para los dos proveedores en vivo: **DeepSeek vía NVIDIA** (`nvidia_deepseek`) y **Gemini** (`gemini`). El ID del modelo, la llave y la temperatura salen de `config.py`.
3. **Function calling de punta a punta:** un ciclo mínimo y acotado (pregunta → el LLM pide una tool → se ejecuta → el LLM responde con el resultado) que funciona igual con los dos proveedores, sin cambiar una línea entre uno y otro.
4. **Evidencia en vivo:** `scripts/ask.py` corre las mismas preguntas contra cada proveedor. La salida real (qué tool eligió, con qué argumentos y qué respondió) se pega en `04-implementacion.md`.
5. **Reglas de arquitectura:** contratos nuevos de `import-linter` para `providers/`, `tools/` y `agent/`, y para confinar los SDK de cada proveedor a su adaptador.

**Tecnologías de la vacante que cubre:** LLMs, **Function Calling**, **NVIDIA NIM** (DeepSeek en `integrate.api.nvidia.com`) y **Google Gemini**. Además, prácticas de AI Engineer: proveedores intercambiables detrás de una factory, tools con esquema validado y errores estructurados para el LLM, y "no inventar" cuando una tool falla.

## Verificación de modelos (hecha para este plan, 2026-11-24)

La spec pide verificar los modelos antes de fijarlos. Esto es lo que pude comprobar y lo que **no**:

**Gemini** (documentación oficial; `ai.google.dev/gemini-api/docs/*` hoy redirige a `aistudio.google.com/docs/*`):

| Modelo | Estado | Free tier | Function calling |
|---|---|---|---|
| `gemini-3.8-flash` | Stable ("Our most intelligent Flash model", actualizado 2026-09) | Sí. La tabla de precios dice "Free of charge" y, para el plan de pago, "$0.75 through December 31, 2026" | Soportado |
| `gemini-3.5-flash-lite` | Stable (actualizado 2026-07) | Sí | Soportado |
| `gemini-3.6-flash` | Stable, generación anterior | Sí | Soportado |
| `gemini-2.5-flash` | **A partir del 2026-12-01 se redirige** a `gemini-3.5-flash-lite` | — | — |

- Los límites del free tier (RPM y RPD) **ya no se publican** para los modelos de texto: "can be viewed in Google AI Studio". Son por proyecto, no por llave, y el RPD se reinicia a medianoche del Pacífico.
- En el free tier, Google **usa el contenido para mejorar sus productos**. Aquí no se envían datos personales (solo preguntas sobre autos), pero va en el README.
- **Propuesta:** `GEMINI_MODEL_ID=gemini-3.8-flash`, con `gemini-3.5-flash-lite` como alternativa documentada si el límite diario resulta muy bajo.

**DeepSeek vía NVIDIA** — **no lo pude confirmar** (ver duda 1, que bloquea):

- `GET https://integrate.api.nvidia.com/v1/models` sin llave devuelve hoy **30 modelos y ninguno es DeepSeek** (sí aparecen, por ejemplo, `moonshotai/kimi-k3.1-pro`, `z-ai/glm-5.3-flash` y `nvidia/nemotron-3-ultra-550b-a55b`).
- Las páginas de `deepseek-ai/deepseek-v3.2` y `deepseek-ai/deepseek-v3.1-terminus` en build.nvidia.com dan **404**. Las dos que nombra la spec como ejemplo ya no están.
- Las páginas de `deepseek-ai/deepseek-v4-flash` (2026-04) y `deepseek-ai/deepseek-v4.1-flash` (2026-09) existen y dicen "Function Calling: Supported", pero **no muestran la etiqueta "Free Endpoint"**; solo dicen que es un "trial service". Una copia de la página de `v4.1-flash` que encontró el buscador la marca como "Free Endpoint: Deprecated", y un hilo del foro de NVIDIA de hace unos dos meses reporta que el modelo aparece en la lista pero `chat/completions` falla.
- En `deepseek-v4-flash` el modo de razonamiento ("thinking") se activa explícitamente con `chat_template_kwargs={"thinking": true}`. Sin ese parámetro funciona en modo "non-think", que es el que se usaría aquí.
- **No pude hacer la prueba con llave:** el `.env` local todavía tiene los valores de ejemplo y además no se puede leer con `uv run --env-file .env` (`Failed to parse environment file .env at position 0`; parece estar guardado como UTF-8 **con BOM**). No leí ni mostré su contenido.

**Versiones de las librerías en PyPI hoy:** `langchain-core` 1.8.4, `langchain-nvidia-ai-endpoints` 1.5.0 y `langchain-google-genai` 4.5.2. Las tres aceptan Python 3.11 y 3.12.

## Archivos

| Archivo | Acción | Para qué sirve |
|---|---|---|
| `pyproject.toml` | modificar | Dependencias `langchain-core`, `langchain-nvidia-ai-endpoints` y `langchain-google-genai`, y los contratos nuevos de `import-linter` (decisión 11). |
| `uv.lock` | modificar (lo genera `uv`) | Versiones exactas. |
| `.env.example` | modificar | Llenar `NVIDIA_MODEL_ID` y `GEMINI_MODEL_ID` con los IDs verificados. Agregar `NVIDIA_BASE_URL`, `LLM_TEMPERATURE`, `SIMILAR_LISTINGS_LIMIT` y `SIMILAR_LISTINGS_YEAR_WINDOW` con sus valores por defecto. |
| `src/autoprice_copilot/config.py` | modificar | Campos de proveedor (`default_provider`, IDs de modelo, llaves como `SecretStr`, `nvidia_base_url`, `llm_temperature`) y de la búsqueda de similares. |
| `src/autoprice_copilot/data/storage.py` | modificar | `load_all_listings(listings_dir)`: lee todos los `*.parquet` de la carpeta, con un error propio si no hay ninguno (cierra C3 de la fase 1; decisión 8). |
| `src/autoprice_copilot/providers/__init__.py` | crear | Paquete (solo docstring, sin reexportar adaptadores, igual que `pricing/`). |
| `src/autoprice_copilot/providers/factory.py` | crear | `ProviderName`, `ProviderNotConfiguredError` y `get_chat_model(provider, settings) -> BaseChatModel`. Elige el adaptador por nombre e importa su módulo solo cuando se pide. |
| `src/autoprice_copilot/providers/nvidia_deepseek.py` | crear | `build_chat_model(settings)`: crea `ChatNVIDIA` con el ID, la llave, la URL base y la temperatura de la configuración. Único módulo que importa `langchain_nvidia_ai_endpoints`. |
| `src/autoprice_copilot/providers/gemini.py` | crear | `build_chat_model(settings)`: crea `ChatGoogleGenerativeAI`. Único módulo que importa `langchain_google_genai`. |
| `src/autoprice_copilot/tools/__init__.py` | crear | Paquete (solo docstring). |
| `src/autoprice_copilot/tools/models.py` | crear | Modelos Pydantic de entrada y salida de las tools (`EstimatePriceInput`, `PriceEstimateResult`, `SimilarListingsInput`, `SimilarListingsResult`) y `ToolError`, el error estructurado que ve el LLM. |
| `src/autoprice_copilot/tools/pricing.py` | crear | `estimate_price(price_model, request)`: la lógica de la tool. Depende solo del puerto `PriceModel`. |
| `src/autoprice_copilot/tools/listings.py` | crear | `search_similar_listings(listings, request, limit, year_window)`: filtra, ordena y resume anuncios. Depende solo de `CarListing`. |
| `src/autoprice_copilot/tools/langchain_tools.py` | crear | `build_langchain_tools(...) -> list[StructuredTool]`: envuelve las dos funciones para function calling (nombre, descripción, esquema de argumentos y error de validación estructurado). |
| `src/autoprice_copilot/agent/__init__.py` | crear | Paquete (solo docstring). |
| `src/autoprice_copilot/agent/prompts.py` | crear | El prompt de sistema, en un solo lugar (spec, DRY). |
| `src/autoprice_copilot/agent/tool_calling.py` | crear | `answer_with_tools(chat_model, tools, question) -> ToolCallingResult`: el ciclo mínimo de function calling, con un máximo de rondas (decisión 9). |
| `src/autoprice_copilot/wiring.py` | modificar | `build_chat_model(settings, provider=None)` y `build_tools(settings)`: arman el modelo de chat y las tools con sus dependencias concretas. |
| `scripts/ask.py` | crear | Prueba en vivo: `uv run --env-file .env python scripts/ask.py --provider gemini "pregunta"`, o sin pregunta para correr el set fijo de preguntas de la fase. Imprime tools llamadas, argumentos, respuesta y latencia. |
| `tests/fakes.py` | crear | `FakeToolCallingModel` (modelo de chat falso que soporta `bind_tools` y devuelve respuestas guionizadas) y `FakePriceModel`. |
| `tests/test_config.py` | modificar | Campos nuevos, valores por defecto y que las llaves no aparecen en `repr`. |
| `tests/test_data_storage.py` | modificar | `load_all_listings`: varias particiones y carpeta vacía. |
| `tests/test_providers.py` | crear | Factory y adaptadores con los SDK reemplazados por fakes: argumentos que reciben, errores de configuración. |
| `tests/test_tools_pricing.py` | crear | `estimate_price`: resultado, entrada inválida, Radar no conectado. |
| `tests/test_tools_listings.py` | crear | `search_similar_listings`: filtros, orden, límite, mediana y "sin resultados". |
| `tests/test_tools_langchain.py` | crear | Esquema JSON que recibe el LLM, ejecución de las tools y error de validación estructurado. |
| `tests/test_agent_tool_calling.py` | crear | El ciclo completo con el modelo falso: una tool, dos tools, ninguna, tool que falla y tope de rondas. |
| `tests/test_wiring.py` | modificar | `build_chat_model` y `build_tools` con configuración de prueba. |
| `README.md` / `README.es.md` | modificar | Cómo configurar las llaves y correr `scripts/ask.py`; qué se probó en vivo y qué no; aviso de uso de datos del free tier de Gemini. |
| `docs/flujo/fase-2/04-implementacion.md` | crear (al implementar) | Reporte con la verificación de modelos con llave y la salida real de `scripts/ask.py`. |
| `docs/explicaciones/fase-2.md` | crear (al implementar) | Explicación en español sencillo, "Arquitectura y principios en esta fase" y preguntas de entrevista. |

**No se crean** `rag/`, `mcp_server/`, `api/` ni `app/`, ni adaptadores de otros proveedores. Nacen en su fase.

## Decisiones técnicas

### 1. Modelos: IDs en `.env.example`, sin valor por defecto en el código
- `Settings.nvidia_model_id` y `Settings.gemini_model_id` son `str | None = None`. Los IDs verificados van en `.env.example`. Si falta el ID o la llave del proveedor que se pide, `get_chat_model` lanza `ProviderNotConfiguredError` con el nombre de la variable que falta.
- **Por qué:** la spec dice que el ID "va en configuración, nunca fijo en el código". Los modelos gratuitos cambian cada pocos meses (V3.2 y V3.1-Terminus ya desaparecieron), así que fijar uno como valor por defecto en Python dejaría código que se rompe solo.
- **Descartado:** valor por defecto en `config.py` (cómodo, pero es un ID fijo en el código, justo lo que la spec prohíbe; además fallaría con un 404 confuso del proveedor en vez de un mensaje nuestro).

### 2. DeepSeek con `ChatNVIDIA`
- `ChatNVIDIA(model=..., api_key=..., base_url=settings.nvidia_base_url, temperature=...)`. `base_url` por defecto `https://integrate.api.nvidia.com/v1`, en configuración (spec: "configuración sobre código").
- Sin `chat_template_kwargs`: el modelo trabaja en modo "non-think". El razonamiento largo aumenta latencia y tokens, y para elegir entre dos tools no hace falta.
- **Por qué `ChatNVIDIA`:** es el cliente oficial de NVIDIA NIM, que es la tecnología que pide la vacante. Sirve igual para NIM alojado en NVIDIA o autoalojado.
- **Descartado (por ahora):** `ChatOpenAI` con `base_url`. La spec lo permite y es genérico, pero agregaría `langchain-openai` en esta fase sin usarlo para OpenAI (eso es de la fase 6). **Riesgo:** `ChatNVIDIA` valida el modelo contra su catálogo interno y puede advertir o fallar con modelos que no conoce (riesgo 3). Si eso pasa con el modelo elegido, lo reporto antes de cambiar de cliente.

### 3. Gemini con `ChatGoogleGenerativeAI`
- `ChatGoogleGenerativeAI(model=..., google_api_key=..., temperature=...)`.
- Los modelos Gemini 3.x devuelven "firmas de pensamiento" (thought signatures) en las llamadas a funciones, y hay que reenviarlas en el siguiente turno. Por eso el ciclo de la decisión 9 guarda el `AIMessage` original en el historial y nunca lo reconstruye.
- **Descartado:** `langchain-google-vertexai` (Vertex es otra tecnología de la vacante, de la fase 6, y no tiene free tier sin tarjeta); el SDK `google-genai` directo (perderíamos la interfaz común `BaseChatModel`, que es lo que hace intercambiables a los proveedores).

### 4. Factory `get_chat_model(provider, settings)` con importación diferida
- `ProviderName = Literal["nvidia_deepseek", "gemini"]`. Un diccionario nombre → ruta del módulo adaptador. `get_chat_model` importa el módulo con `importlib` solo cuando se pide ese proveedor y llama a su `build_chat_model(settings)`. Un nombre fuera del `Literal` → `ValueError` explícito (igual que `build_price_model` en la fase 1, para no caer en silencio en otro proveedor).
- **Por qué diferida:** pedir Gemini no debe cargar el SDK de NVIDIA. En la fase 6 se agregan cinco adaptadores más, y cada uno debe poder faltar sin romper a los demás (SOLID O: agregar un proveedor = un módulo y una línea en el diccionario).
- `settings.default_provider` decide cuál se usa si no se pide uno. Hasta la fase 4, `nvidia_deepseek` (spec).
- **Descartados:** clase base o `Protocol` propio para proveedores (la spec define el puerto como la factory que devuelve `BaseChatModel`; otra interfaz sería una capa vacía); `if/elif` con importaciones arriba del archivo (cargaría todos los SDK siempre); respaldo automático entre proveedores (es de la fase 4).

### 5. Entradas de las tools: modelos propios, convertidos a `CarFeatures`
- `EstimatePriceInput` tiene `make`, `model`, `year`, `mileage_km`, `transmission` y `fuel_type` (opcional), cada uno con `Field(description=...)` escrita para el LLM (por ejemplo, "mileage in kilometers; convert from miles if the user gives miles"). La tool construye `CarFeatures(**request.model_dump())`, así que las reglas del esquema (año válido, transmisión normalizada, kilometraje ≥ 0) se aplican en un solo lugar.
- `SimilarListingsInput` tiene `make`, `model`, `year` y, opcionales, `mileage_km` y `transmission`.
- **Por qué no usar `CarFeatures` directo como esquema de la tool:** expondría al LLM `city`, `cosmetic_condition` y `version`, que el modelo de precio no usa y que el LLM tendería a inventar. Las descripciones para el LLM son un asunto de la tool, no del esquema compartido con Radar.
- **Tensión con DRY:** se repiten 6 nombres de campos. La spec dice que "duplicar 3 líneas es mejor que una abstracción confusa", y la validación real sigue estando solo en `schema.py`. Una prueba verifica que todos los campos de `EstimatePriceInput` existen en `CarFeatures` para que no diverjan.
- **Descartado:** agregar descripciones para el LLM dentro de `schema.py` (mezcla dos responsabilidades en el esquema compartido) y generar el modelo de entrada con `create_model` a partir de `CarFeatures` (más difícil de leer que 6 campos explícitos).

### 6. Salidas: Pydantic serializado a JSON, y errores estructurados
- `estimate_price` devuelve `PriceEstimateResult` (precio, mínimo, máximo, moneda, `model_name` y `data_note`). `data_note` es una constante: "Estimates come from US listings in USD, used as a proxy for the Mexican market." Así el LLM tiene en el mismo resultado lo que debe aclarar al usuario.
- `search_similar_listings` devuelve `SimilarListingsResult`: `total_matches`, `median_price`, `currency` y una lista de hasta `limit` anuncios (marca, modelo, año, km, transmisión, combustible, precio, moneda y fuente).
- Cuando algo falla, la tool devuelve `ToolError(error_code, message)`, nunca un traceback:
  - `invalid_input`: los datos no cumplen el esquema (por ejemplo, año 1850). El mensaje dice qué campo y por qué.
  - `price_model_unavailable`: el modelo configurado no está disponible (`NotImplementedError` de Radar).
- Los errores de validación que detecta LangChain antes de llamar a la función (falta un campo, tipo equivocado) se convierten al mismo `ToolError` con `handle_validation_error`.
- "Sin resultados" **no es un error:** `total_matches=0` y lista vacía. El prompt le pide al LLM decir que no encontró anuncios parecidos y no inventar precios.
- **Descartados:** devolver texto libre (el LLM no distingue un error de un dato); lanzar la excepción hacia el ciclo (cortaría la conversación en vez de dejar que el LLM explique o corrija los argumentos).

### 7. Búsqueda de similares: en memoria, sobre `CarListing`
- La tool recibe una `Sequence[CarListing]` ya cargada. Filtros: misma marca (sin distinguir mayúsculas), **todas las palabras** del modelo pedido aparecen en el modelo del anuncio (así "Highlander" encuentra "Highlander SE", porque en este dataset el modelo incluye la versión, duda 4 de la fase 1), año dentro de ±`year_window` y, si se da, la misma transmisión.
- Orden: primero por diferencia de año, después por diferencia de kilometraje (si se dio). Se devuelven los primeros `limit`; la mediana se calcula sobre **todas** las coincidencias, no solo sobre las devueltas.
- `limit` (5) y `year_window` (2) vienen de `config.py`: son umbrales (spec, "configuración sobre código"). El LLM no puede pedir más resultados (YAGNI y menos tokens).
- Se buscan anuncios de las dos particiones (`train` y `validation`): para el usuario son todos anuncios reales.
- **Costo:** ~54 mil anuncios en memoria. Recorrerlos todos tarda milisegundos; cargarlos y validarlos tarda unos segundos al arrancar (se mide y se reporta).
- **Tensión con la arquitectura (la declaro):** la spec no define un puerto para "anuncios". Las tools solo pueden importar `schema`, `config` y los puertos de `pricing/` y `rag/`, así que **no** pueden leer el Parquet. Por eso dependen de `Sequence[CarListing]` (del esquema), y `wiring.py` es quien la carga. No creo un `ListingsRepository` (Protocol): con una sola implementación sería una capa vacía (KISS, YAGNI). Si en el futuro Radar trae los anuncios de una base de datos, ahí se introduce el puerto.
- **Descartados:** pandas para filtrar (las tools no deben trabajar con columnas crudas ni DataFrames; la spec dice que toda la app trabaja con los modelos del esquema); búsqueda por embeddings (es de la fase 3 y aquí no aporta: los filtros son exactos); similitud difusa de texto en el modelo (más compleja; se evalúa solo si las pruebas en vivo muestran que hace falta).

### 8. `load_all_listings` con error propio (cierra C3 de la fase 1)
- `data/storage.py` agrega `ListingsNotAvailableError` y `load_all_listings(listings_dir)`: lee todos los `*.parquet` en orden alfabético y valida cada fila con `CarListing`. Si la carpeta no existe o no tiene archivos, lanza el error con el comando que hay que correr.
- **Por qué aquí:** `wiring.py` no puede saber los nombres de las particiones sin importar `data/kagglex_cohort4.py`, que carga `datasets`. Leer "todo lo que haya" deja `wiring` independiente de la fuente.
- El error ocurre **al arrancar** (en `wiring`), no dentro de la tool, así que no llega al LLM.

### 9. Ciclo mínimo de function calling en `agent/tool_calling.py`
- `answer_with_tools(chat_model, tools, question)`:
  1. Mensajes = prompt de sistema + pregunta. Se hace `chat_model.bind_tools(tools)`.
  2. Se llama al modelo. Si la respuesta no trae `tool_calls`, es la respuesta final.
  3. Si trae `tool_calls`, se ejecuta cada una con su tool y se agrega un `ToolMessage` con el JSON del resultado (con el `tool_call_id` correcto). Se vuelve al paso 2.
  4. Tope de `MAX_TOOL_ROUNDS = 3`. Si se alcanza, se devuelve un resultado marcado como incompleto con un mensaje de "no pude completar la respuesta", en vez de seguir gastando llamadas.
  5. Una tool desconocida (el LLM inventa un nombre) → `ToolError("unknown_tool", ...)` como `ToolMessage`, para que el LLM se corrija.
- Devuelve `ToolCallingResult(answer, tool_calls, rounds, completed)`: lo usan `scripts/ask.py` y las pruebas para verificar **qué tool se eligió y con qué argumentos**.
- **Tensión con YAGNI y con "una fase a la vez" (la declaro):** la spec dice que en la fase 2 las tools funcionan "con function calling" con ambos proveedores, y eso requiere ejecutar la tool y devolverle el resultado al LLM. El agente con LangGraph, memoria y respaldo es de la fase 4. Este ciclo es lo mínimo para cerrar el function calling (unas 30 líneas, sin memoria ni grafo). En la fase 4 se decidirá si el grafo lo reemplaza o lo reutiliza. Va en `agent/` porque es la capa que decide y la única que puede importar `tools/` y `providers/` a la vez.
- **Descartados:** usar ya LangGraph (`create_react_agent` o `ToolNode`), que es adelantar la fase 4; usar solo `bind_tools` y verificar que el LLM *pide* la tool, sin ejecutarla (no demuestra function calling completo ni que el LLM sepa usar el resultado); poner el ciclo en `scripts/` (no se podría probar con normalidad y la fase 4 no podría reutilizarlo).

### 10. Prompt de sistema en `agent/prompts.py`
- En inglés (el código va en inglés), con la instrucción de **responder en español**. Reglas: usar `estimate_price` para estimar y `search_similar_listings` para comparar; nunca inventar precios ni datos que no vengan de una tool; si una tool devuelve error o cero resultados, decirlo; siempre mencionar la moneda y que los datos son de EE.UU. usados como referencia; preguntar por los datos que falten (año, kilometraje, transmisión) en vez de suponerlos.
- **Descartado:** prompt en español (mezcla idiomas en el código; los dos modelos siguen igual de bien instrucciones en inglés con la orden de responder en español).

### 11. Contratos nuevos de `import-linter`
Se agregan, siguiendo la tabla "Reglas de dependencia" de la spec:

| Contrato | Tipo |
|---|---|
| `data`, `pricing` y `providers` son independientes entre sí | `independence` (reemplaza al actual de `data` y `pricing`) |
| `providers` no importa `tools`, `agent` ni `wiring` | `forbidden` |
| `tools` no importa adaptadores (`pricing.baseline`, `pricing.radar`, `data`), ni `providers`, `agent` ni `wiring` | `forbidden` |
| `agent` no importa `wiring`, `data` ni adaptadores de `pricing` | `forbidden` |
| `schema` y `config` no importan nada del proyecto | `forbidden` (se agregan `providers`, `tools` y `agent` a la lista) |
| `langchain_nvidia_ai_endpoints` solo en `providers.nvidia_deepseek` | `forbidden`, con `allow_indirect_imports` |
| `langchain_google_genai` solo en `providers.gemini` | `forbidden`, con `allow_indirect_imports` |
| `sklearn`/`joblib` y `datasets`: se agregan `providers`, `tools` y `agent` a sus listas | `forbidden` |

- `tools` **sí** puede importar `langchain_core` (para `StructuredTool`), igual que `agent`. La spec solo confina los SDK de proveedores, no `langchain_core`. La lógica de las tools (`tools/pricing.py` y `tools/listings.py`) no lo importa, para que el servidor MCP de la fase 5 las use sin LangChain; un contrato lo verifica.
- Como en la fase 1, se comprueba que cada contrato nuevo **falla** cuando se rompe (se agrega un import prohibido temporal, se pega la salida `BROKEN` y se revierte sin commit).

### 12. `config.py`
Campos nuevos (cada uno lee su variable en mayúsculas):

| Campo | Tipo | Por defecto |
|---|---|---|
| `default_provider` | `ProviderName` | `"nvidia_deepseek"` |
| `nvidia_api_key`, `google_api_key` | `SecretStr \| None` | `None` |
| `nvidia_model_id`, `gemini_model_id` | `str \| None` | `None` |
| `nvidia_base_url` | `str` | `"https://integrate.api.nvidia.com/v1"` |
| `llm_temperature` | `float` (0 a 2) | `0.0` (la fase 4 compara proveedores a temperatura 0) |
| `similar_listings_limit` | `int` (1 a 20) | `5` |
| `similar_listings_year_window` | `int` (0 a 10) | `2` |

- `ProviderName` se define en `config.py` y la factory lo importa: `config` no puede importar `providers`, y así hay un solo lugar con la lista de proveedores.
- Las llaves son `SecretStr` para que nunca salgan en un `repr`, un log o un traceback.
- Sigue sin `env_file` (decisión 12 de la fase 1). Para usar el `.env`: `uv run --env-file .env ...`.

### 13. Dependencias
- `langchain-core`, `langchain-nvidia-ai-endpoints` y `langchain-google-genai` como dependencias normales (las usa `src/`). Se fija con `uv add` y se verifica que `uv lock` resuelve wheels para 3.11 y 3.12.
- **No** se agrega `langgraph` (fase 4) ni `langchain-openai` (fase 6, ver decisión 2).

### 14. Rama, commits y PR
- Rama `fase-2-function-calling` desde `main`. Un PR hacia `main`.
- Commits previstos: `build: add langchain core and provider SDKs` → `feat(config): add provider and similar-listings settings` → `feat(data): load all stored listings with a clear error` → `feat(providers): add chat model factory for nvidia deepseek and gemini` → `feat(tools): add estimate_price and search_similar_listings` → `feat(tools): expose tools for function calling` → `feat(agent): add minimal tool-calling loop and system prompt` → `feat(wiring): build chat model and tools from settings` → `feat(scripts): add live ask script` → `ci: enforce provider, tools and agent import contracts` → `docs: add phase 2 notes, live results and explanation`.

### Reglas de "Arquitectura y principios" que este plan tensiona
- **Ninguna se rompe.** Tres puntos que podrían leerse como excepciones, explicados arriba: las tools dependen de `Sequence[CarListing]` y no de un puerto de anuncios (decisión 7, gana KISS); se repiten 6 nombres de campos entre `EstimatePriceInput` y `CarFeatures` (decisión 5, la spec prefiere eso a una abstracción confusa); y nace `agent/` con un ciclo mínimo antes de la fase 4 (decisión 9, necesario para cumplir "function calling" en esta fase).

## Plan de pruebas

Nada usa red ni llaves. Lo externo es **el LLM** y **los SDK de los proveedores**:

- **El LLM se reemplaza en el puerto:** `FakeToolCallingModel` (en `tests/fakes.py`) hereda de `BaseChatModel`, implementa `bind_tools` (guarda las tools que recibió y devuelve `self`) y responde con una lista guionizada de `AIMessage`, algunos con `tool_calls`. Además guarda los mensajes que recibió en cada llamada para verificar qué se le devolvió al LLM.
- **Los SDK se reemplazan en el adaptador:** con `monkeypatch` se cambia `ChatNVIDIA` y `ChatGoogleGenerativeAI` dentro de su módulo por una clase que registra los argumentos. Así se prueba qué se le pasa al SDK sin crear el cliente real (`ChatNVIDIA` puede consultar el catálogo por red al construirse).
- **El modelo de precio:** `FakePriceModel` devuelve un `PriceEstimate` fijo, y otra variante lanza `NotImplementedError`. Además, una prueba usa el baseline real entrenado con el fixture de la fase 1 (ya existe en `conftest.py`).
- **Los anuncios:** se construyen en memoria con `CarListing` (unas 10, elegidas para cubrir los filtros).

**`tests/test_config.py`** (las actuales siguen):
- Valores por defecto de los campos nuevos.
- `DEFAULT_PROVIDER=gemini` desde el entorno; `DEFAULT_PROVIDER=openai` → `ValidationError` (todavía no existe).
- `repr(Settings(...))` no contiene el valor de las llaves.
- `LLM_TEMPERATURE=-1` y `SIMILAR_LISTINGS_LIMIT=0` → `ValidationError`.

**`tests/test_data_storage.py`** (más):
- `load_all_listings` junta dos Parquet en `tmp_path`.
- Carpeta inexistente o vacía → `ListingsNotAvailableError` con el comando de descarga en el mensaje.

**`tests/test_providers.py`**:
- `get_chat_model("nvidia_deepseek", settings)` llama a `ChatNVIDIA` con el ID, la llave (el valor real del `SecretStr`), la URL base y la temperatura de la configuración.
- Lo mismo para `gemini` con `ChatGoogleGenerativeAI`.
- Falta la llave o el ID → `ProviderNotConfiguredError` que nombra la variable (`NVIDIA_API_KEY`, `GEMINI_MODEL_ID`...). Parametrizado por proveedor y campo faltante.
- Pedir `gemini` no importa `langchain_nvidia_ai_endpoints` (se verifica con `sys.modules` en un subproceso limpio).
- Proveedor desconocido → `ValueError`.

**`tests/test_tools_pricing.py`**:
- `test_estimate_price_returns_range_and_currency_from_price_model`.
- Acepta los campos de `EstimatePriceInput` y los pasa como `CarFeatures` al puerto (el fake guarda lo que recibió).
- Año fuera de rango → `ToolError("invalid_input")` que menciona `year`.
- Radar (`NotImplementedError`) → `ToolError("price_model_unavailable")`.
- Con el baseline real del fixture: devuelve `USD` y `min ≤ estimado ≤ max`.
- Todos los campos de `EstimatePriceInput` existen en `CarFeatures` (guardia contra divergencia, decisión 5).

**`tests/test_tools_listings.py`**:
- Filtra por marca sin distinguir mayúsculas.
- "Highlander" encuentra "Highlander SE" y "Highlander XLE"; "Grand Cherokee" no encuentra "Cherokee".
- Respeta la ventana de años y la transmisión cuando se da.
- Ordena por diferencia de año y luego de kilometraje.
- Devuelve como máximo `limit`, pero `total_matches` y `median_price` cuentan todas las coincidencias.
- Sin coincidencias → `total_matches=0`, lista vacía, `median_price=None`.

**`tests/test_tools_langchain.py`**:
- Las tools se llaman `estimate_price` y `search_similar_listings` y tienen descripción.
- `convert_to_openai_tool(tool)` (el formato que reciben los dos proveedores) tiene los campos obligatorios correctos y las transmisiones como `enum`.
- `tool.invoke({...})` con argumentos válidos devuelve JSON que se puede leer de vuelta como `PriceEstimateResult` / `SimilarListingsResult`.
- Falta un campo obligatorio → JSON de `ToolError("invalid_input")`, no una excepción.

**`tests/test_agent_tool_calling.py`** (con `FakeToolCallingModel`):
- `test_answer_with_tools_executes_requested_tool_and_returns_final_answer`: el modelo pide `estimate_price`, recibe un `ToolMessage` con el JSON del resultado y el mismo `tool_call_id`, y la respuesta final se devuelve con `completed=True`.
- Dos tools en la misma respuesta → las dos se ejecutan y se devuelven en orden.
- Sin tool calls → la primera respuesta es la final.
- La tool devuelve `ToolError` → se le entrega al LLM y el ciclo sigue.
- Tool desconocida → `ToolError("unknown_tool")` como `ToolMessage`.
- El modelo pide tools sin parar → se detiene en `MAX_TOOL_ROUNDS` con `completed=False`.
- El `AIMessage` original queda tal cual en el historial (para las firmas de pensamiento de Gemini, decisión 3).
- El primer mensaje enviado es el prompt de sistema de `agent/prompts.py`.

**`tests/test_wiring.py`** (más):
- `build_tools` con un modelo y anuncios guardados en `tmp_path` devuelve las dos tools funcionando.
- `build_chat_model` sin proveedor usa `default_provider` (con el SDK reemplazado por un fake).

**Verificación adicional** (se pega la salida en `04-implementacion.md`):
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports` (todos `KEPT`) y `uv run pytest`.
- Cada contrato nuevo falla al romperlo (import temporal, salida `BROKEN`, revertir sin commit).
- **Verificación de modelos con llave** antes de escribir código de proveedores: `GET /v1/models` autenticado en NVIDIA y una llamada mínima con una tool a cada candidato DeepSeek; en Gemini, la lista de modelos y una llamada mínima con una tool. Se registran el ID elegido, si respondió y la latencia.
- **Prueba en vivo** con `scripts/ask.py` contra **los dos proveedores**, con el mismo set fijo de preguntas:
  1. "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?" → espera `estimate_price`.
  2. "Muéstrame autos parecidos a un Honda Civic 2019 manual." → espera `search_similar_listings`.
  3. "Tengo un Ford F-150 2017 con 120,000 km automático, ¿qué precio es justo y cómo se compara con otros anuncios?" → espera las dos tools.
  4. "¿Cuánto vale un auto marca Zentorno 2020?" → espera una tool sin resultados o con estimación poco confiable, y una respuesta que **no invente**.
  5. "Hola, ¿qué puedes hacer?" → espera **ninguna** tool.
  Por cada una: tools llamadas, argumentos, respuesta y latencia. Esto no es la evaluación de la fase 4 (no hay métricas ni repeticiones); es la evidencia de que el function calling funciona en vivo con los dos.
- CI del PR en verde en 3.11 y 3.12.

## Riesgos y dudas

1. **(Bloquea) No hay evidencia de un DeepSeek gratuito con tool calling en NVIDIA hoy.** El catálogo público no lista ningún DeepSeek, los dos modelos que nombra la spec dan 404, y `deepseek-v4.1-flash` aparece como "Free Endpoint: Deprecated" en al menos una copia de su página. No pude probar con llave (el `.env` tiene valores de ejemplo). La spec exige DeepSeek vía NVIDIA en vivo, así que **no lo resuelvo por mi cuenta**. Propuesta para `03-decision.md`:
   - **(a) Recomendada:** el primer paso de la implementación es la verificación con llave (ver "Plan de pruebas"). Si algún `deepseek-ai/*` sin "Speciale" responde gratis con tool calling (candidatos: `deepseek-v4-flash` y `deepseek-v4.1-flash`), se usa ese y se sigue.
   - **(b)** Si ninguno funciona, **me detengo** y lo reporto en `04-implementacion.md` sin escribir el adaptador. Usar otro modelo gratuito de NVIDIA con tool calling (por ejemplo `moonshotai/kimi-k3.1-pro`, `z-ai/glm-5.3-flash` o un Nemotron) sería un **cambio de la spec** (el proveedor se llama `nvidia_deepseek` y la vacante pide DeepSeek), así que lo decide el usuario en `docs/PROYECTO.md`.
2. **El `.env` local no se puede leer con `uv run --env-file`.** `uv` reporta "Failed to parse environment file `.env` at position 0", lo que apunta a un BOM de UTF-8 (típico al guardarlo con el Bloc de notas de Windows). El usuario tiene que guardarlo como "UTF-8" sin BOM y pegar sus llaves reales (`NVIDIA_API_KEY` y `GOOGLE_API_KEY`) antes de la verificación. Yo no lo leo ni lo edito.
3. **`ChatNVIDIA` y modelos que no conoce.** `langchain-nvidia-ai-endpoints` trae un catálogo interno y puede advertir que "no sabe" si un modelo nuevo soporta tools, o negarse a hacer `bind_tools`. Si pasa con el modelo elegido, lo reporto con el mensaje exacto. La alternativa (`ChatOpenAI` con `base_url`) agrega `langchain-openai` antes de la fase 6; la decide el coordinador.
4. **Límites del free tier de Gemini.** Google ya no publica RPM/RPD, y reportes de terceros hablan de apenas 5 RPM y 20 solicitudes por día para algunos Flash. Cinco preguntas con 2 o 3 llamadas al LLM cada una pueden tocar el límite. Mitigación: `scripts/ask.py` deja una pausa configurable entre preguntas y registra los 429 sin contarlos como fallas; si el límite diario no alcanza, se usa `gemini-3.5-flash-lite`. Los reintentos y el respaldo automático son de la fase 4.
5. **`gemini-3.8-flash` después del 31 de diciembre de 2026.** La tabla de precios dice "$0.75 through December 31, 2026" en la columna de pago; no queda claro si el free tier cambia después. Se documenta la fecha en el README y en `04-implementacion.md`.
6. **El modelo del dataset incluye la versión** (duda 4 de la fase 1). Si el usuario dice "Camry" y en los datos solo hay "Camry SE" y "Camry LE", `estimate_price` recibe una categoría que el modelo nunca vio (la trata como faltante) y la estimación será más genérica. La búsqueda de similares sí lo resuelve (decisión 7). No lo arreglo en esta fase; lo reporto con la evidencia en vivo y, si es grave, se propone algo en la fase 4.
7. **Memoria y tiempo de arranque.** Validar ~54 mil `CarListing` toma algunos segundos y ocupa decenas de MB. Para un script y una demo es aceptable. Se mide y se reporta.
8. **Respuestas en vivo no deterministas.** Aun con temperatura 0, los proveedores pueden variar. Por eso las pruebas automáticas usan el modelo falso y la evidencia en vivo solo se documenta.
9. **Uso de datos del free tier de Gemini.** Google puede usar las preguntas para mejorar sus productos. No se envían datos personales; se avisa en el README.

## Fuera de alcance

- LangGraph, memoria por sesión, respaldo automático entre proveedores, reintentos con espera, evals y la comparación DeepSeek vs Gemini (fase 4).
- RAG, embeddings, Chroma y `search_docs` (fase 3).
- Servidor MCP (fase 5).
- Adaptadores de OpenAI, Anthropic, Bedrock, Vertex AI y Azure AI Foundry, y `langchain-openai` (fase 6).
- FastAPI, Streamlit, Docker y el README final (fase 7).
- Modo "thinking" de DeepSeek o de Gemini, streaming y conteo de tokens.
- Separar `model` y `version`, mejorar el baseline o usar campos nuevos del esquema.
- Un puerto `ListingsRepository` o una base de datos para los anuncios (decisión 7).
- Pruebas automáticas contra los proveedores reales (necesitan llaves; no corren en CI).
