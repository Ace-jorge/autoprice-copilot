# Fase 5 — Servidor MCP: las mismas herramientas, ahora para cualquier asistente

## Qué problema resuelve

Hasta la fase 4, las tres herramientas del proyecto (`estimate_price`, `search_similar_listings` y `search_docs`) solo las podía usar **nuestro** agente. Si alguien quisiera usarlas desde Claude Code, desde un IDE o desde otro asistente, tendría que conocer nuestro código y escribir su propia integración.

**MCP (Model Context Protocol)** es un estándar abierto para eso. Un **servidor MCP** anuncia sus herramientas (nombre, descripción, qué parámetros recibe y qué devuelve), y cualquier **cliente MCP** las descubre y las llama sin saber nada del código detrás. Se parece a lo que USB hizo con los dispositivos: un solo conector para todo.

En esta fase, el proyecto tiene un servidor MCP que expone sus tres herramientas, y se probó con Claude Code como cliente.

### Function calling y MCP: ¿no es lo mismo?

Se parecen, pero resuelven cosas distintas:

| | Function calling (fase 2) | MCP (fase 5) |
|---|---|---|
| Qué es | Una función de la **API de un LLM**: le das una lista de herramientas y el modelo responde "llama a `estimate_price` con estos argumentos". | Un **protocolo entre programas**: un cliente descubre y llama a las herramientas de un servidor. |
| Quién ejecuta la herramienta | Tu propio código (nuestro agente) | El servidor MCP (nuestro proceso), cuando el cliente se lo pide |
| Quién escribe la respuesta final | Tu LLM (Gemini o Nemotron), dentro de tu agente | El LLM del **cliente** (Claude, en la prueba) |
| Para qué sirve | Que **tu** LLM use **tus** herramientas | Que **cualquier** asistente use **tus** herramientas |

Por dentro, el cliente MCP casi siempre usa function calling con su propio LLM: Claude Code convierte las herramientas que le anunció el servidor en herramientas de function calling para Claude. MCP es la capa que permite "enchufarlas" sin escribir código.

## Cómo funciona, paso a paso

### 1. El cliente lanza el servidor

El servidor usa **stdio**: el cliente lo arranca como subproceso y le habla por la entrada y la salida estándar, con mensajes JSON. Para agregarlo a Claude Code:

```powershell
claude mcp add --scope local autoprice -e HF_HUB_OFFLINE=1 -- uv --directory <ruta-al-repo> run python -m autoprice_copilot.mcp_server
```

El punto de entrada es corto. Arma las piezas y corre el servidor (`mcp_server/__main__.py`):

```python
def main() -> None:
    """Build the tools from the environment's settings and serve them over stdio."""
    logging.basicConfig(level=logging.WARNING, format=LOG_FORMAT, stream=sys.stderr)
    create_server(build_toolbox(Settings())).run("stdio")
```

Fíjate en `stream=sys.stderr`. En stdio, la **salida estándar es del protocolo**: un `print` cualquiera metería basura entre los mensajes JSON y rompería la conexión. Por eso los logs van a stderr.

**El servidor no necesita llaves de LLM.** Las herramientas son locales (el modelo de precio, los anuncios, los embeddings y Chroma), y el LLM lo pone el cliente.

### 2. Al conectarse, el cliente descubre las herramientas

El cliente pide la lista y recibe, por cada herramienta, su nombre, su descripción, el esquema JSON de sus parámetros, el esquema de lo que devuelve y unas **anotaciones**:

```python
# The tools change nothing, give the same output for the same input and stay on this machine.
READ_ONLY_TOOL = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)
```

Con ellas, el cliente sabe que llamarlas es seguro: no borran ni modifican nada y no salen a internet.

También recibe unas **instrucciones** del servidor (`MCP_SERVER_INSTRUCTIONS`, en `agent/prompts.py`): no convertir monedas, citar la fuente de cada fragmento, decir "no sé" si `found` es `false`, y otras reglas.

### 3. Cada herramienta reutiliza la lógica que ya existía

Esta es la idea central de la fase. El servidor **no reimplementa nada**: traduce de MCP a nuestro código. Así se registra `search_docs` (`mcp_server/server.py`):

```python
def _add_search_docs(server: MCPServer, toolbox: Toolbox) -> None:
    @server.tool(
        name=SEARCH_DOCS_TOOL_NAME, description=SEARCH_DOCS_DESCRIPTION, annotations=READ_ONLY_TOOL
    )
    def search_docs(
        query: Annotated[str, Field(description=QUERY_DESCRIPTION)],
    ) -> Annotated[CallToolResult, SearchDocsResult]:
        return _run(toolbox.search_docs, SearchDocsInput, {"query": query})
```

- El nombre y las descripciones son **las mismas constantes** que usa el agente (`tools/models.py`). Claude ve exactamente el mismo esquema que veían Gemini y Nemotron.
- `toolbox.search_docs` es la misma función de la fase 3, con el mismo umbral de "no sé".
- `Annotated[CallToolResult, SearchDocsResult]` le dice al SDK qué forma tiene la respuesta, y el SDK publica ese esquema de salida.

