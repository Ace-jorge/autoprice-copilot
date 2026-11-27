# Fase 6 — Siete proveedores de LLM detrás de una sola función

## Qué problema resuelve

Hasta la fase 5, el agente sabía hablar con dos LLM: **NVIDIA NIM** (Nemotron) y **Google Gemini**, los dos gratis y probados en vivo. Pero las empresas no usan siempre el mismo proveedor:

- una empresa que vive en AWS usa **Amazon Bedrock**;
- una que vive en Google Cloud usa **Vertex AI**;
- una que vive en Microsoft usa **Azure AI Foundry**;
- muchas llaman directo a **OpenAI** o a **Anthropic (Claude)**.

La vacante pide los siete. Esta fase agrega los cinco que faltaban como **adaptadores configurables**. Para cambiar de proveedor se cambia una variable de entorno (`DEFAULT_PROVIDER=bedrock`), no el código.

**Lo más importante para la entrevista:** estos cinco **nunca se llamaron en vivo**. Ninguno tiene un nivel gratuito sin tarjeta, y la regla del proyecto es costo cero. Se probaron **con mocks**, pero mocks serios: el SDK real de cada proveedor contra un servidor falso. Más abajo se explica qué demuestran esas pruebas y qué no.

## Cómo funciona, paso a paso

### 1. Una sola puerta: `get_chat_model`

Desde la fase 2, todo el proyecto pide su LLM a una sola función, `get_chat_model(provider, settings)`, que devuelve un `BaseChatModel` de LangChain. El agente no sabe ni le importa qué proveedor hay detrás. Esa función busca el módulo del proveedor en un diccionario (`providers/factory.py`):

```python
_ADAPTER_MODULES: dict[str, str] = {
    "nvidia_nim": "autoprice_copilot.providers.nvidia_nim",
    "gemini": "autoprice_copilot.providers.gemini",
    "openai": "autoprice_copilot.providers.openai",
    "anthropic": "autoprice_copilot.providers.anthropic",
    "bedrock": "autoprice_copilot.providers.bedrock",
    "vertex": "autoprice_copilot.providers.vertex",
    "azure_foundry": "autoprice_copilot.providers.azure_foundry",
}
```

**Agregar un proveedor fue esto: un módulo nuevo y una línea en el diccionario.** No se tocó ni una línea del agente ni de las herramientas. La fase 2 lo dejó preparado así a propósito.

El módulo se importa solo cuando se pide ese proveedor. Si usas Gemini, nunca se carga `boto3` (AWS) ni `azure`. Una prueba lo comprueba en un proceso aparte.

### 2. Cada adaptador es corto

Todos tienen la misma forma: leen su configuración, fallan con un mensaje claro si falta algo y construyen la clase del SDK. Por ejemplo, OpenAI (`providers/openai.py`):

```python
def build_chat_model(settings: Settings) -> ChatOpenAI:
    """Build ``ChatOpenAI`` with the model, key, temperature and timeout from settings."""
    api_key = required_setting(settings.openai_api_key, "OPENAI_API_KEY", PROVIDER)
    model_id = required_setting(settings.openai_model_id, "OPENAI_MODEL_ID", PROVIDER)
    return ChatOpenAI(
        model=model_id,
        api_key=api_key,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_RETRIES,
    )
```

Si falta `OPENAI_API_KEY`, la app no arranca y dice exactamente qué variable poner. El ID del modelo nunca está escrito en el código, porque los modelos cambian cada pocos meses.

### 3. El SDK no reintenta: reintenta el agente

Fíjate en `max_retries=SDK_MAX_RETRIES`, que vale `0`. Cada SDK trae sus propios reintentos escondidos, pero en la fase 4 el agente ya hace los suyos: espera, reintenta y **cuenta** cada error de límite de uso (429), porque la evaluación los reporta. Si el SDK reintentara por su cuenta, esos errores quedarían escondidos y la latencia saldría inflada. Por eso los siete adaptadores le piden al SDK **un solo intento**.

Ojo con un detalle que confunde: cada SDK cuenta distinto.

- OpenAI, Anthropic y Azure cuentan **reintentos**, así que `0` significa "un intento".
- El SDK de Google cuenta **intentos**, así que en Gemini y Vertex es `1`.
- En Bedrock, `0` se convierte en `total_max_attempts=1` de `botocore`.

Hay una prueba con la clase real de cada SDK que lo verifica.

### 4. Credenciales de nube: las pone la nube, no nosotros

