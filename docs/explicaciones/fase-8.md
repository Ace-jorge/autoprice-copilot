# Fase 8 — Por qué Docker citaba otros documentos: unas comillas de más

## Qué problema resuelve

En la fase 7 se probó la misma pregunta ("¿Qué debo revisar en el REPUVE antes de comprar un auto usado?") en dos lugares: la API corriendo en la computadora (el "host") y la API dentro del contenedor de Docker. Las dos citaron primero el documento correcto, `repuve-consulta`. Pero los fragmentos de abajo eran distintos: en Docker aparecían `tipos-de-combustible` y `prueba-de-manejo`, que no tienen nada que ver con el REPUVE. Eso quedó como el issue #13.

Parece un detalle, pero toca una regla central del proyecto: **"no sé" antes que inventar**. El agente decide si "encontró algo" comparando la similitud de cada fragmento contra un umbral (`RAG_MIN_SCORE = 0.85`) que se calibró en el host. Si Docker calcula las similitudes de otra forma, el umbral deja de valer. Y eso fue justo lo que pasó: en Docker, una pregunta que los documentos **no** responden ("¿cuántos km por litro rinde un Versa 2020?") pasaba el umbral y el agente citaba "Tipos de combustible" en vez de decir "no sé".

Esta fase encuentra la causa, la corrige y deja una prueba y un procedimiento para que no vuelva a pasar.

## Cómo funciona, paso a paso

### 1. La primera hipótesis (y por qué no bastaba)

En RAG, la pregunta no se busca tal cual. El LLM la **reescribe** como una consulta corta para `search_docs`:

```python
QUERY_DESCRIPTION = "The user's question rewritten as a short search query, in Spanish."
```

Y esa reescritura cambia de una corrida a otra, aunque la temperatura sea 0. En las evaluaciones de la fase 4, 13 de 17 grupos de preguntas usaron consultas distintas en sus 3 repeticiones. Así que la primera idea fue: "los índices son iguales; lo que cambió fue la consulta que escribió Gemini".

El problema es que la fase 7 comparó **respuestas completas del agente**. Eso mezcla dos cosas que pueden variar: la consulta que escribe el LLM y el índice que la busca. Comparando así no hay forma de saber cuál de las dos cambió.

### 2. Cambiar una variable a la vez

La investigación se diseñó para aislar cada capa:

1. **El índice, sin LLM.** `scripts/check_retrieval.py` busca 20 preguntas fijas directamente en el retriever. Ahora imprime los 4 fragmentos de cada pregunta con 4 decimales, en un formato pensado para `diff`:

   ```text
   01 repuve-consulta:0 0.9129 | repuve-consulta:2 0.9128 | inspeccion-exterior-interior:0 0.8882 | ...
   ```

   Lo corrí sobre el índice viejo del host, sobre uno reconstruido desde cero y dentro de la imagen. Las 20 líneas salieron idénticas.
2. **Los datos guardados.** Copié el índice fuera de la imagen (`docker cp`) y lo comparé fila por fila con el del host. Tienen los mismos ids, los mismos textos y los mismos metadatos. Los vectores difieren como mucho en 0.00000006: el redondeo de `float32` entre Windows y Linux, que no cambia ningún orden.
3. **El agente.** Hice la pregunta 5 veces en el host y 5 en el contenedor, guardando la consulta de cada llamada a `search_docs`. Y aquí apareció la sorpresa: **con la misma consulta exacta**, el contenedor devolvía `tipos-de-combustible` y el host no.
4. **Esas mismas consultas, sin LLM**, en los dos retrievers: resultados idénticos.

Los pasos 3 y 4 se contradecían. El índice era el mismo y la consulta era la misma; lo único distinto entre el paso 3 y el 4 era que el contenedor de la API se había arrancado con `docker run --env-file .env`.

### 3. La causa: comillas que Docker no quita

Imprimí la configuración dentro del contenedor, solo los campos que no son secretos:

```text
API container (docker run --env-file .env):  'embedding_query_prefix': '"query: "'
host (uv run --env-file .env):               'embedding_query_prefix': 'query: '
```

El modelo de embeddings (e5) necesita que cada consulta empiece con `query: ` (con un espacio al final) y cada fragmento con `passage: `. Para que no se perdiera ese espacio, `.env.example` lo escribía entre comillas:

```text
EMBEDDING_QUERY_PREFIX="query: "
```

Dos programas leen ese archivo de forma distinta:

- **`uv run --env-file`** entiende las comillas como sintaxis y las quita → `query: `.
- **`docker run --env-file`** toma el valor literal, comillas incluidas → `"query: "`.

El índice de la imagen se construye en `docker build`, sin `.env`, así que los fragmentos estaban bien. Solo las **consultas** dentro del contenedor llevaban las comillas. El modelo nunca vio ese formato en su entrenamiento, así que las similitudes se movían unas 0.02–0.03: suficiente para cambiar el orden y para que una pregunta sin respuesta pasara el umbral.

