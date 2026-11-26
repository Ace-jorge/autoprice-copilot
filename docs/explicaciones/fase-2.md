# Fase 2 explicada: el LLM llama a nuestras funciones (function calling)

## Qué problema resuelve

Un LLM sabe hablar, pero no conoce nuestros datos ni nuestro modelo de precio. Si le preguntas "¿cuánto vale un Camry 2018?", puede contestar un número que suena bien y es **inventado**. Para un asistente de precios eso es lo peor que puede pasar.

**Function calling** resuelve eso. Le describimos al LLM unas funciones ("tools") con su nombre, qué hacen y qué argumentos reciben. El LLM no las ejecuta: responde algo como "quiero llamar a `estimate_price` con `make=Toyota, model=Camry, year=2018...`". **Nuestro código** ejecuta la función, le devuelve el resultado y el LLM redacta la respuesta con esos números reales.

Esta fase entrega:

1. **Dos tools:** `estimate_price` (precio estimado y rango, con el modelo de la fase 1) y `search_similar_listings` (anuncios reales parecidos y su mediana).
2. **Dos LLM en vivo intercambiables:** NVIDIA NIM con Nemotron y Google Gemini, detrás de una sola función, `get_chat_model(provider, settings)`.
3. **Un ciclo corto** que conecta todo: pregunta → el LLM pide tools → se ejecutan → el LLM responde.
4. **Evidencia en vivo:** las mismas 6 preguntas contra los dos proveedores (`scripts/ask.py`).

## Cómo funciona paso a paso

### 1. La tool: lógica normal de Python, sin LangChain

La lógica de cada tool es una función común que recibe sus dependencias por parámetro:

```python
def estimate_price(
    price_model: PriceModel, request: EstimatePriceInput
) -> PriceEstimateResult | ToolError:
    try:
        features = _to_features(request)
    except ValidationError as error:
        return ToolError.from_validation_error(error)
    try:
        estimate = price_model.estimate(features)
    except (NotImplementedError, PriceModelNotAvailableError) as error:
        return ToolError(error_code="price_model_unavailable", message=str(error))
    note = US_PROXY_NOTE if estimate.currency == "USD" else None
    return PriceEstimateResult(**estimate.model_dump(), data_note=note)
```

- Recibe un `PriceModel` (el **puerto** de la fase 1), no el baseline concreto. En las pruebas se le pasa uno falso.
- Convierte la entrada a `CarFeatures`, así que las reglas del esquema (año válido, transmisión normalizada) se aplican en un solo lugar.
- **Nunca lanza un traceback al LLM.** Si algo falla, devuelve un `ToolError` con un código (`invalid_input`, `price_model_unavailable`) y un mensaje. Así el LLM puede explicar el problema o corregir los argumentos.
- Si el precio está en USD, agrega una `data_note` ("son datos de EE.UU. usados como referencia"). Si mañana Radar devuelve MXN, la nota desaparece sola.

`search_similar_listings` filtra en memoria por marca, modelo, años cercanos y transmisión. Compara **palabras completas**, no pedazos de texto:

```python
_TOKEN = re.compile(r"[a-z0-9]+")

def _tokens(text: str) -> set[str]:
    """Whole words, so "RS" does not match "Versa" and "F-150" matches "F 150"."""
    return set(_TOKEN.findall(text.lower()))
```

Así, "Highlander" encuentra "Highlander SE" (en este dataset el modelo incluye la versión), pero "RS" no encuentra "Versa". Si la marca o el modelo no tienen ni una letra ni un número (`"---"`, `"?"`), la búsqueda devuelve 0 de inmediato: un conjunto vacío es subconjunto de cualquier otro, así que sin esa regla `"?"` coincidiría con todos los anuncios. Si no hay coincidencias, no es un error: devuelve `total_matches = 0`, y el prompt le pide al LLM que lo diga sin inventar.

### 2. El esquema que ve el LLM

Cada argumento tiene una descripción escrita **para el LLM**:

```python
class EstimatePriceInput(BaseModel):
    make: str = Field(description="Car brand, e.g. Toyota, Honda, Ford.")
    mileage_km: int = Field(description="Mileage in kilometers. If the user gives miles, convert them (1 mile = 1.609 km).")
    transmission: Transmission = Field(description="Transmission: manual, automatic or other.")
    ...
```