OpenAI, Anthropic y Azure usan una **llave de API**, igual que NVIDIA y Gemini. Bedrock y Vertex son distintos: AWS y Google Cloud tienen muchas formas de autenticarse (perfiles, SSO, roles, cuentas de servicio), y sus SDK ya las saben buscar. En vez de copiar todo eso a nuestra configuración, el adaptador solo pide el modelo y la región (o el proyecto):

```python
def build_chat_model(settings: Settings) -> ChatBedrockConverse:
    """Build ``ChatBedrockConverse`` with the model, region, temperature and timeout."""
    model_id = required_setting(settings.bedrock_model_id, "BEDROCK_MODEL_ID", PROVIDER)
    region = required_setting(settings.aws_region, "AWS_REGION", PROVIDER)
    # langchain-aws puts the timeout (connect and read) and the retries in one botocore Config.
    return ChatBedrockConverse(
        model=model_id,
        region_name=region,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_RETRIES,
    )
```

**El costo de esta decisión:** si faltan las credenciales de AWS o de Google, no se nota al arrancar sino en la primera llamada. En ese caso el agente clasifica el error como "fatal" y responde con el proveedor de respaldo.

### 5. Vertex AI: el mismo SDK que Gemini, con otro "backend"

Lo esperable era usar el paquete `langchain-google-vertexai`. Al verificarlo antes de escribir el plan salieron dos problemas:

- **No se puede instalar junto con nuestro SDK de Gemini.** Uno pide `google-genai<2` y el otro `google-genai>=3.3`.
- **Su clase `ChatVertexAI` está marcada como obsoleta.** LangChain recomienda usar `ChatGoogleGenerativeAI` con `vertexai=True`.

Así que Vertex usa la misma clase que Gemini, apuntando a Google Cloud (`providers/vertex.py`):

```python
    return ChatGoogleGenerativeAI(
        model=model_id,
        vertexai=True,
        project=project,
        location=location,
        # Explicit on purpose: otherwise the SDK takes GOOGLE_API_KEY (the Gemini key) from
        # the environment and sends it to Vertex instead of using the cloud credentials.
        google_api_key=None,
        ...
    )
```

**Gemini y Vertex no son lo mismo**, aunque usen la misma clase. Gemini es la API para desarrolladores, con una llave y un nivel gratuito. Vertex AI es la plataforma empresarial de Google Cloud, con proyecto, permisos (IAM), región y facturación.

El `google_api_key=None` sale de algo que encontramos verificando: el SDK busca solo `GOOGLE_API_KEY` en el entorno. Sin esa línea, le mandaría la llave de Gemini a Vertex. Hay una prueba para eso.

### 6. Errores: Bedrock habla distinto

El agente decide qué hacer con un error según su tipo (fase 4): un 429 o un 5xx se reintentan, y lo demás pasa al respaldo. OpenAI, Anthropic y Azure ya lanzan los errores "tipados" de LangChain (`ModelRateLimitError` para un 429), así que funcionaron sin cambios. **Bedrock no:** lanza un `ClientError` de `botocore` con el código HTTP metido en un diccionario. Sin arreglo, un 429 de Bedrock se habría tratado como fatal.

El arreglo lee ese código paso a paso, sin importar `botocore`, para que el agente no cargue el SDK de AWS cuando no lo usa (`providers/errors.py`):

```python
def _botocore_status(error: BaseException) -> int | None:
    """``error.response["ResponseMetadata"]["HTTPStatusCode"]``, checked step by step."""
    response = getattr(error, "response", None)
    if not isinstance(response, dict):
        return None
    metadata = response.get("ResponseMetadata")
    if not isinstance(metadata, dict):
        return None
    status = metadata.get("HTTPStatusCode")
    return status if isinstance(status, int) else None
```

¿Por qué tanto cuidado? Esta función corre **dentro** del manejo de errores del agente. Si ella misma lanzara un error, el respaldo nunca se ejecutaría y el turno se caería. Un clasificador de errores nunca debe fallar.

### 7. Las pruebas "de cable": el SDK real contra un servidor falso

Hay dos niveles de pruebas:

1. **Pruebas del adaptador:** se reemplaza la clase del SDK por una que solo anota con qué argumentos la construyeron. Comprueban que pasamos el modelo, la llave, la región, el *timeout*, etc.
2. **Pruebas de cable** (`tests/test_providers_wire.py`): el adaptador construye el modelo con el SDK **real**, y lo único falso es la API del proveedor. Para OpenAI, Anthropic y Azure es un transporte HTTP falso (`MockTransport`); para Bedrock es el `Stubber` de `botocore`. Luego un agente real responde una pregunta:

