# Fase 11 — "CX5", "CX-5" y "CX 5" son el mismo modelo

## Qué problema resuelve

La herramienta `search_similar_listings` busca anuncios reales del mismo auto (marca, modelo y años cercanos) y devuelve cuántos encontró y su **mediana de precio**. Hasta la fase 10, si el usuario escribía el modelo de una forma distinta a la del dataset, no encontraba nada:

| El usuario escribe | El dataset dice | Antes |
|---|---|---|
| "CX5" | "CX-5 Grand Touring" | 0 anuncios |
| "Mazda 3" | "Mazda3 i Touring" | 0 anuncios |
| "RX350" | "RX 350 Base" | 0 anuncios |
| "335i" | "335 i xDrive" | 0 anuncios |

El usuario recibía "no encontré anuncios" para un auto que sí estaba en los datos. Era el issue #20. Es lo contrario del #6 (fase 9): allá la herramienta encontraba **de más** ("CX-5" encontraba "CX-30 2.5"); aquí encontraba **de menos**.

La regla que pide `docs/PROYECTO.md`: tolerar guiones y espacios entre letras y números, **sin** traer de vuelta el #6 y sin romper el arreglo de acentos de la fase 4.

## Cómo funciona, paso a paso

### 1. Lo que había: "todas las palabras pedidas están en el anuncio"

Desde la fase 2, la herramienta parte cada texto en **palabras** (tokens): minúsculas, sin acentos, y un número decimal como "2.5" es una sola palabra (fase 9). Un anuncio coincide si **todas** las palabras pedidas están entre las del anuncio:

```text
"CX-5"            -> cx, 5
"CX-5 Grand Touring" -> cx, 5, grand, touring      ✓ (cx y 5 están)
"CX5"             -> cx5                            ✗ (no hay "cx5" en el anuncio)
"Mazda 3"         -> mazda, 3
"Mazda3 i Touring" -> mazda3, i, touring            ✗ (no hay "mazda" ni "3")
```

El guion y el espacio separan palabras; escribirlo junto las une. Por eso las variantes no coincidían.

### 2. Lo nuevo: pegar letras con el número de al lado

La regla en una frase: **un grupo de letras y el número que tiene al lado cuentan como una sola palabra, se escriban juntos, con guion o con espacio.** En el código, "pegar" es esta función de una línea (`src/autoprice_copilot/tools/listings.py`):

```python
def _glues(left: str, right: str) -> bool:
    """A letter group and the number next to it read as one word ("cx" + "5", "335" + "i").

    Decimal numbers never glue: "2.5" is an engine displacement, not part of a name (#6).
    """
    return "." not in left and "." not in right and left[-1].isdigit() != right[0].isdigit()
```

`left[-1].isdigit() != right[0].isdigit()` significa "una termina en letra y la otra empieza con número, o al revés". Así funciona en los dos órdenes: "cx" + "5" y también "335" + "i".

### 3. Cubrir cada palabra pedida

```python
def _matches(requested: list[str], listed: list[str]) -> bool:
    if not requested:
        return False
    glued = {left + right for left, right in pairwise(listed) if _glues(left, right)}
    listed_words = set(listed) | glued
    covered = [word in listed_words for word in requested]
    for index, (left, right) in enumerate(pairwise(requested)):
        if _glues(left, right) and left + right in listed_words:
            covered[index] = covered[index + 1] = True
    return all(covered)
```

1. **Las palabras del anuncio** son las de siempre **más** cada par de vecinas pegadas: "CX-5 Grand Touring" → {cx, 5, grand, touring, **cx5**}.
2. **Una palabra pedida queda cubierta** si está entre ellas ("cx5" está) **o** si pegada a su vecina sí está ("mazda" + "3" = "mazda3", que es palabra de "Mazda3 i Touring"). Puede pegarse con la de la izquierda o con la de la derecha.
3. El anuncio coincide si **todas** las palabras pedidas quedan cubiertas. Por eso "Mazda 3 Turbo" no encuentra "Mazda3 i Touring": "mazda3" se cubre, pero "turbo" no.

`pairwise` (de la librería estándar) da los pares de vecinos: `pairwise(["cx", "5", "grand"])` → `("cx", "5"), ("5", "grand")`.

### 4. Por qué no vuelve el #6

Solo se pegan palabras **vecinas**, y los decimales nunca se pegan:

```text
"CX-30 2.5 S" -> cx, 30, 2.5, s  + pegadas: cx30
```

No existe "cx5" en ningún lado, así que "CX5" no encuentra la CX-30. El "5" de "2.5" está dentro de una palabra decimal y no puede pegarse con nada.

### 5. Por qué ninguna búsqueda que ya funcionaba se pierde