`langchain_tools.py` lo envuelve en un `StructuredTool`, y LangChain lo convierte al formato JSON Schema que entienden los dos proveedores. `transmission` llega al LLM como un `enum` con tres valores posibles. Si el LLM manda algo inválido (por ejemplo, `"tiptronic"`), LangChain lo rechaza antes de ejecutar, y `handle_validation_error` lo convierte en el mismo `ToolError` en JSON.

### 3. Los proveedores: una factory y un adaptador por proveedor

```python
_ADAPTER_MODULES: dict[str, str] = {
    "nvidia_nim": "autoprice_copilot.providers.nvidia_nim",
    "gemini": "autoprice_copilot.providers.gemini",
}

def get_chat_model(provider: ProviderName, settings: Settings) -> BaseChatModel:
    module_name = _ADAPTER_MODULES.get(provider)
    if module_name is None:
        raise ValueError(f"Unsupported provider: {provider!r}")
    adapter = importlib.import_module(module_name)
    return adapter.build_chat_model(settings)
```

- Los dos devuelven un `BaseChatModel` de LangChain: la misma interfaz (`bind_tools`, `invoke`). El resto del código no sabe cuál está usando.
- El módulo de cada proveedor se importa **solo cuando se pide**. Pedir Gemini no carga el SDK de NVIDIA (hay una prueba que lo verifica).
- El ID del modelo y la llave salen de la configuración. Si faltan, el error dice qué variable poner (`NVIDIA_API_KEY`, `GEMINI_MODEL_ID`...).
- El adaptador de NVIDIA apaga el razonamiento de Nemotron (`enable_thinking: false`): para elegir una tool no hace falta y multiplica la latencia. También apaga la telemetría que la librería envía por defecto.

### 4. El ciclo de function calling

```python
model = chat_model.bind_tools(list(tools))
messages = [SystemMessage(SYSTEM_PROMPT), HumanMessage(question)]
for rounds in range(MAX_TOOL_ROUNDS + 1):
    response = model.invoke(messages)
    messages.append(response)
    if not response.tool_calls:
        if response.invalid_tool_calls or not response.text.strip():
            return _incomplete(records, rounds)               # nada útil que mostrar
        return ToolCallingResult(answer=response.text, ...)   # respuesta final
    if rounds == MAX_TOOL_ROUNDS:
        break
    for call in response.tool_calls:
        record = _run_tool_call(tools_by_name, call)
        messages.append(ToolMessage(record.output, tool_call_id=call["id"], ...))
```

- `bind_tools` le "enseña" las tools al LLM.
- Si la respuesta trae `tool_calls`, se ejecutan y su resultado vuelve como `ToolMessage`, con el mismo `tool_call_id` para que el LLM sepa a qué llamada corresponde cada resultado.
- **Tope:** como máximo 3 rondas de tools y una llamada final. Un LLM que pide tools sin parar no puede gastar llamadas para siempre.
- **Respuestas inútiles:** si el LLM manda una llamada con JSON roto (`invalid_tool_calls`) o una respuesta vacía, el ciclo no la presenta como respuesta buena. Devuelve `completed=False` con un mensaje genérico ("No pude completar la respuesta...") y deja el motivo en el log. Reintentar es trabajo de la fase 4.
- La respuesta sale de `response.text`, no de `.content`. Gemini 3 devuelve el contenido como una lista de bloques, y `.text` junta solo el texto.
- El `AIMessage` original se guarda tal cual en el historial, porque Gemini 3 trae ahí unas "firmas de pensamiento" que necesita recibir de vuelta en el siguiente turno.

### 5. El composition root

`wiring.py` arma todo con la configuración: el modelo de precio, los 54 mil anuncios (`load_all_listings`) y el modelo de chat. Es el único lugar que conoce las clases concretas.

## Por qué se eligió así