`MCPServer` es la API de alto nivel del SDK oficial `mcp`. En la versión 1 se llamaba **FastMCP**; en la versión 2 cambió de nombre, pero funciona igual: decoradores y esquemas que salen de los *type hints*.

### 4. Errores que el cliente entiende

`_run` valida los argumentos con el modelo de entrada que ya existía y traduce el resultado:

```python
def _run(
    tool: Callable[[InputT], BaseModel], input_model: type[InputT], arguments: dict[str, Any]
) -> CallToolResult:
    """Validate ``arguments`` with the tool's input model, run the tool and translate to MCP."""
    try:
        request = input_model(**arguments)
    except ValidationError as error:
        return _error_result(ToolError.from_validation_error(error))
    return _to_call_result(tool(request))
```

- **Si sale bien:** devuelve el JSON estructurado y el mismo texto JSON que lee nuestro agente.
- **Si falla** (modelo de precio no disponible, índice que falta, argumentos inválidos): devuelve `isError: true` con nuestro `error_code`. Así el LLM del cliente **sabe** que la herramienta falló y no confunde un error con una respuesta.
- **"No encontré nada"** (`found: false` o 0 anuncios) **no es un error**. Es una respuesta válida, y así se marca.

### 5. `Toolbox`: armar las herramientas una sola vez

El servidor necesita el modelo de precio, los anuncios y el buscador de documentos. Pero las reglas de arquitectura dicen que `mcp_server/` **no puede importar** `pricing/` ni `rag/`. Para eso está `Toolbox` (`tools/toolbox.py`), una caja con las dependencias de las herramientas:

```python
@dataclass(frozen=True, kw_only=True)
class Toolbox:
    """The three tools over injected ports. Each method only delegates to the tool's logic."""

    price_model: PriceModel
    listings: Sequence[CarListing]
    similar_listings_limit: int
    similar_listings_year_window: int
    retriever: Retriever
    docs_min_score: float
```

`wiring.build_toolbox(settings)` la arma con las piezas reales. Los dos "pegamentos" la reciben ya armada:

- `build_langchain_tools(toolbox)`, para el agente;
- `create_server(toolbox)`, para MCP.

En las pruebas se arma con piezas falsas.

## Por qué se eligió así

| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| SDK oficial `mcp` 2.x con `MCPServer` | `mcp<2`, que conserva el nombre FastMCP, o el paquete de terceros `fastmcp` | La spec pide el SDK oficial. Empezar en la versión vieja sería deuda desde el primer día. |
| Transporte stdio | HTTP o SSE | stdio es lo que usan los clientes locales: sin puertos ni autenticación. La API por red llega en la fase 7. |
| Solo las tres herramientas | Una herramienta `ask_copilot` que llame a nuestro agente | El cliente ya es un LLM: sería un LLM llamando a otro LLM, con nuestras llaves. |
| Parámetros planos con las descripciones compartidas | Un solo parámetro `request` con el modelo Pydantic | Con un solo parámetro, el esquema queda anidado y es distinto del de function calling. Una prueba compara los dos esquemas para que no se desalineen. |
| Errores con `isError: true` | Devolver el `ToolError` como resultado normal | El cliente no sabría que la herramienta falló. |
| `Toolbox` | Pasar seis parámetros y reexportar los puertos desde `tools/` | Reexportar sería esquivar la regla de dependencias, no cumplirla. |
| Probado con Claude Code y sin `.mcp.json` en el repo | Configuración `project` en el repo | Con `.mcp.json`, cada sesión de Claude Code en el repo cargaría el servidor, incluidas las de los agentes de desarrollo. |

### Lo que MCP no garantiza (y conviene decirlo en la entrevista)

En nuestro agente, **el código** agrega las fuentes y responde "no sé" cuando los documentos no cubren la pregunta. Por MCP, la respuesta la escribe **el LLM del cliente**, y nuestro código ni la ve. El servidor solo puede entregar los datos (fuentes con título, documento y sección, `found: false` con una nota) y pedir, con las instrucciones, que los use.

En la prueba en vivo, Claude citó bien, dijo "no sé" sin inventar la potencia del Countach y no convirtió a pesos. Pero eso fue un comportamiento observado, no una garantía.

### Lo que encontró la prueba en vivo

- **El arranque tarda ~30 s**, porque carga PyTorch, el modelo de embeddings, el baseline y Chroma. Claude Code espera **como máximo 30 s** a que un servidor MCP conecte, y el nuestro necesitó de 24 a 27 s cuando conectó. En 2 de 6 corridas de una sola pregunta (`claude -p`) se pasó de ese límite: los logs de MCP de Claude Code dicen `CONNECT_TIMEOUT ... timed out after 30000ms`. Sin herramientas, Claude respondió "autos parecidos" con modelos que él conoce, sin anuncios. Se reportó tal cual y queda pendiente bajar el tiempo de arranque.
- **"CX-5" encontró anuncios de "CX-30 2.5"**: el "5" de "2.5" coincide. Es un bug de la búsqueda de la fase 2 que MCP hizo visible. Claude lo notó y descartó esos anuncios. Quedó reportado para corregirse después.

