# AutoPrice Copilot

Un asistente de IA para autos seminuevos, pensado para el mercado mexicano. Responde tres tipos de preguntas: cuánto vale un auto, qué anuncios se le parecen y qué revisar antes de comprarlo. Es la capa conversacional de AutoPrice Radar, un proyecto aparte de ML para valuación de autos, y un proyecto de portafolio para vacantes de AI Engineer.

![Demo: el chat de Streamlit respondiendo una pregunta de precio, una comparación, una duda con fuentes de los documentos y un "no sé"](docs/assets/demo.gif)

[Read in English](README.md)

**Stack:** Python · LLMs · Function Calling · RAG · Base de datos vectorial (ChromaDB) · Agentes de IA con LangGraph · MCP · NVIDIA NIM (Nemotron) y Google Gemini en vivo · OpenAI con mocks y una prueba manual en vivo · Anthropic Claude, Amazon Bedrock, Google Vertex AI y Azure AI Foundry con mocks · FastAPI · Streamlit · Docker.

## Qué hace

- **Tres herramientas, implementadas una sola vez** (`tools/`): `estimate_price` (un baseline de scikit-learn detrás de la interfaz `PriceModel`), `search_similar_listings` (anuncios reales de un dataset de Hugging Face) y `search_docs` (RAG sobre 27 documentos en español con embeddings locales y ChromaDB). Por debajo de un umbral de similitud calibrado, `search_docs` dice "no encontré" en vez de devolver coincidencias débiles.
- **Un agente en LangGraph** (`agent/`) elige las herramientas con function calling. Guarda memoria por sesión, reintenta con espera exponencial y pasa solo al otro proveedor de LLM si uno falla. Las citas las agrega el código, y cuando los documentos no cubren la pregunta, el propio código responde "no sé".
- **Siete proveedores de LLM detrás de una sola factory** (`providers/`): NVIDIA NIM y Gemini probados en vivo y comparados con una evaluación; OpenAI probado con mocks y una prueba manual en vivo; cuatro más probados solo con mocks.
- **Cuatro puntos de entrada sobre el mismo código:** una API HTTP (FastAPI), una demo web (Streamlit), un servidor MCP para clientes como Claude Code y un script de línea de comandos. Ninguno repite lógica.
- **Una imagen de Docker** con los datos, el modelo de precio y el índice de documentos construidos adentro, así que `docker build` y `docker run` son toda la demo.