- **La lógica de las tools no importa LangChain** (lo verifica `import-linter`). En la fase 5, el servidor MCP va a reutilizar exactamente las mismas funciones. Solo `langchain_tools.py` es "pegamento" para LangChain.
- **Errores estructurados en lugar de excepciones:** si la tool lanzara una excepción, la conversación se cortaría. Con un `ToolError`, el LLM puede decir "el año 1850 no es válido" o "el modelo de precio no está disponible", que es el "no sé antes que inventar" de la spec.
- **Búsqueda en memoria y no en una base de datos:** 54 mil anuncios ocupan unos 100 MB y una búsqueda tarda unos 35 ms. Una base de datos o un puerto `ListingsRepository` serían capas sin beneficio hoy (KISS).
- **Un ciclo mínimo y no LangGraph todavía:** la fase 2 tiene que demostrar function calling completo (ejecutar la tool y devolverle el resultado al LLM). El agente con grafo, memoria y respaldo entre proveedores es de la fase 4.
- **Nemotron y no DeepSeek:** NVIDIA retiró el endpoint gratuito de DeepSeek. Lo que la vacante pide es NVIDIA NIM (la API y el cliente), y eso no cambia. Volver a DeepSeek es cambiar `NVIDIA_MODEL_ID`.
- **Gemini 3.5 Flash-Lite y no 3.8 Flash:** el día de la prueba, 3.8 respondía "high demand" (503). Flash-Lite es gratuito, estable y soporta tools. También es solo configuración.

**Lo que mostró la prueba en vivo** (mismas 6 preguntas): Gemini eligió bien las tools en 6 de 6. Nemotron, en 4 de 6: en dos preguntas pidió datos que no hacían falta en vez de llamar las tools. En la primera corrida además "convirtió" el precio a pesos, algo que la spec prohíbe. Por eso se agregó al prompt una regla explícita ("nunca conviertas monedas") y se documentaron las dos corridas. Con el razonamiento activado, Nemotron acierta las dos que falla, pero tarda hasta 23 s. Esa comparación es justo lo que medirá la fase 4.

## Arquitectura y principios en esta fase

| Principio | Dónde está | Por qué |
|---|---|---|
| **Puertos y adaptadores** | Puerto `get_chat_model()` en `providers/factory.py`; adaptadores `providers/nvidia_nim.py` y `providers/gemini.py` | El resto del código depende de `BaseChatModel`, no de un proveedor. |
| **SOLID O (abierto/cerrado)** | `_ADAPTER_MODULES` | Agregar OpenAI o Claude en la fase 6 = un módulo nuevo y una línea, sin tocar tools ni agente. |
| **SOLID D (inversión de dependencias)** | `estimate_price(price_model, ...)` y `search_similar_listings(listings, ...)` reciben sus dependencias; `wiring.build_tools` las inyecta | Por eso las pruebas usan `FakePriceModel` y anuncios en memoria, sin archivos ni red. |
| **SOLID L (sustitución)** | `data_note` depende de la moneda que devuelve el puerto, no de un supuesto | La tool dice la verdad con el baseline (USD) y con Radar (MXN). |
| **DRY** | `PriceEstimateResult` hereda de `PriceEstimate`; los resultados usan `CarListing`; un solo prompt en `agent/prompts.py`; `ProviderName` definido una vez en `config.py` | Cada regla vive en un solo lugar. |
| **DRY (tensión aceptada)** | `EstimatePriceInput` repite 6 nombres de campos de `CarFeatures` | Las descripciones para el LLM no deben ensuciar el esquema compartido con Radar. Una prueba verifica que no se separen. |
| **KISS** | Anuncios como `Sequence[CarListing]`, sin puerto ni base de datos; un ciclo de ~20 líneas | La spec no define un puerto de anuncios y con una sola implementación sería una capa vacía. |
| **YAGNI** | Sin LangGraph, memoria, reintentos ni respaldo entre proveedores; sin opción para el razonamiento; se quitó el historial de `ToolCallingResult` porque nadie lo usaba | Son de la fase 4 o no se necesitan hoy. |
| **Errores explícitos** | `ToolError`, `ProviderNotConfiguredError`, `ListingsNotAvailableError` | Cada error dice qué pasó y qué hacer. El LLM nunca ve un traceback. |
| **Configuración sobre código** | IDs de modelo, URL de NVIDIA, temperatura y umbrales de similares en `config.py`; `env_ignore_empty=True` | Cambiar de modelo es cambiar una variable. Una variable vacía (`NVIDIA_API_KEY=`) cuenta como no definida. |
| **Reglas verificadas** | 11 contratos de `import-linter` | Por ejemplo: solo `providers/nvidia_nim.py` importa el SDK de NVIDIA, y la lógica de las tools no importa LangChain. Se comprobó que cada contrato nuevo falla si se rompe. |

