# Fase 12 — Preparar la demo de Streamlit para publicarla gratis

## Qué problema resuelve

La demo de Streamlit (fase 7) solo corría en tu computadora o dentro de Docker. Para el portafolio conviene un **enlace público**, que un reclutador pueda abrir sin instalar nada. Streamlit Community Cloud lo da gratis: conectas el repositorio de GitHub y él instala las dependencias y arranca `app/streamlit_app.py`. Era el issue #33.

Pero ese servidor no se parece a tu laptop:

| En tu laptop o en Docker | En Streamlit Community Cloud |
|---|---|
| Las llaves están en `.env` (`uv run --env-file .env`) | No hay `.env`: las llaves se pegan en un cuadro de "Secrets" |
| Los datos (anuncios, modelo de precios, índice de documentos) los creaste tú con los scripts, o los crea el Dockerfile | Nadie corre el Dockerfile: los datos no existen, y no se pueden subir a git (restricción 2) |
| El único usuario eres tú, con tus llaves | Cualquiera con el enlace puede gastar la cuota gratuita del LLM |

Esta fase resuelve esas tres diferencias **sin cambiar nada** de cómo corre en local o en Docker. La fase no publica la app: eso lo haces tú (hay que entrar con tu cuenta). Por eso el README todavía no tiene enlace; poner uno falso sería deshonesto.

## Cómo funciona, paso a paso

### 1. Los secretos se vuelven variables de entorno

`Settings` (en `config.py`) solo lee variables de entorno. Eso no cambia. Lo que cambia es que la app, antes de construir `Settings`, copia los secretos al entorno:

```python
def copy_secrets_to_environment() -> None:
    if not st.secrets.load_if_toml_exists():
        return
    for name, value in st.secrets.items():
        if isinstance(value, bool):
            os.environ[name] = "true" if value else "false"
        elif isinstance(value, str | int | float):
            os.environ[name] = str(value)
```

- Si no hay archivo de secretos (tu laptop, Docker), `load_if_toml_exists()` devuelve `False` y no se toca nada.
- Solo se copian los valores del **nivel raíz** del TOML. Lo que esté dentro de una `[sección]` se salta.
- `bool` se revisa **antes** que `int` porque en Python `True` también es un `int`. Si fuera al revés, `True` se copiaría como `"True"`, y lo correcto es `"true"`.
- Se llama una sola vez, como lo primero de `main()`, antes de que nada construya `Settings()`. Así la app y el límite de preguntas ven los mismos valores.

**¿Quién gana si la variable ya existía?** El secreto, porque es lo que Streamlit hace por su cuenta con los textos y números (lo revisamos en su código). Copiamos todo nosotros, booleanos incluidos, para tener **una sola regla explícita** y no depender de un detalle interno de Streamlit. El borrador anterior decía "gana el entorno", pero su `setdefault` nunca hacía nada: Streamlit ya había escrito la variable antes.

### 2. Los datos que faltan se construyen al arrancar

Con `DEMO_BUILD_MISSING_DATA = true`, la app revisa si faltan datos. Solo mira rutas, sin abrir nada:

```python
def data_is_missing(settings: Settings) -> bool:
    listings = settings.listings_dir.is_dir() and any(settings.listings_dir.glob("*.parquet"))
    index = settings.chroma_dir.is_dir() and any(settings.chroma_dir.iterdir())
    return not (listings and index and settings.price_model_path.is_file())
```

Si falta cualquiera de los tres, corre **los mismos scripts que el Dockerfile**, en el mismo orden, cada uno en su propio proceso:

```python
DATA_SCRIPTS = (
    "scripts/download_data.py",
    "scripts/train_price_model.py",
    "scripts/build_index.py",
)

def build_data() -> None:
    for script in DATA_SCRIPTS:
        try:
            subprocess.run([sys.executable, script], check=True, cwd=REPO_ROOT)
        except (subprocess.CalledProcessError, OSError) as error:
            raise DemoDataBuildError(script) from error
```

- `sys.executable` es el mismo Python de la app, con las mismas librerías instaladas.
- `cwd=REPO_ROOT`: las rutas por defecto (`data/listings`, etc.) son relativas a la raíz del repositorio.
- Los scripts heredan el entorno, **con los secretos ya copiados**, así que escriben justo donde la app va a leer.
- Si faltaba una sola cosa, igual se corren los tres. El modelo se entrena con los anuncios, y cada script sobrescribe lo que haya, así que un arranque que se quedó a medias se repara solo.