Lo reproduje sin abrir `.env`, pasando las comillas a mano. Con eso salen exactamente las fuentes de Docker:

```text
docker run --rm -e 'EMBEDDING_QUERY_PREFIX="query: "' autoprice-copilot python scripts/check_retrieval.py
```

En ese momento me detuve. El plan aprobado no autorizaba cambiar `config.py`, `.env.example` ni las pruebas. Escribí la evidencia y las opciones en `04-implementacion.md`, y el coordinador aprobó un *addendum* con la corrección.

### 4. La corrección, en tres partes

**B. Quitar el problema de raíz.** `.env.example` ya no define los prefijos. Los valores por defecto del código ya son correctos:

```python
embedding_query_prefix: str = "query: "
embedding_document_prefix: str = "passage: "
```

**A. Fallar al arrancar si alguien vuelve a ponerlos con comillas.** Un `.env` viejo todavía puede traer esas líneas. Un validador en `config.py` lo detecta:

```python
@field_validator("embedding_query_prefix", "embedding_document_prefix")
@classmethod
def _prefix_is_not_quoted(cls, value: str, info: ValidationInfo) -> str:
    # Fail at startup: a quoted prefix silently shifts the scores (covered ones down,
    # uncovered ones up), which breaks "I don't know" without any error.
    if value.startswith(QUOTE_CHARACTERS):
        name = (info.field_name or "").upper()
        raise ValueError(
            f"{name} starts with a quote: {value!r}. `docker run --env-file` passes "
            f"quotes literally. Remove the quotes or delete the {name} line from .env ..."
        )
    return value
```

**C. Una prueba que lo habría atrapado.** Para que `uv` y Docker lean igual un valor de `.env.example`, el valor tiene que ser "simple": sin comillas, sin espacios al principio o al final y sin ` #`. La prueba revisa eso en todas las líneas:

```python
def test_env_example_values_read_the_same_with_uv_and_docker() -> None:
    problems = []

    for line in _env_example_assignments():
        assignment = ENV_ASSIGNMENT.fullmatch(line)
        if assignment is None:
            problems.append(f"not NAME=value: {line!r}")
        elif _reads_differently_with_uv_and_docker(assignment["value"]):
            problems.append(assignment["name"])

    assert problems == [], (
        "These .env.example entries would read differently in uv and Docker (use plain "
        f"NAME=value: no quotes, no surrounding spaces, no ' #' comment): {problems}"
    )
```

La escribí **antes** de arreglar `.env.example` y comprobé que fallaba nombrando las dos variables. Así sé que de verdad prueba algo.

### 5. Cómo comparar dos entornos de aquí en adelante

`docs/DATOS.md` tiene ahora la sección "Reproducibility of the index" con dos modos:

- **Modo índice:** `docker run --rm <imagen> python scripts/check_retrieval.py`. Responde: "¿los dos índices son equivalentes?".
- **Modo despliegue:** lo mismo con `--env-file .env`. Responde: "¿la configuración con la que corre la API busca igual que el host?". **Este es el modo que habría encontrado el #13**, porque el modo índice no ve el `.env`.

La cabecera del script ahora imprime los dos prefijos con `repr`, así que unas comillas de más saltarían a la vista en el `diff`:

```text
Embedding model: intfloat/multilingual-e5-small@614241f6... | query prefix: 'query: ' | document prefix: 'passage: ' | top_k: 4
```

Después de la corrección, en el contenedor la pregunta del Versa volvió a 0.821 (por debajo de 0.85) y, con la misma consulta, el host y Docker citan los mismos fragmentos.

## Por qué se eligió así

- **Fallar al arrancar (A) en vez de "arreglar en silencio" quitando las comillas.** Quitar comillas en el código parece amable, pero haría que dos lugares (el lector del `.env` y nuestro código) decidan qué significa un valor, y escondería errores de configuración. Un prefijo equivocado **no falla solo**: únicamente mueve las puntuaciones. Un error así, silencioso, es el más peligroso, y por eso se convierte en un error ruidoso y con instrucciones.
- **El validador solo cubre los dos prefijos**, no todos los campos. Una llave o un ID de modelo con comillas fallan solos, con un error del proveedor. Los prefijos son los únicos que fallan en silencio. Un validador genérico sería YAGNI.
- **No se guardaron los prefijos en el índice (opción E).** Habría detectado este caso, pero solo revisa que el índice y la consulta sean *consistentes*, no que sean *correctos*: un índice construido y consultado con el mismo prefijo equivocado pasaría. Además cambiaba `rag/`, el formato del índice y obligaba a reconstruirlo.
- **No hay una prueba en CI con el modelo real**, porque las pruebas deben correr sin internet (restricción 4). La prueba de `.env.example` (C) sí corre en CI, no necesita el modelo y atrapa toda esta clase de errores para cualquier variable futura.
- **No se volvió a correr la evaluación.** Se hizo en el host, donde `uv` quitaba las comillas, así que sus resultados son válidos.
- **La variación de la consulta del LLM** es real, pero es otro efecto. Quedó como issue #16 para decidirlo aparte, porque cambiarla toca el comportamiento del agente y obliga a reevaluar.

