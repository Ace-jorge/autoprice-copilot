# Fase 7 — Entregar el proyecto: API, demo web, Docker y README final

## Qué problema resuelve

Hasta la fase 6, el agente ya hacía todo: estimaba precios, buscaba anuncios parecidos, citaba documentos, decía "no sé", recordaba la conversación y cambiaba de proveedor si uno fallaba. Pero solo se podía usar desde un script en la terminal (`scripts/ask.py`) o desde Claude Code por MCP.

Un reclutador o un equipo de producto no va a abrir una terminal para probarlo. Esta fase **entrega** el proyecto, es decir, lo deja listo para que otros lo usen:

- una **API HTTP** con FastAPI (`POST /chat`), que es como otros programas (una app móvil, un sitio web, otro servicio) le hablarían al agente;
- una **demo web** con Streamlit, un chat en español que se abre en el navegador;
- una **imagen de Docker**, para que cualquiera la levante con dos comandos sin instalar Python ni `uv`;
- el **README final**, con diagramas, la tabla de qué se probó en vivo y qué con mocks, los resultados de la evaluación y un GIF de la demo.

**Lo más importante para la entrevista:** no se tocó ni una línea del agente, de las herramientas, de los proveedores ni de `wiring.py`. Las dos entradas nuevas solo **usan** lo que ya existía (`build_agent` y `CopilotAgent.ask`). Es la prueba de que las capas del proyecto estaban bien separadas.

## Cómo funciona, paso a paso

### 1. La API: una pregunta entra, una respuesta sale

`src/autoprice_copilot/api/app.py` define lo que la API recibe y lo que devuelve con modelos de Pydantic. FastAPI los usa para validar la petición y para generar la documentación automática en `/docs`:

```python
class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Question            # de 1 a 2,000 caracteres, sin espacios sobrantes
    session_id: SessionId | None = None   # solo letras, dígitos, _ y -, máximo 64
```

Si alguien manda una pregunta vacía, de 5,000 caracteres o un `session_id` raro como `../x`, FastAPI responde **422** sin llegar al agente. El `session_id` es la llave de la memoria del agente, así que conviene que sea corto y simple.

El endpoint es muy corto:

```python
@router.post("/chat")
def chat(request: ChatRequest, agent: Agent) -> ChatResponse:
    session_id = request.session_id or uuid.uuid4().hex
    return to_chat_response(agent.ask(request.question, session_id), session_id)
```

- Si no llega `session_id`, se inventa uno y se devuelve. El cliente lo manda de vuelta para seguir la misma conversación. **La memoria ya existía** desde la fase 4 (el checkpointer de LangGraph guarda los mensajes por `thread_id`); la API solo le pasa el id.
- Es un `def` normal, no `async def`. El agente se queda esperando al LLM (eso "bloquea"), y FastAPI corre los `def` en un grupo de hilos (*thread pool*). Así, una pregunta lenta no congela al servidor para los demás.

### 2. Lo que la API **no** devuelve

`AgentAnswer` (la respuesta interna del agente) trae mucha información: cada intento con cada proveedor y su mensaje de error, la salida cruda de cada herramienta, los argumentos que el LLM mandó mal escritos... Eso sirve para la evaluación, pero no se le debe mostrar a un cliente externo: un mensaje de error de un proveedor puede traer detalles internos.

Por eso la API tiene **su propio modelo público**, `ChatResponse`, y una función que copia solo lo que se puede mostrar:

```python
def to_chat_response(answer: AgentAnswer, session_id: str) -> ChatResponse:
    return ChatResponse(
        session_id=session_id,
        answer=answer.answer,
        status=answer.status,
        completed=answer.completed,
        provider=answer.provider,
        sources=answer.sources,
        tool_calls=[
            ToolCallSummary(name=call.name, arguments=call.arguments) for call in answer.tool_calls
        ],
    )
```

Un detalle que encontró el revisor: si el LLM manda una llamada a herramienta mal formada (y luego se corrige), esa llamada no tiene argumentos y a veces ni nombre. Por eso `ToolCallSummary` acepta `None` en los dos campos. Si no, una respuesta buena terminaría en un error 500.

### 3. Un turno fallido sigue siendo HTTP 200

Si todos los proveedores fallan, el agente no explota: responde "Ahora no puedo conectarme con el modelo de lenguaje..." y marca el turno como `providers_failed`. La API lo devuelve con **200**, `completed: false` y ese mensaje.