**Tensiones declaradas en el plan y aceptadas por el coordinador:** las tools dependen de `Sequence[CarListing]` y no de un puerto (gana KISS); 6 campos repetidos (decisión 5); y `agent/` nace con un ciclo mínimo antes de la fase 4, porque sin él no hay function calling completo.

## Preguntas de entrevista

**1. ¿Qué es function calling y quién ejecuta la función?**
Es darle al LLM una lista de funciones con nombre, descripción y un esquema JSON de sus argumentos. El LLM **no ejecuta nada**: responde con un mensaje que dice "llama a `estimate_price` con estos argumentos". Mi código valida los argumentos, ejecuta la función y le devuelve el resultado como un `ToolMessage` con el mismo `tool_call_id`. Después el LLM redacta la respuesta usando esos datos. Por eso los números que da el asistente salen de mi modelo de precio y no de la memoria del LLM.

**2. ¿Cómo evitas que el asistente invente precios?**
En tres capas. (1) El prompt lo prohíbe: cada número debe venir de una tool, y si falta un dato obligatorio lo pide. (2) Las tools nunca fallan "en silencio": devuelven un `ToolError` estructurado o `total_matches = 0`, y el prompt pide decirlo tal cual. (3) Lo verifiqué en vivo con preguntas trampa: una marca inventada ("Zentorno") y un auto sin datos ("¿cuánto vale mi Versa?"). Además encontré y documenté una limitación real: el baseline devuelve un precio aunque la marca no exista, y la búsqueda de similares es la que delata que no hay datos.

**3. ¿Cómo cambias de proveedor de LLM sin tocar el código?**
Todos los proveedores pasan por `get_chat_model(provider, settings)`, que devuelve un `BaseChatModel` de LangChain. Las tools y el ciclo solo usan esa interfaz (`bind_tools` e `invoke`). Cambiar de proveedor es cambiar `DEFAULT_PROVIDER`, y cambiar de modelo es cambiar `NVIDIA_MODEL_ID` o `GEMINI_MODEL_ID`. Eso pasó de verdad: NVIDIA retiró DeepSeek gratuito y se cambió a Nemotron sin reescribir nada del núcleo. Agregar un proveedor nuevo es un módulo adaptador y una línea en la factory.

**4. ¿Cómo pruebas algo que depende de un LLM sin internet ni llaves?**
Reemplazo los puertos, no la lógica. `FakeToolCallingModel` hereda de `BaseChatModel`, implementa `bind_tools` y responde con mensajes guionizados, algunos con `tool_calls`; además guarda lo que recibió en cada llamada. Así pruebo que la tool se ejecuta, que el resultado vuelve con el `tool_call_id` correcto, que un `ToolError` le llega al LLM y que el ciclo se detiene en 4 llamadas. Los SDK de NVIDIA y Gemini se reemplazan con `monkeypatch` para verificar con qué argumentos se construyen. Todo corre en CI sin red. La prueba en vivo es aparte (`scripts/ask.py`), porque es no determinista y necesita llaves.

**5. Nemotron eligió bien las tools en 4 de 6 preguntas y Gemini en 6 de 6. ¿Qué harías?**
Primero, no lo escondí: las dos corridas están documentadas, incluido el cambio de prompt que hice entre ellas. Después diagnostiqué: con el razonamiento ("thinking") activado, Nemotron acierta las dos que fallaba, pero tarda hasta 23 s en vez de 2 s. Eso es un *trade-off* de calidad contra latencia, y la decisión correcta se toma con datos, no con una impresión de 6 preguntas. Por eso la fase 4 compara los dos proveedores con 15 a 20 preguntas repetidas 3 veces y mide herramienta correcta, argumentos válidos, "no sé" correcto y latencia p50/p95. Con eso se elige el proveedor por defecto, y el otro queda como respaldo.
