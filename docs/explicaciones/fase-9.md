# Fase 9 — Por qué "CX-5" encontraba "CX-30 2.5": un punto decimal

## Qué problema resuelve

La herramienta `search_similar_listings` busca anuncios reales parecidos a un auto: misma marca, mismo modelo y años cercanos. Devuelve los anuncios más cercanos, cuántos encontró en total (`total_matches`) y la **mediana de precio** de todos ellos. Esa mediana es la referencia de mercado que el usuario ve.

En la prueba en vivo de la fase 5, Claude Code (como cliente MCP) preguntó por una Mazda CX-5 2020 y la herramienta devolvió también anuncios de **CX-30 2.5 S Select Package**. Claude los notó y los descartó de su respuesta, pero la mediana ya los incluía. Quedó como el issue #6.

Con los datos reales, la diferencia no es pequeña:

| Mazda CX-5 2020 automática | Coincidencias | Mediana |
|---|---|---|
| Antes (con CX-30 y CX-50 mezcladas) | 45 | 28,900 USD |
| Después (solo CX-5) | 25 | 34,955 USD |

La mediana estaba **6,000 USD abajo** porque la CX-30 es un auto más chico y más barato. Para alguien que quiere saber si un precio es justo, eso cambia la conclusión.

## Cómo funciona, paso a paso

### 1. Cómo compara modelos la herramienta: "tokens"

Comparar textos de autos es difícil: el usuario escribe "F 150" y el anuncio dice "F-150 XLT"; escribe "Huracán" y el anuncio dice "Huracan EVO". Por eso, desde la fase 2, la herramienta no compara el texto tal cual. Lo parte en **tokens** (palabras sueltas, sin mayúsculas ni acentos) y pide que **todas las palabras pedidas estén en el anuncio**:

```python
make_tokens <= _tokens(listing.make)    # "<=" entre sets: "es subconjunto de"
and model_tokens <= _tokens(listing.model)
```

Así, "Highlander" encuentra "Highlander SE" y "F 150" encuentra "F-150 XLT". La fase 4 agregó quitar los acentos antes de partir (`unicodedata.normalize("NFKD", ...)`), porque "Huracán" se partía en "hurac" + "n".

### 2. El bug: el "5" de "2.5"

Los tokens se sacaban con esta expresión regular: "una o más letras o dígitos seguidos".

```python
_TOKEN = re.compile(r"[a-z0-9]+")
```

El punto no es letra ni dígito, así que **"2.5" se partía en "2" y "5"**:

```text
"CX-5"                        -> {"cx", "5"}
"CX-30 2.5 S Select Package"  -> {"cx", "30", "2", "5", "s", "select", "package"}
```

El primer set está completo dentro del segundo: "cx" viene del nombre y "5" viene de la **cilindrada** (2.5 litros). Para la herramienta, eso era una CX-5. Lo mismo pasaba con la "CX-50 2.5 Turbo" y con el Audi "RS 4", que encontraba "RS 5 4.2" (el "4" de "4.2").

### 3. La corrección: un número decimal es un solo token

```python
_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)+|[a-z0-9]+")
```

Se lee así: primero intenta "dígitos, punto, dígitos" (un número decimal completo); si no, toma letras o dígitos como antes. Ahora:

```text
"CX-30 2.5 S Select Package"  -> {"cx", "30", "2.5", "s", "select", "package"}
```

Ya no hay un "5" suelto, así que la CX-30 deja de coincidir con "CX-5". La regla de comparación ("todas las palabras pedidas deben estar") **no cambió**: solo cambió qué cuenta como palabra.

### 4. Por qué el punto solo se respeta entre dígitos: "ID.4"

El plan proponía otra expresión: `[a-z0-9]+(?:\.[0-9]+)*`, "letras o dígitos, y si sigue un punto con dígitos, también". El revisor encontró un caso real del dataset donde fallaba: el Volkswagen **"ID.4 Pro S"**. Con esa expresión, "ID.4" quedaba como un solo token `"id.4"`, y alguien que escribe "ID 4" o "ID-4" (`{"id", "4"}`) dejaba de encontrarlo.