Si hoy todas las palabras pedidas están en el anuncio, el paso 2 cubre cada una por sí sola. La regla solo **agrega** coincidencias. Lo comprobé sobre el dataset (abajo): 0 búsquedas pierden resultados.

### 6. Pruebas primero

Primero escribí 28 casos nuevos en `tests/test_tools_listings.py` y los corrí con el código viejo: **15 fallaron** (el bug, por ejemplo "CX5" → "CX-5 Grand Touring", "Mazda 3" → "Mazda3 i Touring", "335i" → "335 i xDrive", "ID4" → "ID.4 Pro S", "Coupé 335i" → "Coupe 335 i") y **13 pasaron**. Los que pasaron son "guardias": cosas que ya funcionaban bien y que la nueva regla no debe romper, como que "CX5" no encuentre la CX-30 2.5, que "S3" no encuentre "Q3 45 S line Premium" o que "Mazda 3 Turbo" no encuentre "Mazda3 i Touring". Con la corrección pasan todos, y ningún test anterior se modificó.

## Por qué se eligió así

Antes de escribir código medí cuatro estrategias sobre el dataset real (53,628 anuncios). Usé dos grupos de búsquedas:

- **1,922 búsquedas realistas**, escritas como el dataset (marca + primera palabra o primeras dos palabras de cada modelo). Sirven para ver qué cambia "de rebote".
- **1,740 variantes de escritura** de esas búsquedas, cambiando solo el separador entre letras y número ("CX-5" → "CX5", "335 i" → "335i"). Una variante "se recupera" si encuentra exactamente lo mismo que la escritura original.

| Estrategia | Búsquedas realistas que ganan / pierden | Variantes letras→número que se recuperan (con 0 resultados) | Variantes número→letras que se recuperan (con 0 resultados) |
|---|---|---|---|
| Hoy | — | 180 / 1,314 (1,124) | 107 / 426 (307) |
| A. Separar letras y números en todas partes | 70 / 0 | 1,246 (0) | 392 (0) |
| B. Pegar en los dos lados y comparar conjuntos | 7 / 165 | 1,165 (127) | 210 (192) |
| C. La regla de hoy **o** B | 7 / 0 | 1,166 (127) | 213 (190) |
| **D. Pares pegados + cobertura (la elegida)** | **12 / 0** | **1,299 (0)** | **397 (0)** |

- **A era lo más simple (una línea de regex), pero trae de vuelta el tipo de error del #6.** Si "S3" se parte en "s" y "3", y esas dos piezas pueden venir de cualquier parte del anuncio, "S3" encuentra "Q3 45 S line Premium" (la "s" de "S line" y el "3" de "Q3"). Un Audi S3 no es un Q3. KISS significa la solución más simple **que cumple la especificación**, y A no la cumple.
- **B pega cosas que no son un nombre.** "A5 45 S line" queda como "a5", "45s", "line", y entonces "A5 45" deja de encontrarlo: 165 búsquedas pierden resultados.
- **C no pierde nada, pero no recupera:** cientos de variantes siguen en 0.
- **D gana 12 búsquedas y todas son el mismo auto escrito de otra forma en el propio dataset**: "C-Class C300" ahora también encuentra 5 modelos "C-Class C 300 ...", "SL-Class SL550" encuentra "SL-Class SL 550", "X5 xDrive35i" encuentra "X5 xDrive 35i Sport Activity".

### Lo que D no hace (a propósito)