En mi laptop, el primer arranque tardó 129 s (descarga, entrenamiento e índice). El segundo, con los datos ya en disco, tardó 44 s y no corrió ningún script.

### 3. Una sola ruedita de "cargando" y un error claro

`load_agent()` tiene `@st.cache_resource`: corre **una vez por proceso**, y todas las pestañas comparten el agente. La construcción de datos va **dentro** de esa función, así que también ocurre una sola vez. Si dos visitantes llegan a la vez con el servidor frío, Streamlit hace esperar al segundo mientras el primero termina (lo comprobamos en su código: usa un candado por valor). El aviso de carga es el `show_spinner` del decorador, en español, y dice que la primera vez tarda unos minutos.

Si un script falla, `load_agent()` lanza `DemoDataBuildError` y `main()` lo convierte en un mensaje:

```python
try:
    agent = load_agent()
except DemoDataBuildError as error:
    st.error(BUILD_FAILED_MESSAGE.format(script=error.script))
    st.stop()
```

El mensaje dice qué script falló y que los detalles están en el registro del servidor. **No** muestra la salida de error del script, que podría traer rutas o detalles internos. Además, `st.cache_resource` no guarda las excepciones, así que al recargar la página se intenta de nuevo (útil si fue un corte de red).

### 4. Límite de preguntas por sesión

```python
def question_limit_reached(limit: int | None) -> bool:
    if "questions_asked" not in st.session_state:
        st.session_state.questions_asked = 0
    if limit is None or st.session_state.questions_asked < limit:
        return False
    st.info(LIMIT_MESSAGE.format(limit=limit))
    return True
```

- El contador vive en `st.session_state`, que es por pestaña del navegador.
- "Nueva conversación" reinicia la memoria del agente, pero **no** el contador.
- El contador sube cuando se envía la pregunta, antes de llamar al agente: si los proveedores fallan, la pregunta igual cuenta, porque igual gastó cuota.
- Al llegar al límite, la caja de texto se desactiva y aparece "Llegaste al límite de N preguntas de esta demo...".
- **Por defecto no hay límite** (`None`). En local y en Docker el usuario eres tú. En el servidor público lo pones en los secretos: `DEMO_QUESTION_LIMIT = 10`.

### 5. Que los secretos nunca se suban

- `.gitignore` ignora `.streamlit/secrets.toml`, por si lo creas en local para probar.
- `.dockerignore` también lo ignora. El Dockerfile copia la carpeta `.streamlit/` entera, así que sin esta línea un secrets local terminaría **dentro de la imagen**.
- Dos pruebas leen esos archivos y fallan si alguien quita la línea.

### 6. Pruebas sin internet

Las pruebas usan `AppTest` (Streamlit sin navegador). `subprocess.run` se reemplaza por una función falsa que solo anota qué script se pidió: nunca se descarga nada. Se prueba:

- que los secretos llegan a `Settings` y pisan el entorno;
- que los scripts corren en orden;
- que no corren si los datos ya están o si la opción está apagada;
- que un fallo muestra el error en español sin la salida del script;
- que al recargar se reintenta;
- que el límite desactiva la caja incluso después de "Nueva conversación";
- y que sin configurar no hay límite.

Además lo corrí una vez de verdad, en local, con un archivo de secretos temporal (sin llaves) y una carpeta de datos vacía: construyó todo, respondió con el LLM en vivo y se bloqueó a la segunda pregunta. Después borré el archivo.

## Por qué se eligió así

- **Subprocesos en vez de importar:** `app/` es una capa de entrada. Las reglas de dependencia le prohíben importar `data/`, `pricing/` o `rag/`, e `import-linter` lo revisa en CI. Correr los scripts como procesos aparte respeta esa regla y **reutiliza** el código que ya existe (los mismos scripts que usa el Dockerfile). Además, cuando un script termina, su memoria se libera: la descarga y el entrenamiento no se quedan ocupando RAM en un servidor gratuito que da entre 690 MB y 2.7 GB.
- **Descartado: subir los datos ya construidos**, porque la restricción 2 prohíbe datos en git.
- **Descartado: llamar al `main()` de los scripts dentro de la app**, porque `scripts/` no es un paquete y todo se quedaría en la memoria de la app.
- **Límite por sesión y no global:** un contador global necesita guardarse en algún lado (un archivo o una base de datos), y el servidor no garantiza que los archivos se conserven. Es más estado y más complejidad para una demo (YAGNI). El README dice con honestidad qué hace y qué no: recargar la página reinicia la cuenta, así que frena el uso casual, pero no es un control de seguridad. La protección real son los límites de los niveles gratuitos y el respaldo al otro proveedor.
- **Costo cero de verdad:** el README pide usar llaves de cuentas **sin facturación activada**. Con facturación, pasarse del nivel gratuito se cobra, y el límite de preguntas no lo evitaría.
- **Sin `requirements.txt`:** Community Cloud acepta `uv.lock` y solo usa un archivo de dependencias. Tener dos sería confuso, y el `uv.lock` ya trae `torch` en su versión solo-CPU.