"ID.4" no es un número decimal: es un nombre. Por eso la versión final exige **dígitos de los dos lados del punto**. "2.5" se queda junto; "ID.4" se sigue partiendo en "id" y "4". Hay una prueba para cada caso.

### 5. Las pruebas de regresión, primero

Una prueba de regresión demuestra que un bug ya corregido no vuelve. Las escribí **antes** de la corrección y las corrí sobre el código viejo para ver que fallaban por la razón correcta:

```text
FAILED test_engine_displacement_digits_do_not_match_the_model_name[cx5-vs-cx30-2.5]
FAILED test_engine_displacement_digits_do_not_match_the_model_name[cx5-vs-cx50-2.5]
FAILED test_engine_displacement_digits_do_not_match_the_model_name[rs4-vs-rs5-4.2]
FAILED test_displaced_models_stay_out_of_the_median
FAILED test_decimal_numbers_still_match_when_both_sides_have_them[displacement-without-letter]
```

La más importante es la de la mediana, porque prueba el **impacto** que describe el issue, no solo el detalle técnico:

```python
def test_displaced_models_stay_out_of_the_median() -> None:
    listings = [
        listing("Mazda", "CX-5 Touring", 2020, price=30_000.0),
        listing("Mazda", "CX-5 Grand Touring", 2020, price=34_000.0),
        listing("Mazda", "CX-30 2.5 S Select Package", 2020, price=20_000.0),
        ...
    ]

    result = search(listings, make="Mazda", model="CX-5", year=2020)

    assert result.total_matches == 2
    assert result.median_price == 32_000.0
```

Las pruebas que ya existían (palabras completas, guion, acentos de "Huracán") **no se tocaron** y siguen pasando: esa es la prueba de que la corrección de la fase 4 sigue funcionando.

### 6. Medir qué más cambia: coincidencias "perdidas" y "ganadas"

Cambiar cómo se parte el texto afecta a **todas** las búsquedas, no solo a la CX-5. Para saber cuánto, tomé cada modelo distinto del dataset (2,465 pares marca/modelo) y armé búsquedas realistas con su primera palabra y sus dos primeras palabras ("CX-5", "Grand Cherokee"...): 2,959 búsquedas. Para cada una comparé qué modelos encontraba antes y después.

- **Perdidas** = modelos que antes coincidían y ahora no.
- **Ganadas** = modelos que antes no coincidían y ahora sí.

| Estrategia | Búsquedas que pierden | Búsquedas que ganan |
|---|---|---|
| **Decimal como un solo token** (elegida) | **2** ("CX-5", "RS 4": el bug) | **12** |
| Palabras pedidas seguidas en el anuncio | 143 | 0 |
| Palabras pedidas al inicio del anuncio | 201 | 0 |

Las 12 ganadas son búsquedas que nombran la cilindrada sin su letra: "A3 2.0" ahora encuentra "A3 2.0T" y "Outback 2.5" encuentra "Outback 2.5i Limited". Antes no las encontraba porque "2.0T" se partía en "2" y "0t", y "0" no estaba ahí. Son coincidencias razonables, pero **también entran en la mediana**, así que se reportan. Decir "solo cambia el bug" habría sido falso.

Las otras dos estrategias también corregían la CX-5, pero rompían más de cien búsquedas que hoy funcionan bien. Por ejemplo, "Q5 Premium" dejaría de encontrar "Q5 2.0T Premium".

### 7. Repetir la evaluación sin confiar solo en el LLM