¿Por qué no un 503 ("servicio no disponible")? Porque la petición sí funcionó: el turno se guardó en la sesión y el texto tiene sentido para mostrárselo al usuario. El campo `status` le dice al cliente exactamente qué pasó (`answered`, `no_docs`, `incomplete` o `providers_failed`). Un error **inesperado** (un bug) sí es un 500, y la respuesta no trae el mensaje ni el *traceback*: eso solo queda en el log del servidor. Hay una prueba que lo revisa.

### 4. El agente se construye una sola vez: *lifespan* + *factory*

Construir el agente tarda entre 20 segundos y un minuto: carga PyTorch, el modelo de embeddings, los anuncios, el modelo de precio y el índice de Chroma. No se puede hacer en cada petición (y además se perdería la memoria entre turnos). Tampoco conviene hacerlo al importar el módulo: las pruebas no podrían usar un agente falso.

La solución es pasarle a la app una **función que construye el agente** (una *factory*) y llamarla en el *lifespan*, el bloque que FastAPI corre una vez al arrancar:

```python
def create_app(agent_factory: AgentFactory) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.agent = agent_factory()
        yield
    ...
```

- En producción, `api/main.py` le pasa la factory real: `create_app(lambda: build_agent(Settings()))`. Es el **único** archivo de la API que importa `wiring`.
- En las pruebas, se le pasa una factory que devuelve un agente con modelos de chat falsos. Sin red, sin llaves, sin PyTorch.
- Si falta algo (una llave, los datos, el índice), la factory lanza el error y **el servidor no arranca**. Es la misma regla que el servidor MCP de la fase 5: nunca atender peticiones a medio construir.

Se corre con `uvicorn --factory autoprice_copilot.api.main:build_app`.

### 5. La demo de Streamlit

`app/streamlit_app.py` es un chat. Streamlit vuelve a ejecutar el script completo cada vez que el usuario hace algo, así que hay dos trucos:

```python
@st.cache_resource(show_spinner=LOADING_MESSAGE)
def load_agent() -> CopilotAgent:
    return wiring.build_agent(Settings())
```

- `st.cache_resource` guarda el agente: se construye **una vez por proceso** y lo comparten todas las pestañas.
- `st.session_state` guarda, **por pestaña**, su `session_id` y sus turnos. Por eso dos personas no mezclan sus conversaciones, aunque usen el mismo agente.

Streamlit **no** llama a la API: arma el agente en su propio proceso. Así basta con un contenedor y un comando, en vez de dos servicios que se hablan por HTTP. En la especificación, `app/` y `api/` son dos puntos de entrada al mismo nivel.

Otro detalle: Streamlit interpreta `$...$` como fórmulas matemáticas (LaTeX). Una respuesta como "entre $18,000 y $22,000" saldría como una fórmula rara, así que el texto se escapa (`\$`) antes de mostrarlo.

### 6. Docker: los datos van adentro, las llaves no

El `Dockerfile` hace todo en el build:

```dockerfile
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project   # dependencias (capa pesada, se reutiliza)
...
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data /app/.cache \
    && chown appuser:appuser /app/data /app/.cache
USER appuser
RUN python scripts/download_data.py \
    && python scripts/train_price_model.py \
    && python scripts/build_index.py \
    && rm -rf /tmp/hf_datasets "$HF_HOME"/hub/datasets--*
ENV HF_HUB_OFFLINE=1
```

- **Capas:** Docker guarda cada paso como una "capa". Las dependencias (unos 2.5 GB) se instalan antes de copiar el código, así que cambiar el código no obliga a reinstalarlas. La caché de descargas de `uv` va en un *cache mount* de BuildKit, que no entra a la imagen: en el primer build sí entraba y la imagen pesaba 6.6 GB; ahora pesa 4.15 GB.
- **Datos adentro:** la imagen trae los anuncios, el modelo de precio, el índice y el modelo de embeddings. Así `docker run` funciona solo, sin que el usuario tenga que correr tres scripts. Los datos siguen **sin entrar a git** (la regla del proyecto): se descargan durante el build.
- **Usuario sin root:** el contenedor no corre como administrador. Los scripts corren ya con ese usuario, para que sea dueño de `data/` (Chroma abre su archivo SQLite para escribir) y de la caché del modelo. Esto lo encontró el revisor: con los scripts como root, el contenedor no habría podido abrir el índice.
- **Sin internet después del build:** `HF_HUB_OFFLINE=1` se pone al final; si se pusiera antes, las descargas del build fallarían.
- **Llaves solo al correr:** `docker run --env-file .env ...`. `.dockerignore` deja `.env` fuera de lo que se manda a Docker, y una prueba (`tests/test_dockerignore.py`) revisa que siga así. Una llave dentro de una imagen se queda ahí para siempre, aunque luego se borre el archivo.
- **`HEALTHCHECK`:** Docker llama a `GET /health` cada 30 s. Ese endpoint no llama al LLM (no gasta cuota). La demo de Streamlit se corre con `--no-healthcheck`, porque en ese contenedor no hay nada escuchando en el puerto 8000.