**Sobre los datos:** datos de EE. UU. como proxy; esquema listo para datos mexicanos de AutoPrice Radar. Los precios están en USD y nunca se convierten a pesos. El dataset es [`vumichien/kagglex-cohort4`](https://huggingface.co/datasets/vumichien/kagglex-cohort4); su licencia (`apache-2.0`) es la que declara la ficha del dataset, y la ficha no documenta de dónde vienen los datos. Las marcas de dos palabras partidas ("Land" + "Rover ...") se reúnen y se descartan 645 filas inconsistentes (1.2 %) ([calidad de datos](docs/DATOS.md#data-quality-phase-10-issue-21)). Detalles, supuestos y métricas: [`docs/DATOS.md`](docs/DATOS.md).

**Sobre los documentos:** los 27 documentos en español de `data_docs/` (trámites de compra en México, inspección, mantenimiento, conceptos técnicos) son **de elaboración propia**, con fines de demostración: ningún dataset de reseñas o fichas de autos en Hugging Face tenía una licencia confiable. No incluyen fichas técnicas de modelos ni cifras, así que preguntas como "¿cuántos caballos tiene el modelo X?" se responden con "no sé".

## Arquitectura

Hexagonal ligera: las herramientas dependen solo de interfaces (puertos), y `wiring.py` es el único lugar que elige las implementaciones concretas (adaptadores). Las flechas son imports, y `import-linter` las revisa en CI (34 contratos).

```mermaid
flowchart TD
    subgraph entry["Puntos de entrada"]
        api["api/ (FastAPI)<br/>POST /chat"]
        app["app/streamlit_app.py<br/>(Streamlit)"]
        mcp["mcp_server/<br/>(MCP, stdio)"]
        cli["scripts/ask.py<br/>scripts/run_evals.py"]
    end
    wiring["wiring.py<br/>(raíz de composición)"]
    agent["agent/<br/>LangGraph: memoria, reintentos, respaldo, citas"]
    tools["tools/<br/>estimate_price · search_similar_listings · search_docs"]
    subgraph ports["Puertos"]
        pm["PriceModel"]
        ret["Retriever"]
        chat["get_chat_model()"]
    end
    subgraph adapters["Adaptadores"]
        baseline["BaselinePriceModel (scikit-learn)<br/>AutoPriceRadarModel (stub)"]
        chroma["ChromaRetriever<br/>(ChromaDB + embeddings locales)"]
        llms["NVIDIA NIM · Gemini (en vivo)<br/>OpenAI (mocks + prueba manual en vivo)<br/>Anthropic · Bedrock · Vertex AI · Azure AI Foundry (mocks)"]
    end
    api --> agent
    app --> agent
    cli --> agent
    mcp --> tools
    api -. arma con .-> wiring
    app -. arma con .-> wiring
    mcp -. arma con .-> wiring
    agent --> tools
    agent --> chat
    tools --> pm
    tools --> ret
    pm --- baseline
    ret --- chroma
    chat --- llms
```

El grafo del agente, dibujado a partir del grafo compilado real (`build_agent_graph(...).get_graph().draw_mermaid()`); las flechas punteadas son aristas condicionales:

```mermaid
graph TD;
	__start__([__start__])
	call_llm(call_llm)
	run_tools(run_tools)
	answer_no_docs(answer_no_docs)
	give_up(give_up)
	__end__([__end__])
	__start__ --> call_llm;
	call_llm -.-> __end__;
	call_llm -.-> give_up;
	call_llm -.-> run_tools;
	run_tools -.-> answer_no_docs;
	run_tools -.-> call_llm;
	answer_no_docs --> __end__;
	give_up --> __end__;
```

- `call_llm`: llama a los proveedores en orden (el de por defecto y luego el de respaldo), con reintentos.
- `run_tools`: ejecuta las herramientas que pidió el LLM y le devuelve sus resultados (o errores estructurados).
- `answer_no_docs`: el turno solo buscó en los documentos y no encontró nada, así que el código responde "no sé" sin volver a llamar al LLM.
- `give_up`: una respuesta del LLM que no se puede usar (por ejemplo, una llamada a herramienta sin id). Se quita de la memoria para que la sesión pueda seguir.

## Inicio rápido con Docker

Requiere Docker. El build descarga el dataset y el modelo de embeddings de Hugging Face (necesita internet, no necesita llaves), entrena el baseline y construye el índice: la primera vez tardó unos 20 minutos en una laptop con Windows y Docker Desktop (casi todo es instalar ~2.5 GB de dependencias de Python y exportar la imagen) y la imagen pesa 4.15 GB.

1. Copia `.env.example` a `.env` (guárdalo como UTF-8 **sin BOM**) y llena `NVIDIA_API_KEY` (build.nvidia.com) y `GOOGLE_API_KEY` (Google AI Studio). Usa cuentas gratuitas: sin método de pago en NVIDIA y un proyecto de Google **sin facturación**, para que un error nunca cueste dinero.
2. Construye y corre:

```bash
docker build -t autoprice-copilot .

# API en http://localhost:8000 (documentación OpenAPI en /docs)
docker run --rm -p 8000:8000 --env-file .env autoprice-copilot

# o la demo de Streamlit en http://localhost:8501
docker run --rm -p 8501:8501 --env-file .env --no-healthcheck autoprice-copilot \
  streamlit run app/streamlit_app.py --server.address 0.0.0.0
```

Las llaves entran al contenedor solo al correrlo (`--env-file`); `.dockerignore` deja `.env` fuera de la imagen. El contenedor corre con un usuario sin privilegios de root y no vuelve a conectarse a Hugging Face después del build (`HF_HUB_OFFLINE=1`). La API tarda alrededor de un minuto en arrancar (carga PyTorch, el modelo de embeddings, los anuncios y el índice); `docker ps` la muestra `healthy` cuando `/health` responde. El contenedor de Streamlit se corre con `--no-healthcheck` porque el chequeo de salud de la imagen llama al puerto de la API. `docker run --env-file` pasa los valores tal cual, con comillas incluidas, así que los valores de `.env` no deben ir entre comillas, y los prefijos de e5 (`EMBEDDING_QUERY_PREFIX`, `EMBEDDING_DOCUMENT_PREFIX`) no deben definirse.

## Instalación sin Docker

Requiere [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
```

Para correr las pruebas no se necesita ninguna llave. Después descarga los datos, entrena el baseline y construye el índice de documentos (necesita internet, no necesita llaves; la primera vez descarga el modelo de embeddings, unos 470 MB, a la caché de Hugging Face fuera del repo):

```bash
uv run python scripts/download_data.py
uv run python scripts/train_price_model.py
uv run python scripts/build_index.py
uv run python scripts/check_retrieval.py   # opcional: calibrar RAG_MIN_SCORE y comparar dos índices (docs/DATOS.md)
```

La configuración se lee solo de variables de entorno (ver `.env.example`). Para usar un archivo `.env` local: `uv run --env-file .env <comando>`. Si copiaste tu `.env` antes de la fase 4, puede que todavía diga `DEFAULT_PROVIDER=nvidia_nim`: tu `.env` manda sobre los valores por defecto del código. Si lo copiaste antes de la fase 8, borra sus líneas `EMBEDDING_QUERY_PREFIX` y `EMBEDDING_DOCUMENT_PREFIX`: los valores por defecto del código son los correctos, y los valores con comillas rompen la búsqueda en Docker (#13), así que ahora la app no arranca con ellos dentro de Docker.

## Preguntarle al agente

Si no eliges proveedor, responde `DEFAULT_PROVIDER` (Gemini, elegido por la evaluación) y, si falla, entra `FALLBACK_PROVIDER` (NVIDIA NIM).

### API HTTP (FastAPI)

```bash
uv run --env-file .env uvicorn --factory autoprice_copilot.api.main:build_app --port 8000
```

`POST /chat` recibe una pregunta y un `session_id` opcional. Sin él, el servidor empieza una conversación nueva y devuelve su id; mándalo de vuelta para seguir en la misma conversación (el agente la recuerda).

bash en Linux, macOS o WSL (Git Bash en Windows no manda los acentos en UTF-8; ahí usa el ejemplo de PowerShell):

```bash
curl -s http://localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"question": "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"}'
```

PowerShell:

```powershell
$body = @{ question = "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?" } | ConvertTo-Json
$first = Invoke-RestMethod -Method Post -Uri http://localhost:8000/chat -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
$first.answer
$body = @{ question = "¿Y si tuviera 120,000 km?"; session_id = $first.session_id } | ConvertTo-Json
(Invoke-RestMethod -Method Post -Uri http://localhost:8000/chat -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))).answer
```

La respuesta:

```json
{
  "session_id": "3f2c...",
  "answer": "... (con las fuentes al final cuando se usaron documentos)",
  "status": "answered",
  "completed": true,
  "provider": "gemini",
  "sources": [{"document_id": "...", "title": "...", "section": "...", "chunk_index": 0, "text": "...", "score": 0.89}],
  "tool_calls": [{"name": "estimate_price", "arguments": {"make": "Toyota", "model": "Camry", "...": "..."}}]
}
```

- `status` es `answered`, `no_docs` (el "no sé" que escribe el código), `incomplete` o `providers_failed`. Un turno que no se pudo responder sigue siendo HTTP 200, con `completed: false` y un mensaje para el usuario: la petición funcionó, el LLM no.
- Las preguntas miden de 1 a 2,000 caracteres y el `session_id` de 1 a 64 letras, dígitos, `_` o `-`; cualquier otra cosa es un 422.
- La respuesta nunca incluye mensajes de error de los proveedores ni la salida cruda de las herramientas.
- `GET /health` responde `{"status": "ok", "providers": [...]}` sin llamar al LLM.

### Demo web (Streamlit)

```bash
uv run --env-file .env streamlit run app/streamlit_app.py
```

Un chat en español. Cada pestaña del navegador es su propia conversación, "Nueva conversación" empieza otra, y "Detalles" debajo de cada respuesta muestra el proveedor, el estado y las herramientas que se llamaron con sus argumentos.

#### Publicar la demo en Streamlit Community Cloud

La demo puede correr gratis en [Streamlit Community Cloud](https://streamlit.io/cloud). El repositorio ya está preparado, pero la app todavía no está publicada, así que no hay enlace público.

1. Crea una app desde este repositorio con el archivo principal `app/streamlit_app.py`. En "Advanced settings" elige **Python 3.12**. Las dependencias salen de `uv.lock`: déjalo como el único archivo de dependencias (no agregues un `requirements.txt`).
2. Usa claves de cuentas **sin facturación activada** (el endpoint gratuito de NVIDIA NIM y el nivel gratuito de Gemini). Con la facturación activada, el uso por encima del nivel gratuito se puede cobrar, y el límite de preguntas de abajo no lo impide.
3. Pega los secretos en "Advanced settings" → "Secrets", en el nivel raíz (sin `[sección]`). Reemplaza cada `"..."`:

   ```toml
   GOOGLE_API_KEY = "..."
   GEMINI_MODEL_ID = "..."
   NVIDIA_API_KEY = "..."
   NVIDIA_MODEL_ID = "..."
   DEMO_BUILD_MISSING_DATA = true
   DEMO_QUESTION_LIMIT = 10
   ```

   Cada secreto del nivel raíz se vuelve una variable de entorno y pisa la que tenga el mismo nombre, igual que hace Streamlit. Para probarlo en local, el mismo contenido va en `.streamlit/secrets.toml`, que git y `.dockerignore` ya ignoran; nunca lo subas al repositorio.
4. El primer arranque descarga los anuncios, entrena el modelo de precios y construye el índice de documentos con los mismos scripts que el Dockerfile (unos 2 minutos en una laptop; más en el servidor gratuito). El servidor no garantiza que los archivos se conserven, así que puede repetirse después de un reinicio o de que la app se duerma (12 horas sin visitas). Si un script falla, la página dice cuál y los detalles quedan en el registro de la app.

**Qué hace y qué no hace el límite de preguntas:** `DEMO_QUESTION_LIMIT` cuenta las preguntas de una sesión del navegador, y "Nueva conversación" no lo reinicia. Recargar la página o abrir otro navegador empieza una cuenta nueva, así que solo frena el uso casual; no es un control de seguridad. El límite real de la cuota es el nivel gratuito de cada proveedor, con el respaldo al otro proveedor. Sin `DEMO_QUESTION_LIMIT` (en local o con Docker) no hay límite.

**Memoria:** el proceso de la app llegó a unos 1.5 GB en local (Windows, con los datos ya construidos). Community Cloud le da a cada app entre 690 MB y 2.7 GB y puede cambiarlo; si la app se pasa, el servidor la detiene y muestra su propia página de "resource limits".

### Línea de comandos

```bash
uv run --env-file .env python scripts/ask.py --provider nvidia_nim
uv run --env-file .env python scripts/ask.py --provider gemini --pause 10 "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
uv run --env-file .env python scripts/ask.py --chat
```

Sin pregunta corre un set fijo de preguntas y revisa qué herramientas eligió el LLM; con `--provider X` se usa solo X, sin respaldo.

## Proveedores de LLM

El agente funciona con cualquiera de siete proveedores, que se eligen con `DEFAULT_PROVIDER` / `FALLBACK_PROVIDER` o con `scripts/ask.py --provider <nombre>`. Agregar uno fue un módulo adaptador nuevo y una línea en la factory, sin tocar las herramientas ni el agente.

| Proveedor | `<nombre>` | Cómo se probó |
|---|---|---|
| NVIDIA NIM | `nvidia_nim` | **En vivo** |
| Google Gemini | `gemini` | **En vivo** |
| OpenAI | `openai` | Mocks, con pruebas de cable, más una prueba manual en vivo con `gpt-6-luna` |
| Anthropic Claude | `anthropic` | Mocks, con pruebas de cable |
| Amazon Bedrock | `bedrock` | Mocks, con pruebas de cable |
| Azure AI Foundry | `azure_foundry` | Mocks, con pruebas de cable |
| Google Vertex AI | `vertex` | Mocks, solo pruebas del adaptador (sin prueba de cable) |

Los últimos cuatro **nunca se llamaron en vivo**. OpenAI solo se llamó en vivo a mano, con un modelo (`gpt-6-luna`, 2026-12-31). Ninguno de estos cinco tiene un nivel gratuito sin método de pago. Sus variables, credenciales, modelos de ejemplo y restricciones conocidas están en [`docs/PROVIDERS.md`](docs/PROVIDERS.md) (en inglés).

## Servidor MCP

Las mismas tres herramientas también se exponen como un **servidor MCP (Model Context Protocol)**, para que cualquier cliente MCP (Claude Code, un IDE) las pueda usar. Está hecho con `MCPServer` (antes FastMCP) del SDK oficial de Python `mcp`, habla por **stdio** (el cliente lo lanza como subproceso) y corre el mismo código de herramientas que el agente: solo cambia el envoltorio. **No necesita llaves de LLM**: el LLM lo pone el cliente.

| Herramienta | Qué devuelve |
|---|---|
| `estimate_price` | Precio estimado, rango mínimo-máximo, moneda y una nota sobre los datos |
| `search_similar_listings` | Los anuncios más cercanos, el número de coincidencias y su precio mediano |
| `search_docs` | Fragmentos de documentos con `title`, `document_id` y `section` para citar, o `found: false` |

Los resultados salen como JSON estructurado con un esquema de salida publicado; los fallos de una herramienta salen con `isError: true` y el `error_code` del proyecto. Las tres herramientas están anotadas como de solo lectura.

**Por MCP, las citas y el "no sé" dependen del cliente.** En el agente, el código agrega las fuentes y responde "no sé" por su cuenta. Por MCP, la respuesta la escribe el LLM del cliente: el servidor le entrega los datos para hacerlo (fuentes, `found: false` con una nota) e instrucciones cortas al conectarse.

Después de descargar los datos, entrenar el baseline y construir el índice (ver "Instalación sin Docker"):

```bash
uv run python scripts/check_mcp_server.py   # lanza el servidor real por stdio y llama a cada herramienta, sin LLM
claude mcp add --scope local autoprice -e HF_HUB_OFFLINE=1 -- uv --directory <ruta-al-repo> run python -m autoprice_copilot.mcp_server
```

Luego abre Claude Code, revisa `/mcp` y pregunta, por ejemplo, "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?". `--scope local` guarda la configuración en tus ajustes de usuario, no en el repositorio.

**Abre Claude Code con un límite de conexión MCP más largo.** El servidor carga PyTorch, el modelo de embeddings, los anuncios y el índice de Chroma antes de responder, lo que tardó de 22 a 58 s en las pruebas en vivo, y Claude Code espera solo 30 s por defecto. Su variable `MCP_TIMEOUT` (en milisegundos) sube ese límite:

```bash
MCP_TIMEOUT=120000 claude              # bash
```

```powershell
$env:MCP_TIMEOUT = "120000"; claude    # PowerShell
```

Probado en vivo el 2026-11-27: con `MCP_TIMEOUT=60000`, 6 de 6 corridas de una sola pregunta (`claude -p`) conectaron, en 21.8 a 58.0 s (4 de ellas por encima de los 30 s por defecto). Usaron las herramientas, citaron los documentos, dijeron "no sé" cuando los documentos no tenían nada y dejaron los precios en USD. Una corrida más con `120000` conectó en 26.6 s; ese es el valor recomendado, porque 58 s quedó cerca de 60. Sin la variable, en la fase 5, 2 de 6 corridas llegaron al límite de 30 s y Claude respondió con lo que él sabe, sin anuncios. (#7)

## Evaluación: NVIDIA NIM vs Gemini

```bash
uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
uv run python scripts/run_evals.py --report
```

Los mismos 20 casos, el mismo prompt, temperatura configurada en 0 y 3 repeticiones por proveedor, cada proveedor solo (sin respaldo). La regla de decisión se escribió antes de correrla. Resumen (las tablas completas, la revisión manual y los ejemplos están en [`docs/EVALS.md`](docs/EVALS.md)):

| Métrica | Gemini `gemini-3.5-flash-lite` | NVIDIA NIM Nemotron |
|---|---|---|
| Herramienta correcta | 97 % | 88 % |
| Argumentos válidos | 100 % | 95 % |
| Cita cuando correspondía | 100 % | 80 % |
| "No sé" correcto (con revisión manual) | 97 % | 95 % |
| Consistencia en 3 repeticiones | 95 % | 90 % |
| Latencia p50 / p95 | 1.5 s / 2.4 s | 3.5 s / 7.3 s |
| Errores de límite de uso | 0 | 0 |

**Decisión:** Gemini queda por defecto y NVIDIA NIM de respaldo. En las corridas 2 a 4 Gemini ganó en calidad por más de 5 puntos; en la corrida 5, con la revisión manual, la diferencia es justo 5 puntos (96.7 % contra 91.7 %), el margen de empate de la regla, así que decide la latencia p95 (2.4 s contra 7.3 s), otra vez a favor de Gemini. Lo que los números no dicen: en un caso Nemotron inventó un año y un kilometraje ("el más nuevo" → 2024, 10 km; en las 3 repeticiones de las corridas 2 y 3, en 2 de 3 en la corrida 4 y en 1 de 3 en la corrida 5), y rechazó algunas preguntas de autos como "fuera de tema". Gemini 3.5 Flash-Lite ignora la temperatura, así que su consistencia no se midió en las mismas condiciones. La primera corrida encontró dos bugs de código: no se ejecutaban las herramientas cuyo nombre llegaba con un espacio al inicio (lo mandaba Gemini), y los nombres con acento como "Huracán" no encontraban anuncios. Se arreglaron los dos y la evaluación se repitió; la corrida 1 está archivada en `evals/results/run-1/`. La corrida 3 (fase 9) la repitió después de corregir el #6 ("CX-5" encontraba anuncios "CX-30 2.5"). La corrida 4 (fase 10) la repitió después de corregir los datos del #21 (marcas de dos palabras partidas, filas de otra marca): todas las estimaciones de precio cambiaron con el modelo reentrenado (mediana 5.8 %) y la decisión fue la misma. La tabla es la corrida 5 (fase 11, 2026-11-28), repetida en las mismas condiciones después de corregir el #20 (variantes de escritura como "CX5" / "CX-5"): ninguna de sus 24 llamadas a `search_similar_listings` cambia con la nueva regla de coincidencia, y el proveedor por defecto es el mismo. Las corridas 2 a 4 están archivadas en `evals/results/run-2/` a `run-4/`.

### Probado en vivo y con mocks

| Componente | Cómo se probó |
|---|---|
| NVIDIA NIM, `nvidia/nemotron-3.5-lightning-30b-a3b` | **En vivo**: 11 preguntas fijas, una conversación de 3 turnos y cinco corridas de la evaluación (60 turnos calificados cada una), 2026-11-25/26/27/28 |
| Google Gemini, `gemini-3.5-flash-lite` | **En vivo**: 11 preguntas fijas, una conversación de 3 turnos y cinco corridas de la evaluación (60 turnos calificados cada una), 2026-11-25/26/27/28 |
| Respaldo automático entre proveedores | **En vivo** en una prueba forzada: un ID de modelo de NVIDIA que no existe dio 404 y respondió Gemini. Todos los caminos de reintento y respaldo también se prueban con mocks |
| Embeddings `intfloat/multilingual-e5-small` + ChromaDB | **En vivo** (local): índice de los documentos reales y calibración del umbral con 20 preguntas; el mismo top-k comprobado en el host y dentro de la imagen de Docker |
| Herramientas, citas, agente LangGraph, memoria, reintentos y respaldo, factory de proveedores, métricas de la evaluación | Pruebas automáticas con modelos de chat falsos (que también pueden fallar a propósito), un `sleep` falso y clases de SDK falsas (sin red ni llaves) |
| Adaptador de Chroma en las pruebas | ChromaDB real en una carpeta temporal con embeddings falsos (sin descargar el modelo) |
| Servidor MCP | **En vivo con Claude Code como cliente** (5 preguntas, 2026-11-26; la solución con `MCP_TIMEOUT` en 7 corridas más, 2026-11-27) y con `scripts/check_mcp_server.py` por stdio sobre los datos reales. Las pruebas automáticas usan el cliente MCP real, en memoria y por un subproceso stdio, con dobles de prueba detrás de las herramientas. Las métricas de la evaluación de arriba son del agente, no de MCP |
| FastAPI (`POST /chat`, `GET /health`) | **En vivo**, en local con `uvicorn` y dentro del contenedor de Docker, con Gemini y NVIDIA NIM, incluido un segundo turno en la misma sesión (2026-11-26/27). Pruebas automáticas con `TestClient` sobre el agente real con modelos de chat falsos: sesiones, validación, proveedores que fallan, "no sé", detalles de error ocultos, errores de arranque |
| Demo de Streamlit | **En vivo**, en local y dentro del contenedor de Docker (el GIF de arriba). Pruebas automáticas con `AppTest` de Streamlit (sin navegador) sobre un agente falso |
| Streamlit Community Cloud | Preparado y probado con mocks; todavía no está publicado. `AppTest` cubre los secretos, la construcción de datos (con los scripts reemplazados por uno falso), su mensaje de error y el límite de preguntas. Los scripts reales y los LLM en vivo se corrieron una vez en local con un archivo de secretos temporal |
| Imagen de Docker | **Construida y corrida en local** (Docker Desktop en Windows, 2026-11-26/27): chequeo de salud, API y Streamlit. **No se construye en CI** (descargaría los datos y el modelo en cada build) |
| OpenAI | Mocks: las mismas pruebas del adaptador y de cable que la fila de abajo, más una prueba de cable de la Responses API. **Una prueba manual en vivo** del dueño del proyecto, solo con `gpt-6-luna` (2026-12-31 UTC, esfuerzo de razonamiento `none`, temperatura 0), con un cambio temporal equivalente al código actual, no con el código final |
| Anthropic, Amazon Bedrock, Azure AI Foundry | **Solo mocks, nunca en vivo.** Pruebas del adaptador y pruebas de cable: un turno del agente con el SDK real contra un servidor HTTP falso (el `Stubber` de botocore para Bedrock), que revisan los esquemas de herramientas enviados, la llamada a herramienta interpretada, el resultado devuelto y un 429 reintentado |
| Google Vertex AI | **Solo mocks, nunca en vivo.** Solo pruebas del adaptador, sin prueba de cable: es el mismo SDK que Gemini (probado en vivo) con su backend de Vertex AI |

- **Por qué Nemotron y no DeepSeek:** NVIDIA retiró el endpoint gratuito de DeepSeek. El modelo es solo `NVIDIA_MODEL_ID`, así que volver a DeepSeek no requiere cambiar código.
- **Por qué Gemini 3.5 Flash-Lite:** el día de la prueba `gemini-3.8-flash` respondía 503 ("high demand"). Flash-Lite es gratuito, estable y soporta function calling. La página de precios de Google muestra los precios de pago de `gemini-3.8-flash` "through December 31, 2026"; conviene revisar el free tier después de esa fecha.
- **Free tier de Gemini y tus datos:** en el free tier Google puede usar las preguntas para mejorar sus productos. No envíes datos personales.

## Problemas y limitaciones conocidos

- **#7:** el servidor MCP tarda de 22 a 58 s en arrancar, cerca del límite de conexión de 30 s que Claude Code usa por defecto. La solución temporal está arriba (`MCP_TIMEOUT`); la solución de fondo (anunciar las herramientas primero y cargar lo pesado después) se pospuso porque cambia la regla de "fallar al arrancar si falta algo".
- **#16:** el LLM reescribe la pregunta como la consulta de `search_docs`, y esa reescritura cambia entre corridas aun con temperatura 0, así que los fragmentos citados para la misma pregunta pueden variar (13 de 17 grupos de preguntas en la evaluación). Los fragmentos citados fueron pertinentes; el efecto es sobre la reproducibilidad.
- **#26:** `search_similar_listings` no encuentra un modelo que repite la marca en su nombre cuando la búsqueda deja la marca fuera: `model="3"` (marca Mazda) no encuentra ninguno de los anuncios "Mazda3 ..." del dataset, mientras que "Mazda 3" y "Mazda3" sí (286 anuncios de Mazda están escritos así). Las variantes de escritura como "CX5" / "CX-5" / "CX 5" coinciden desde la fase 11 (#20).
- **La memoria vive en el proceso.** La API y la demo de Streamlit guardan la memoria de cada sesión en memoria: se pierde al reiniciar y no se comparte entre procesos, por eso la API corre con un solo worker de uvicorn. Dos peticiones de la **misma** sesión al mismo tiempo podrían mezclarse; la demo es para un usuario.
- **El baseline devuelve un precio aunque la marca o el modelo no existan en los datos** (los trata como faltantes), así que `estimate_price` no puede avisarle al LLM que el auto es desconocido. `search_similar_listings` sí lo dice (`total_matches = 0`).
- **RAG:** cuando el agente buscó en los documentos y no encontró nada, el propio código responde "no sé". Pero el código no puede obligar al LLM a buscar: en la evaluación, Nemotron rechazó dos preguntas de autos como "fuera de tema" sin buscar (ver `docs/EVALS.md`).

## Documentos del proyecto

- [`docs/PROYECTO.md`](docs/PROYECTO.md): la especificación (restricciones, esquema, reglas de arquitectura, fases), en inglés.
- [`docs/DATOS.md`](docs/DATOS.md), [`docs/EVALS.md`](docs/EVALS.md), [`docs/PROVIDERS.md`](docs/PROVIDERS.md): datos, evaluación y configuración de proveedores.
- `docs/flujo/fase-N/`: cómo se planeó, revisó, decidió e implementó cada fase entre tres agentes (desarrollador, revisor y coordinador).
- `docs/explicaciones/fase-N.md`: una explicación en español sencillo de cada fase, escrita para el dueño del proyecto.

## Licencia

MIT, ver [`LICENSE`](LICENSE). El dataset (`vumichien/kagglex-cohort4`, `apache-2.0` según su ficha) y el modelo de embeddings (`intfloat/multilingual-e5-small`, MIT) conservan sus propias licencias; ver [`docs/DATOS.md`](docs/DATOS.md). Los documentos de `data_docs/` son de autoría propia.