La especificación pide volver a correr la evaluación, porque se cambió una herramienta evaluada. Pero repetir 120 preguntas contra un LLM tiene ruido: Gemini ignora la temperatura y la consulta de `search_docs` cambia entre corridas (#16). Si un número se mueve 3 puntos, no sabes si fue el arreglo o el azar.

Por eso la evidencia principal es **determinista**: tomé cada llamada a `search_similar_listings` que quedó guardada en la evaluación (con sus argumentos exactos) y la volví a ejecutar con el código viejo (`main`) y con el nuevo, sobre los datos reales. Sin LLM de por medio, el resultado es siempre el mismo.

- Antes de comparar, verifiqué que la repetición con el código viejo reproduce exactamente las salidas que se guardaron en la corrida: 24 de 24. Así sé que la repetición es fiel.
- **Corrida 2** (la de la fase 4): 0 de 24 llamadas cambian. En `precio-cx5-millas` los dos proveedores solo llamaron a `estimate_price`, que no pasa por los tokens.
- **Corrida 3** (la nueva): 0 de 24 llamadas cambian, por la misma razón.

Además verifiqué que el LLM recibe **exactamente lo mismo** que en la corrida 2: los esquemas de las tres herramientas y el system prompt son idénticos byte por byte al commit de la corrida 2. Así, una diferencia entre corridas no se puede atribuir a un cambio de descripción.

La corrida 3 en vivo confirmó lo mismo. Los mismos 20 casos, 3 repeticiones y 2 proveedores (120 turnos), en las mismas condiciones que la corrida 2:

- Todas las métricas de calidad se movieron como mucho un turno por proveedor, salvo el "no sé" automático de NVIDIA (2 turnos menos).
- Los casos que cambiaron en alguna repetición son 5, y **ninguno llama a `search_similar_listings`**. Por ejemplo, en `memoria-seguro-obligatorio` NVIDIA se niega a contestar en las 3 repeticiones de las dos corridas; solo cambió la frase que usó para negarse, y con ella lo que detecta la heurística.
- La regla de decisión da el mismo resultado: **Gemini por defecto**, decidido en el paso 1 (calidad 97.5 % contra 90.0 % con la revisión manual).
- Gemini salió 4 veces más rápido (p50 de 5.9 s a 1.5 s). No fue el arreglo: la herramienta corre en milisegundos en la computadora y solo aparece en 4 de 20 casos. Fue el servicio de Google otro día. Lo dejé escrito para que nadie lo confunda con una mejora del código.

Y una prueba en vivo fuera de la evaluación, con Gemini: "¿Cuánto vale un Mazda CX-5 2020 automático con 50,000 km? Compáralo con anuncios reales" ahora devuelve 25 coincidencias, todas CX-5, con mediana de 34,955 USD.

## Por qué se eligió así

- **Corregir la causa, no el síntoma.** El problema no era "la CX-30" sino que un número decimal se partía en dos. Arreglar eso corrige la CX-5, la CX-50 y el RS 4 a la vez, sin listas de excepciones.
- **El cambio más pequeño que corrige el bug.** Es una línea. La regla de comparación, el contrato de la herramienta y su descripción para el LLM no cambiaron.
- **No se tiró información.** Otra opción era borrar las cilindradas antes de comparar. Pero entonces "A4 2.0T" encontraría cualquier A4. Guardar el número completo cuesta lo mismo y no pierde nada.
- **No se tocaron los datos.** El esquema tiene un campo `version`, y separar "CX-30" de "2.5 S Select Package" en `data/` sería lo "correcto" en teoría. Pero el dataset no trae esa columna: habría que adivinar dónde termina el modelo, y eso cambiaría los datos guardados y el entrenamiento del modelo de precios. Es mucho más grande que el bug.
- **Lo que quedó fuera, con issue.** "CX5" sin guion o "Mazda 3" contra "Mazda3" siguen sin encontrarse (#20), y el dataset tiene marcas partidas como "Land" + "Rover Range Rover" (#21). Son problemas reales, pero distintos a este, y cada uno cambiaría muchas búsquedas.

## Arquitectura y principios en esta fase

| Principio | Dónde se aplicó | Por qué |
|---|---|---|
| **KISS** | Una sola línea en `src/autoprice_copilot/tools/listings.py` (`_TOKEN`) | El bug venía de qué cuenta como palabra; cambiar eso basta. No hizo falta otro algoritmo de comparación |
| **DRY** | La herramienta tiene una sola implementación | El agente, el servidor MCP y la API reciben la corrección a la vez, sin tocar ninguno |
| **SOLID: S / separación de responsabilidades** | La corrección vive en `tools/`; los problemas del dataset quedaron como issue para `data/` (#21) | Comparar modelos es lógica de la herramienta. Limpiar el dataset es trabajo del mapeo, no un parche dentro de la herramienta |
| **YAGNI** | No se agregó un filtro de casos a `run_evals.py` ni reglas para variantes de escritura | Se corrió la evaluación completa con el script tal como está, y lo que no pide la fase quedó en issues |
| **Código limpio** | La expresión es una constante con nombre; el docstring de `_tokens` explica el *por qué* ("2.5" no debe dar un "5" que complete "CX-5"; "ID.4" se sigue partiendo) | El próximo que lea la expresión regular sabe qué caso la obligó a ser así |
| **Dependencias** | Solo cambió `tools/listings.py`, con la biblioteca estándar; `import-linter` sigue en 34 contratos | La capa de herramientas sigue sin depender de adaptadores concretos |

## Preguntas de entrevista

**1. ¿Cuál era la causa exacta del bug?**
La herramienta compara modelos por palabras: todas las palabras pedidas deben estar en el anuncio. Las palabras se sacaban con `[a-z0-9]+`, que corta en el punto, así que "2.5" se convertía en "2" y "5". "CX-5" pedía `{"cx", "5"}`, y "CX-30 2.5 S" tenía `{"cx", "30", "2", "5", "s"}`: estaban todas. El "5" no venía del nombre, venía de la cilindrada. La corrección fue tratar un número decimal como una sola palabra.

**2. ¿Por qué no usaste una comparación más estricta, como exigir que el modelo empiece con lo que pidió el usuario?**
Porque la medí antes de elegirla. Sobre 2,959 búsquedas realistas del dataset, exigir que las palabras estén al inicio rompía 201 búsquedas que hoy funcionan, como "Shelby GT500" contra "Mustang Shelby GT500". Exigirlas seguidas rompía 143, como "Q5 Premium" contra "Q5 2.0T Premium". La opción elegida solo quita las 2 búsquedas con el bug y agrega 12 coincidencias razonables. En un arreglo de mantenimiento, el criterio es corregir el bug moviendo lo menos posible.

**3. Dijiste que la corrección también "ganó" 12 coincidencias. ¿Eso no es un efecto secundario?**
Sí, y por eso lo reporté en lugar de decir "solo cambia el bug". Son búsquedas que nombran la cilindrada sin la letra, como "Outback 2.5" contra "Outback 2.5i Limited". Antes no coincidían porque "2.5i" se partía en "2" y "5i". Son coincidencias correctas, pero entran en la mediana, así que el usuario puede ver números distintos en esas búsquedas. Una de ellas quedó fijada en una prueba. Ser honesto sobre los cambios de comportamiento es parte de arreglar un bug.

**4. ¿Por qué una repetición determinista es mejor evidencia que volver a correr la evaluación con el LLM?**
Porque el LLM tiene ruido propio: Gemini ignora la temperatura y la consulta que escribe para buscar documentos cambia entre corridas. Con 60 turnos por proveedor, 5 puntos son 3 turnos, y eso puede pasar por azar. En cambio, si tomo los argumentos exactos que el LLM mandó y vuelvo a ejecutar la herramienta con el código viejo y el nuevo, el resultado no depende del azar. Primero verifiqué que el código viejo reproduce las salidas guardadas (24 de 24) y después medí cuántas cambian con el nuevo. La corrida en vivo se hizo de todos modos, pero como confirmación.

**5. ¿Cómo sabes que no rompiste la corrección de acentos de la fase 4?**
Por tres cosas. Primero, el código que quita los acentos (`unicodedata.normalize` y el filtro de marcas diacríticas) no se tocó; solo cambió la expresión que se aplica después. Segundo, las pruebas de la fase 4 ("Huracán" contra "Huracan EVO", "F-150" contra "F 150") siguen iguales y pasan. Tercero, en la evaluación el caso `comparacion-huracan-2020` sigue encontrando anuncios en las 6 repeticiones de la corrida 3, y su llamada da el mismo resultado con el código viejo y con el nuevo.