## Arquitectura y principios en esta fase

| Principio | Dónde se aplicó | Por qué |
|---|---|---|
| **Configuración sobre código** | Los prefijos viven en `config.py` con sus valores por defecto, y `.env.example` ya no los repite | La configuración es poderosa, pero también es una superficie de error. Lo que no necesita cambiar por entorno es más seguro con un default bien probado que con un valor copiado a mano |
| **Fallar rápido (*fail fast*)** | `Settings._prefix_is_not_quoted` en `config.py`, igual que la validación de `FALLBACK_PROVIDER` que ya existía | El error aparece al arrancar, con el nombre de la variable y qué hacer, en vez de degradar el "no sé" sin que nadie se entere |
| **KISS** | La prueba C revisa una regla simple ("valores sin comillas ni espacios") en vez de simular dos parsers distintos | Unas pocas líneas, sin dependencias nuevas, y atrapa la misma clase de errores |
| **Separación de responsabilidades** | La investigación pudo llamar al `Retriever` directamente, sin el agente | Como el puerto `Retriever` está separado del agente, se puede probar cada capa por su lado. Eso fue lo que permitió ver que el índice estaba bien y que el problema era la configuración |
| **YAGNI** | Sin validador genérico, sin huella del índice, sin build de Docker en CI | Se arregló la causa real con lo mínimo; lo demás no se necesita hoy |
| **Dependencias** | `config.py` sigue sin importar nada del proyecto; los contratos de `import-linter` siguen siendo 34 | La corrección vive en la capa más baja, donde se lee la configuración |

## Preguntas de entrevista

**1. ¿Cómo encontraste la causa si la primera hipótesis era otra?**
Diseñé la investigación para cambiar una sola variable a la vez. Primero comparé los índices sin LLM, con preguntas fijas, y eran equivalentes. Luego repetí la pregunta a través del agente guardando la consulta que escribía el LLM. Ahí vi que la misma consulta daba fuentes distintas en Docker. Como el índice y la consulta eran iguales, la diferencia tenía que estar en cómo se arrancó el contenedor: con `--env-file .env`. Imprimí la configuración sin secretos y encontré `'"query: "'`. Lo confirmé reproduciendo el efecto con `-e` sin tocar el `.env`.

**2. ¿Por qué comparar respuestas del agente no sirve para comparar índices?**
Porque el agente tiene dos fuentes de variación juntas: el LLM reescribe la pregunta (y esa reescritura cambia aunque la temperatura sea 0) y luego el índice busca esa reescritura. Si dos respuestas citan cosas distintas, no sabes si cambió la consulta o el índice. Para comparar el índice hay que usar consultas fijas, sin LLM. Para comparar el despliegue completo, hay que usar el mismo comando con el que corre la API, incluido el `--env-file`.

**3. ¿Por qué un prefijo de embeddings mal puesto es tan grave si no da error?**
Porque los modelos tipo e5 se entrenaron con `query: ` y `passage: ` al inicio. Si cambias el formato, el vector se mueve un poco y las similitudes cambian unas centésimas. En un sistema con umbral, unas centésimas deciden entre "encontré" y "no sé". En este caso una pregunta sin respuesta subió de 0.821 a 0.853 y pasó el umbral de 0.85. Nada se rompe de forma visible: el sistema simplemente empieza a citar documentos que no responden la pregunta. Por eso preferí que la app no arranque.

**4. ¿Por qué no simplemente quitar las comillas en el código?**
Porque escondería el error y repartiría la responsabilidad: el lector del `.env` y mi código decidirían, cada uno por su lado, qué significa un valor. Si mañana otro valor llega mal, nadie se entera. Fallar al arrancar con un mensaje claro ("Docker pasa las comillas literalmente; quita las comillas o borra la línea") es más honesto y más fácil de mantener. Además, la causa de raíz se quitó de `.env.example`, y una prueba evita que vuelva.

**5. ¿Qué harías distinto la próxima vez para que esto no llegue a producción?**
Tres cosas, y dos ya quedaron hechas. Primero, probar el despliegue con el mismo comando que usa el usuario: el "modo despliegue" de `check_retrieval.py` con `--env-file` habría encontrado esto en la fase 7. Segundo, que las plantillas de configuración solo tengan valores que todos los lectores entiendan igual, y que una prueba lo verifique. Tercero, registrar siempre los argumentos de las herramientas cuando se comparan respuestas del agente. En la fase 7 no guardé la consulta que escribió el LLM, y eso hizo más difícil la investigación.