```python
fake = FakeProvider([ToolCallReply(ESTIMATE_PRICE_TOOL_NAME, CAMRY), TextReply(FINAL_TEXT)])
model = serve(monkeypatch, provider, fake)

answer = ask(provider, model, tools, RecordingSleep())
```

El servidor falso contesta primero "llama a `estimate_price`" en el formato propio de cada proveedor. OpenAI usa `tool_calls`, Anthropic un bloque `tool_use` y Bedrock `toolUse`. Después contesta un texto final. La prueba revisa tres cosas: que el SDK mandó nuestras tres herramientas, que entendió la llamada y que devolvió el resultado de la herramienta en el formato correcto. Otra prueba manda un 429 y revisa que el agente esperó y reintentó.

**Estas pruebas sí pueden fallar.** Se comprobó rompiendo el código a propósito:

- con el SDK de OpenAI reintentando solo, falló la prueba del 429;
- con Bedrock en otra región, falló la de la región;
- sin la regla de `botocore`, el 429 de Bedrock terminó en "no puedo conectarme".

Y **ninguna prueba sale a internet.** Los SDK de AWS y de Google, si no encuentran credenciales, pueden ir a buscarlas a servicios de red (los servidores de "metadatos" de la nube). Las pruebas los apagan y además bloquean los *sockets*: cualquier intento de conexión hace fallar la prueba.

Vertex no tiene prueba de cable, porque su capa HTTP es el mismo SDK que Gemini (probado en vivo) detrás de la autenticación de Google Cloud, y no encontré una forma oficial de simularla.

## Por qué se eligió así

- **Un módulo por proveedor, sin clase base.** Cada SDK pide cosas distintas: llave, región, proyecto o *endpoint*. Una clase base genérica escondería esas diferencias y sería más difícil de leer. Repetir 3 a 6 líneas por módulo es más claro (KISS).
- **Dependencias normales, no opcionales.** Pesan unos 115 MB, poco al lado de PyTorch. Como opcionales, un `uv sync` sin *extras* se saltaría en silencio las pruebas de estos adaptadores.
- **Una sola temperatura para todos.** Algunos modelos nuevos de Claude rechazan una temperatura distinta de 1, y la nuestra es 0 (la evaluación lo necesita). Se verificó que el error ocurre **al llamar** al modelo, no al arrancar, así que el agente pasa al respaldo. La guía recomienda un modelo que sí acepta temperatura 0.
- **Azure con `AzureAIOpenAIApiChatModel`.** Foundry hoy expone una API compatible con OpenAI (`/openai/v1`), y la clase anterior (`AzureAIChatCompletionsModel`) está obsoleta.
- **Una guía honesta (`docs/PROVIDERS.md`).** Para cada proveedor dice qué cuenta necesita, qué variables poner, cómo conseguir credenciales y qué restricciones conoce. Los IDs de modelo de ejemplo dicen la fecha en que se revisaron y "no probado en vivo". Donde no pude confirmar un ID (Bedrock, Vertex), no puse ninguno.
- **Advertencia sobre `ANTHROPIC_API_KEY`.** Claude Code usa esa misma variable si la encuentra en la terminal, y cobra a esa llave en vez de a la suscripción. Por eso va solo en `.env`, que `uv run --env-file` carga solo para nuestro proceso.

## Arquitectura y principios en esta fase

| Principio | Dónde está | Por qué |
|---|---|---|
| **Abierto/cerrado (O)** | `_ADAPTER_MODULES` en `providers/factory.py` | Cinco proveedores nuevos sin modificar `tools/`, `agent/` ni `wiring.py`. Las pruebas del agente, de MCP y de la evaluación no cambiaron, y esa es la evidencia. |
| **Inversión de dependencias (D)** | El agente depende de `BaseChatModel`, no de `ChatOpenAI` ni de `ChatBedrockConverse` | Cualquier proveedor entra por el mismo puerto. |
| **Sustitución de Liskov (L)** | Los siete devuelven un `BaseChatModel` con un solo intento y errores que el clasificador entiende | El agente reintenta y pasa al respaldo igual con cualquiera; las pruebas de cable lo demuestran con el SDK real. |
| **Configuración sobre código** | Doce variables nuevas en `config.py`, vacías en `.env.example`; `Settings.model_id(provider)` | Ningún modelo, región ni proyecto está escrito en el código. |
| **KISS / YAGNI** | Sin clase base de proveedores, sin credenciales de nube en nuestra configuración, sin `ANTHROPIC_TEMPERATURE` | Lo mínimo que funciona; los SDK de nube ya saben buscar credenciales. |
| **Errores explícitos** | `_botocore_status` en `providers/errors.py` | Un 429 de Bedrock se reintenta como el de cualquier otro proveedor, y una forma inesperada nunca rompe el respaldo. |
| **Reglas verificadas** | 4 contratos nuevos de `import-linter` (cada SDK solo en su adaptador) y 3 ajustados | Se rompió cada contrato a propósito para ver que lo detecta. |