- **11 variantes encuentran menos** que su escritura original, porque la letra y el número no están juntos en el anuncio. Por ejemplo, "428i" no encuentra "428 Gran Coupe i xDrive" (entre el 428 y la "i" está "Gran Coupe"). Es la misma regla de "solo vecinos" que impide que "S3" encuentre el Q3. Prefiero precisión: un anuncio equivocado en la mediana engaña más que uno que falta.
- **Pega pares, no cadenas de tres.** "X5 xDrive 35i" encuentra "X5 xDrive35i" (un par: "xdrive" + "35i"), pero "X5 xDrive 35 i" no (habría que pegar tres piezas). Es raro, y soportarlo complicaría la función para casi nada.
- **No quita la marca del nombre del modelo.** Mazda escribe algunos modelos con la marca adentro: "Mazda3" (122 anuncios), "Mazda6" (140), "MazdaSpeed3" (13) y "MazdaSpeed Miata MX-5 Base" (11), 286 en total. Si el LLM manda marca "Mazda" y modelo "3", la palabra pedida es "3" y la del anuncio es "mazda3": no hay separador que tolerar, es otra regla. Con "Mazda 3" o "Mazda3" sí funciona (36 anuncios de 2018). Lo dejé registrado como el issue [#26](https://github.com/Ace-jorge/autoprice-copilot/issues/26).
- **Un efecto pequeño de más:** como se pega a través de cualquier separador, "ID4" ahora encuentra "ID.4 Pro S" (1 anuncio). Es coherente con la fase 9, donde "ID.4" ya era igual a "ID 4" e "ID-4". Medí la regla con y sin revisar el separador y los números salieron idénticos, así que revisarlo solo agregaba código.

### Descartado también

- **Normalizar los datos en `data/`** (reescribir "CX-5" como "CX5"): el usuario sigue escribiendo como quiera, así que la herramienta necesitaría la regla de todos modos, y cambiaría los datos guardados y el entrenamiento del modelo de precios por un problema de búsqueda.
- **Búsqueda difusa (distancia de edición) o sinónimos:** fuera de alcance según la especificación, y "CX-3" quedaría "cerca" de "CX-5".
- **Pedirle al LLM en la descripción de la herramienta que escriba los modelos de cierta forma:** no ayuda a los clientes de MCP ni de la API, cambia lo que se evalúa, y el propio dataset mezcla escrituras ("C300" y "C 300").

### Cuánto cuesta

Una búsqueda pico (Ford F-150 2018, 21,471 anuncios en la ventana de años) tarda en el mejor caso unos 46 ms con la regla vieja y unos 65 ms con la nueva: alrededor de 20 ms más, porque cada anuncio arma sus pares pegados. La mediana en mi computadora fue ruidosa (96 a 103 ms contra 111 a 196 ms en dos corridas de 15 llamadas), siempre por debajo del límite de 100 ms de diferencia que pidió el coordinador. El LLM tarda segundos, así que no se nota.

## La evaluación (corrida 5)

Igual que en las fases 9 y 10, primero la evidencia que no depende del LLM y después la corrida en vivo.

1. **Mismas condiciones.** Comparé los esquemas de las herramientas que recibe el LLM y el prompt de sistema con los de la corrida 4: **idénticos, byte por byte**. Si fueran distintos, las dos corridas no serían comparables.
2. **Réplica determinista.** Repetí sin LLM las 24 llamadas a `search_similar_listings` grabadas en la corrida 4 y las 24 de la corrida 5, con la regla vieja y con la nueva. La regla vieja reproduce exactamente lo grabado (24 de 24) y la nueva **no cambia ninguna**. Ningún caso de la evaluación escribe un modelo con una variante ("Wrangler", "Nébula", "Huracán", "RAV4"...).
3. **Corrida en vivo** (2026-11-28, capas gratuitas, costo cero): 120 de 120 turnos, sin errores de límite de uso.

| Métrica (automática) | Gemini corrida 4 → 5 | NVIDIA corrida 4 → 5 |
|---|---|---|
| Herramienta correcta | 96.7 % → 96.7 % | 83.3 % → 88.3 % |
| "No sé" correcto | 96.7 % → 95.0 % | 86.7 % → 91.7 % |
| Consistencia | 95 % → 95 % | 80 % → 90 % |

Revisé a mano los casos que cambiaron. **Ninguno usa `search_similar_listings`**, así que ninguno se explica por el arreglo: son variaciones del LLM (por ejemplo, Nemotron esta vez buscó en los documentos la pregunta del Vocho en las 3 repeticiones, en vez de inventar fechas).

**Algo nuevo en la decisión del proveedor.** Con las correcciones manuales, Gemini queda en 96.7 % de calidad y Nemotron en 91.7 %: **exactamente 5 puntos**. La regla, escrita en la fase 4 antes de correr la evaluación, dice que con "5 puntos o menos" es empate y decide la confiabilidad. Aquí también hay empate (0 turnos sin respuesta y 0 errores 429 en los dos), así que decide la latencia p95: Gemini 2.4 s contra 7.3 s. **Gana Gemini otra vez**, pero por primera vez desde la corrida 1 se decide en el paso 3 y no en el paso 1. Lo reporté tal cual en `docs/EVALS.md`. No cambié la regla para que "se viera mejor", porque mover la regla después de ver los resultados es justo lo que no se debe hacer. Un detalle: este empate lo apliqué a mano con los conteos exactos. El código de la evaluación (`apply_decision_rule`) lo habría contado como victoria en el paso 1, porque al restar los dos porcentajes en punto flotante sale 5.000000000000014 y no 5.0. El ganador es el mismo de las dos formas, y lo dejé registrado como el issue [#28](https://github.com/Ace-jorge/autoprice-copilot/issues/28).

## Arquitectura y principios en esta fase

| Principio | Dónde se aplicó | Por qué |
|---|---|---|
| **KISS (bien entendido)** | `_glues` (1 línea) y `_matches` (~10 líneas) en `tools/listings.py`; sin módulo nuevo, sin librería de búsqueda difusa, sin configuración | No es lo más simple posible (eso era A), pero A no cumple la especificación. Las líneas de más compran precisión, y está medido |
| **DRY** | Una sola `_matches` para marca y modelo, en la única implementación de la herramienta | El agente, el servidor MCP y la API reciben el arreglo a la vez. Las marcas no tienen números, así que para la marca la regla es exactamente la de antes |
| **SOLID: S / separación de responsabilidades** | La búsqueda vive en `tools/`; los datos de `data/` no se reescribieron para acomodar la herramienta | Cada capa hace lo suyo: los datos describen los autos como vienen, la herramienta decide qué coincide |
| **SOLID: O / L** | El contrato de la herramienta (entradas, salidas, descripciones, errores) no cambió | Ningún puerto ni adaptador se tocó; los esquemas que ve el LLM son idénticos byte por byte a los de la corrida 4 |
| **Configuración sobre código** | No hay umbral ni número que configurar, así que nada va a `config.py` | No se rompe la regla: la regla no tiene parámetros |
| **Código limpio** | Docstrings que explican el *por qué* (los decimales no se pegan por el #6; solo vecinos por "S3" / "Q3 45 S line"), tipos, tests con nombres de comportamiento | Quien lea el código entiende las dos decisiones sin abrir el plan |
| **Dependencias** | Ningún import nuevo entre capas (solo `itertools.pairwise`, de la librería estándar); `import-linter` sigue en 34 contratos | `tools/` sigue sin depender de adaptadores |

## Preguntas de entrevista

**1. ¿Por qué no separaste simplemente letras y números en todas partes? Era un cambio de una línea.**

Porque lo medí y trae de vuelta el tipo de error que arreglé en la fase 9. Si "S3" se convierte en "s" y "3", la comparación por conjuntos ya no sabe que iban juntas, y "S3" encuentra "Q3 45 S line Premium". Esa estrategia hizo que 70 búsquedas realistas ganaran resultados, muchos de ellos falsos. La regla elegida exige que la letra y el número estén **juntos** (vecinos) en el anuncio, y ganó solo 12, todas correctas. KISS es la solución más simple que cumple la especificación, no la más corta.

**2. ¿Cómo sabes que no rompiste ninguna búsqueda que ya funcionaba?**

Por construcción y por medición. Por construcción: si antes todas las palabras pedidas estaban en el anuncio, cada una sigue cubriéndose por sí sola, así que la regla solo puede agregar coincidencias. Por medición: corrí 1,922 búsquedas realistas sobre el dataset con la regla vieja y la nueva, y ninguna perdió resultados. Además, ningún test anterior se modificó y todos pasan, incluidos los del #6 y los de acentos.

**3. ¿Qué no resuelve tu regla?**

Tres cosas, documentadas. Primera: si la letra y el número no son vecinos en el anuncio ("428i" contra "428 Gran Coupe i xDrive"), no coincide; son 11 de 1,740 variantes y lo acepto por precisión. Segunda: pega pares, no cadenas de tres piezas. Tercera: no quita la marca del modelo, así que el modelo "3" no encuentra "Mazda3"; eso es otra regla y lo dejé como el issue #26, con la evidencia medida (0 contra 36 anuncios).

**4. En la prueba en vivo, Gemini mandó "CX-5" aunque el usuario escribió "CX5". ¿Entonces el arreglo no sirvió?**

Sirve, pero esa prueba no lo demuestra. La prueba en vivo solo muestra qué manda el LLM, y Gemini normalizó el nombre por su cuenta. Lo que demuestra la herramienta son los tests (que llaman a la herramienta directo con "CX5") y el script sobre el dataset. La herramienta no depende de que el LLM escriba bien: la usan también Nemotron, los clientes MCP y la API. En la otra prueba en vivo, Gemini sí mandó "Mazda 3" y obtuvo 36 anuncios; con el código anterior habrían sido 0.

**5. Si ninguna pregunta de la evaluación usa variantes de escritura, ¿para qué repetiste la evaluación?**

Porque el issue lo pedía y porque confirma que no cambió nada más. La evidencia principal es determinista: repetí sin LLM las 24 llamadas a `search_similar_listings` grabadas en la corrida 4, con la regla vieja y la nueva. La vieja reproduce exactamente lo grabado (24 de 24) y la nueva no cambia ninguna. La corrida en vivo agrega que, con el mismo prompt y los mismos esquemas, las métricas se mueven solo por la variabilidad del LLM, y que el proveedor por defecto (Gemini) sigue siendo el mismo. También dejó una lección honesta: con la revisión manual, la ventaja de Gemini quedó justo en el margen de empate de 5 puntos, y ganó por latencia. No toqué la regla para evitarlo, porque se escribió antes de ver los resultados.