## Arquitectura y principios en esta fase

| Principio | Dónde está | Por qué |
|---|---|---|
| **DRY** | `mcp_server/server.py` llama a `Toolbox`, que llama a las funciones de `tools/`. Nombres y descripciones salen de `tools/models.py`. | Una sola implementación de cada herramienta para el agente y para MCP. Si cambia una regla, cambia en los dos. |
| **Puertos y adaptadores (Abierto/cerrado)** | `mcp_server/` es una **entrada** nueva, igual que `agent/` | Se agregó una forma nueva de usar el proyecto sin modificar la lógica de las herramientas. |
| **Inversión de dependencias (D)** | `create_server(toolbox)` recibe todo por parámetro y `__main__.py` lo arma con `wiring` | Las pruebas usan piezas falsas, y el contrato "the MCP server module does not import wiring" lo garantiza. |
| **Responsabilidad única (S)** | `server.py` traduce a MCP, `__main__.py` compone y `tools/` decide | Cada archivo se prueba solo. |
| **KISS / YAGNI** | Solo stdio, solo tres herramientas, sin *resources* ni *prompts* MCP, sin carga perezosa | Lo mínimo que funciona y se puede defender. |
| **Errores explícitos** | `_error_result` con `isError: true` y `error_code`, sin *traceback* | El cliente entiende qué falló. |
| **Reglas verificadas** | 5 contratos nuevos de `import-linter`, uno de ellos estricto (`mcp_server.server` no llega a LangChain ni por cadenas indirectas) | Demuestra que la entrada MCP no depende de LangChain. Para eso se separó la lógica en la fase 2. Se rompió cada contrato a propósito para comprobar que detecta el error. |

**Tensión declarada:** los campos de cada herramienta se escriben dos veces (en el modelo Pydantic y en la firma MCP). Gana la claridad sobre generar firmas con "magia". La prueba `test_input_schemas_match_pydantic_input_models` evita que se desalineen.

## Preguntas de entrevista

**1. ¿Qué es MCP y en qué se diferencia de function calling?**
Function calling es una capacidad de la API de un LLM: le das herramientas y el modelo pide llamarlas, pero las ejecuta tu código. MCP es un protocolo entre programas: un servidor anuncia herramientas con su esquema y cualquier cliente MCP las descubre y las llama. En mi proyecto conviven los dos. El agente usa function calling con Gemini o Nemotron, y el servidor MCP expone **las mismas** herramientas para que Claude Code, por ejemplo, las use sin escribir integración. Por dentro, el cliente MCP usa function calling con su propio LLM.

**2. ¿Cómo evitaste duplicar la lógica entre el agente y el servidor MCP?**
Desde la fase 2 separé la lógica de las herramientas del "pegamento" de LangChain, y un contrato de `import-linter` impide que esa lógica importe LangChain. En la fase 5 agregué `Toolbox`, que junta las dependencias, y dos adaptadores delgados: uno para LangChain y otro para MCP. Hay pruebas que verifican que los dos devuelven el mismo JSON para la misma entrada y que los esquemas de parámetros coinciden.

**3. ¿Cómo maneja errores tu servidor MCP?**
Hay dos tipos. Los errores de negocio (modelo de precio no disponible, índice faltante, argumentos que no pasan las reglas del esquema) se devuelven como resultado con `isError: true` y un `error_code` del proyecto. Así el LLM del cliente sabe que falló y no inventa. Los errores de protocolo (un tipo equivocado, una herramienta que no existe) los rechaza el SDK, también con `isError: true` y sin *traceback*. Y "no encontré nada" no es un error: es una respuesta válida con una nota.

**4. ¿Qué garantías pierdes al exponer las herramientas por MCP?**
En el agente, las citas y el "no sé" de los documentos los pone el código, así que son garantías con prueba automática. Por MCP, la respuesta la escribe el LLM del cliente, así que solo puedo entregarle los datos (fuentes con título, documento y sección, `found: false`) y pedírselo con las instrucciones del servidor. En la prueba en vivo, Claude citó bien y dijo "no sé" sin inventar, pero lo reporto como comportamiento observado, no como garantía.

**5. ¿Qué problemas encontraste al probarlo en vivo?**
Dos. Primero, el servidor tarda ~30 s en arrancar porque carga PyTorch y el modelo de embeddings, y Claude Code solo espera 30 s a que un servidor conecte. En 2 de 6 corridas se pasó del límite y Claude respondió sin herramientas. Lo encontré en los logs de MCP de Claude Code y lo reporté en vez de esconderlo. La mejora natural es cargar el modelo de embeddings después de anunciar las herramientas. Segundo, la búsqueda de anuncios emparejó "CX-5" con "CX-30 2.5" porque el "5" de la cilindrada coincide. Es un bug de la fase 2 que solo apareció con preguntas nuevas. Por eso vale la pena probar con un cliente real y no solo con pruebas automáticas.