**Tensiones declaradas:**

- `langchain_google_genai` queda en **dos** adaptadores (Gemini y Vertex), no en uno.
- No se usa `langchain_google_vertexai`, aunque `docs/PROYECTO.md` lo menciona en la lista de librerías confinadas. Actualizar esa lista lo decide el dueño del proyecto.
- En Bedrock y Vertex, la falta de credenciales aparece en la primera llamada, no al arrancar.

## Preguntas de entrevista

**1. ¿Cómo agregaste cinco proveedores de LLM sin tocar el agente?**
Desde la fase 2, el agente pide su modelo a una sola función, `get_chat_model`, que devuelve un `BaseChatModel` de LangChain: es el "puerto". Cada proveedor es un "adaptador": un módulo con una función `build_chat_model(settings)`. Agregar uno fue escribir ese módulo y una línea en un diccionario. La prueba de que no toqué nada más: las pruebas del agente, del servidor MCP y de la evaluación no cambiaron, y `import-linter` verifica que el agente no importa ningún proveedor concreto.

**2. Si nunca los llamaste en vivo, ¿qué garantizan tus pruebas?**
Garantizan lo que controla mi código. Primero, que cada adaptador construye el SDK con la configuración correcta. Segundo, que los errores de cada SDK se clasifican bien (un 429 se reintenta, un 401 pasa al respaldo). Tercero, que el SDK real manda mis herramientas, entiende la llamada a herramienta en el formato de cada proveedor y devuelve el resultado: eso lo hacen las pruebas de cable, con un servidor HTTP falso o el `Stubber` de `botocore`. No garantizan que un ID de modelo exista o esté habilitado en una cuenta o región. Eso lo digo así en el README, y si falla en la vida real, el agente responde con el proveedor de respaldo.

**3. ¿Por qué desactivaste los reintentos de los SDK?**
Porque el agente ya reintenta con espera exponencial y registra cada intento: la evaluación reporta cuántos errores de límite de uso hubo, aunque un reintento haya funcionado. Si el SDK reintentara por dentro, esos errores no se verían y la latencia medida incluiría esperas escondidas. El detalle es que cada SDK cuenta distinto: OpenAI y Anthropic cuentan reintentos (0), Google cuenta intentos (1) y Bedrock lo traduce a `total_max_attempts=1`. Lo verifiqué con la clase real de cada uno.

**4. ¿Por qué Vertex AI no usa `langchain-google-vertexai`?**
Lo verifiqué antes de escribir código: ese paquete pide `google-genai<2` y el de Gemini pide `>=3.3`, así que no se pueden instalar juntos. Además, LangChain marcó `ChatVertexAI` como obsoleto y recomienda `ChatGoogleGenerativeAI` con `vertexai=True`. Es el backend real de Vertex AI, con proyecto, IAM y región, así que no es un atajo. Al probarlo encontré que el SDK toma solo la `GOOGLE_API_KEY` del entorno, que es la llave de Gemini, así que la desactivo explícitamente.

**5. ¿Qué te encontraste que no esperabas?**
Tres cosas. Primero, los errores de Bedrock: un 429 llega como `ClientError` de `botocore`, sin el tipo común de LangChain, y el agente lo habría tratado como fatal. Lo arreglé leyendo el código HTTP con cuidado, porque esa función corre dentro del manejo de errores y nunca debe fallar. Segundo, algunos modelos nuevos de Claude rechazan temperatura 0, y comprobé que el error ocurre al llamar, no al arrancar, así que el agente pasa al respaldo. Tercero, los SDK de nube pueden salir a internet a buscar credenciales aunque no hagas ninguna llamada, así que las pruebas apagan esa búsqueda y bloquean la red para demostrar que corren sin internet.