## Arquitectura y principios en esta fase

| Principio | Dónde está | Por qué |
|---|---|---|
| **Separación de responsabilidades / reglas de dependencia** | `build_data()` en `app/streamlit_app.py` corre `scripts/` con `subprocess`; `data_is_missing()` solo mira rutas | La capa de entrada no importa adaptadores. `uv run lint-imports`: 34 contratos cumplidos, sin contratos nuevos |
| **DRY** | `DATA_SCRIPTS` usa los mismos tres scripts del Dockerfile | Una sola forma de construir los datos, en Docker y en la nube |
| **Configuración sobre código** | `demo_question_limit` y `demo_build_missing_data` en `config.py` | El mismo código se comporta distinto en local y en la nube solo con configuración |
| **KISS / YAGNI** | Límite en `st.session_state`; sin hilos en segundo plano ni contador global | Lo más simple que protege una demo. Los helpers se quedaron en el mismo archivo (199 líneas): moverlos a `app/cloud.py` obligaba a tocar `sys.path` o el empaquetado |
| **Errores explícitos** | `DemoDataBuildError`; `main()` atrapa solo esa | Nunca `except Exception`; el usuario ve qué falló, sin trazas internas |

Excepción documentada: la lista de scripts es una constante en `app/` y no configuración. Refleja el Dockerfile, y hacerla configurable sería YAGNI.

## Preguntas de entrevista

**1. ¿Cómo manejas las llaves cuando publicas una app de Streamlit?**
Nunca van en git. En Community Cloud se pegan en "Secrets" (formato TOML). Al arrancar, la app copia los secretos del nivel raíz a variables de entorno, y `Settings` (pydantic-settings) las lee como siempre. En local no hay archivo de secretos, así que nada cambia. Por si alguien lo crea para probar, `.streamlit/secrets.toml` está en `.gitignore` y en `.dockerignore`, y hay pruebas que lo verifican.

**2. Si el servidor no tiene tus datos ni tu índice vectorial, ¿cómo arranca?**
Con `DEMO_BUILD_MISSING_DATA = true`, la app revisa si existen los anuncios, el modelo de precios y el índice de Chroma. Si falta algo, corre los mismos tres scripts del Dockerfile en subprocesos: descarga de Hugging Face, entrena el baseline y construye el índice. Pasa una sola vez por proceso, porque va dentro de un `st.cache_resource`. Si dos usuarios llegan a la vez, Streamlit hace esperar al segundo.

**3. ¿Por qué subprocesos y no importar las funciones directamente?**
Por la arquitectura y por la memoria. La capa de entrada (`app/`) no puede importar `data/`, `pricing/` ni `rag/`; lo verifica `import-linter` en CI. Además, cada script libera su memoria al terminar, lo que importa en un servidor gratuito con poca RAM. Y reutilizo exactamente el mismo código que el Dockerfile.

**4. ¿Tu límite de preguntas protege la cuota del LLM?**
En parte, y lo digo así en el README. Es por sesión del navegador: "Nueva conversación" no lo reinicia, pero recargar la página sí. Frena el uso casual, no a alguien decidido. La protección real son los límites del nivel gratuito de cada proveedor, el respaldo automático al otro proveedor y usar cuentas sin facturación, para que el costo sea cero pase lo que pase. Un contador global habría necesitado almacenamiento persistente, que el servidor no garantiza: complejidad que la demo no necesita.

**5. ¿Qué pasa si falla la descarga del dataset en el servidor?**
El script termina con error y `subprocess.run(check=True)` lanza `CalledProcessError`. La app lo convierte en `DemoDataBuildError` y muestra un mensaje en español con el nombre del script, sin la salida interna. Como `st.cache_resource` no guarda excepciones, al recargar la página se intenta de nuevo. Lo que no se puede atrapar es que el servidor mate la app por pasarse de memoria. En local la app llegó a unos 1.5 GB, dentro del máximo de 2.7 GB, y el README advierte ese riesgo.