### 7. Las reglas de dependencia también cubren las entradas nuevas

Los contratos de `import-linter` "encierran" cada librería en su módulo listando a **todos** los demás módulos que no la pueden importar. Un módulo nuevo que no esté en esas listas queda sin revisar: `api/` podría importar `chromadb` y CI seguiría verde. El revisor lo encontró y era bloqueante.

Ahora `api` y `app` están en los 13 contratos de librerías, y hay contratos nuevos: los tres puntos de entrada (`api`, `mcp_server`, `app`) no se importan entre sí, `fastapi` solo en `api`, `streamlit` solo en `app`, y nada del paquete importa `api` ni `app`. Como `app/` vive fuera de `src/`, se convirtió en un segundo paquete raíz (`root_packages = ["autoprice_copilot", "app"]`) para que `import-linter` lo vea. Cada contrato nuevo se rompió una vez a propósito para comprobar que de verdad detecta la violación.

### 8. El issue #7 se queda abierto

El servidor MCP tarda de 22 a 58 s (depende de qué tan ocupada esté la máquina) en arrancar, y Claude Code espera 30 s por defecto. Claude Code tiene una variable para esperar más, `MCP_TIMEOUT`. En esta fase se probó en vivo: con `MCP_TIMEOUT=60000`, las 6 corridas de Claude Code conectaron (de 21.8 a 58.0 s; 4 de ellas habrían fallado con el límite de 30 s), usaron las herramientas, citaron los documentos y dijeron "no sé" cuando correspondía. En el README se recomienda `120000`, porque 58 s quedó muy cerca de 60.

Pero esa variable es una solución del lado del **cliente**: el arranque sigue tardando lo mismo. La solución de fondo sería anunciar las herramientas primero y cargar lo pesado después, y eso rompe una decisión de la fase 5 (fallar al arrancar si falta algo, en vez de fallar en la primera pregunta). Por eso el issue se queda abierto, con la solución temporal documentada. En una entrevista es mejor decir "conozco la limitación, esta es la solución temporal y esta es la razón para no arreglarla todavía" que cerrar el issue sin haberlo arreglado.

## Por qué se eligió así

| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Modelo público `ChatResponse` | Devolver `AgentAnswer` tal cual | Expondría errores internos de los proveedores y la salida cruda de las herramientas |
| Turno fallido = 200 con `status` | 503 | La petición funcionó y el turno quedó en la memoria; `status` dice exactamente qué pasó |
| Agente construido en el *lifespan* con una *factory* | Construirlo al importar o en cada petición | Al importar, las pruebas no podrían usar un agente falso; en cada petición, decenas de segundos por pregunta y sin memoria |
| Streamlit arma su propio agente | Streamlit como cliente de la API | Dos procesos, un segundo contenedor o `docker compose`, y más código de errores HTTP para la misma demo |
| Datos dentro de la imagen | Montar `data/` como volumen | Con volumen, el usuario necesitaría `uv` y correr tres scripts antes; se pierde el sentido de la imagen |
| No construir la imagen en CI | Un job de Docker en CI | Descargaría el dataset y el modelo en cada push, minutos de red para algo que ninguna prueba necesita |
| GIF con un script temporal de Playwright | Agregar Playwright al proyecto | El GIF se hace una vez; agregar una dependencia para eso es YAGNI |

## Arquitectura y principios en esta fase

| Principio | Dónde está | Por qué |
|---|---|---|
| **DRY** | `api/app.py` y `app/streamlit_app.py` llaman a `CopilotAgent.ask`; ninguno repite lógica del agente o de las herramientas | La especificación pide que cada herramienta exista una vez y la usen el agente, MCP y la API. Ahora son cuatro entradas sobre el mismo código |
| **Inversión de dependencias (D de SOLID)** | `create_app(agent_factory)` recibe la factory; solo `api/main.py` importa `wiring` | La API depende de `CopilotAgent`, no de cómo se construye. Por eso se prueba con un agente falso |
| **Abierto/cerrado (O de SOLID)** | Cero cambios en `tools/`, `agent/`, `providers/`, `wiring.py` | Agregar dos formas de entrar al sistema no obligó a modificar el sistema |
| **Separación de responsabilidades** | `api/` solo traduce HTTP ↔ agente; `app/` solo dibuja la página | La lógica vive en `tools/` y las decisiones en `agent/` |
| **Reglas de dependencia verificadas** | 8 contratos nuevos de `import-linter` y `api`/`app` en los 13 contratos de librerías | Una regla que no se revisa automáticamente se rompe sin que nadie lo note |
| **KISS** | Un solo `Dockerfile` sin *multi-stage*; host y puerto como opciones de `uvicorn`, no variables nuevas | Nadie necesita cambiarlos por entorno hoy |
| **YAGNI (con una excepción documentada)** | Sin autenticación, CORS, *streaming* ni varios workers. `GET /health` sí se agregó | `/health` no estaba en la especificación, pero el `HEALTHCHECK` de Docker lo necesita y no gasta cuota de LLM |

## Preguntas de entrevista

**1. ¿Por qué la API construye el agente una sola vez y cómo lo pruebas sin LLM?**
Porque construirlo tarda entre 20 s y un minuto (PyTorch, embeddings, índice) y guarda la memoria de las sesiones; si se construyera en cada petición, cada pregunta tardaría eso de más y se olvidaría la conversación. `create_app` recibe una *factory* y la llama en el *lifespan* de FastAPI, que corre una vez al arrancar. En las pruebas le paso una factory que devuelve el agente real con modelos de chat falsos, así que pruebo sesiones, validación, el "no sé" y los fallos de proveedor sin red ni llaves. Si la factory falla, el servidor no arranca, igual que el servidor MCP.

**2. ¿Por qué `/chat` devuelve 200 aunque el LLM haya fallado?**
Porque la petición HTTP sí se procesó: el agente respondió con un mensaje para el usuario y guardó el turno en la sesión. Lo que falló fue el proveedor, y eso lo dice el campo `status` (`providers_failed`) con `completed: false`. Un 503 obligaría al cliente a tratar un error como si fuera una respuesta con contenido. Los errores inesperados (bugs) sí son 500, sin detalles para el cliente.

**3. ¿Por qué metiste los datos dentro de la imagen de Docker pero no las llaves?**
Los datos son públicos (licencia `apache-2.0`) y son lo que hace que `docker run` funcione solo, sin que el usuario corra scripts antes. Se descargan durante el build, así que siguen fuera de git. Las llaves son secretas: una llave dentro de una imagen queda en sus capas para siempre y viaja con la imagen a donde se copie. Por eso entran solo al correr (`--env-file`), `.dockerignore` excluye `.env` y una prueba lo revisa.

**4. ¿Cómo evitas que la API o la demo rompan la arquitectura?**
Con `import-linter` en CI. Cada librería externa está "encerrada" en su adaptador y las entradas (`api`, `mcp_server`, `app`) no se importan entre sí. Al agregar `api` y `app`, tuve que meterlas en las listas de todos los contratos de librerías; si no, `api` podría importar `chromadb` sin que nada fallara. Rompí cada contrato nuevo a propósito para comprobar que lo detecta. `app/` vive fuera de `src/`, así que lo declaré como segundo paquete raíz para que también se revise.

**5. El servidor MCP tarda casi 30 s en arrancar. ¿Por qué no lo arreglaste?**
Porque el arreglo de fondo (anunciar las herramientas primero y cargar lo pesado después) cambia una decisión de diseño de la fase 5: fallar al arrancar si faltan datos, en vez de fallar en la primera pregunta del usuario. Esta fase era de entrega, no de rediseño. Probé en vivo la variable `MCP_TIMEOUT` de Claude Code, la documenté y dejé el issue #7 abierto con la causa medida (la mayor parte del tiempo es importar PyTorch y cargar el modelo de embeddings). Es una limitación conocida con una solución temporal, no un problema escondido.
