# Fase 10 — "Land" + "Rover": arreglar los datos donde entran

## Qué problema resuelve

El proyecto usa un dataset de Hugging Face (`vumichien/kagglex-cohort4`) con 54,273 anuncios de autos usados de Estados Unidos. Cada fila trae, entre otras cosas, la marca (`brand`) y el modelo (`model`). En la fase 9, al revisar los pares marca/modelo, aparecieron dos problemas de calidad que quedaron como el issue #21:

1. **Marcas de dos palabras partidas.** El dataset no dice "Land Rover" + "Range Rover Sport HSE". Dice **"Land"** + **"Rover Range Rover Sport HSE"**. Lo mismo con "Alfa" + "Romeo Stelvio Base" y "Aston" + "Martin Vantage". Consecuencia: si el usuario pedía anuncios de un "Land Rover", la herramienta `search_similar_listings` encontraba **0**, porque la marca del anuncio ("Land") no tiene la palabra "rover". Y el modelo de precios aprendía una marca llamada "Land".
2. **Filas con el modelo de otra marca.** Por ejemplo "Mazda" + "Santa Fe SE" (la Santa Fe es de Hyundai), "BMW" + "Cayenne Platinum Edition" (el Cayenne es de Porsche). Esas filas ensucian los datos con los que se entrena el modelo de precios.

La fase 10 corrige las dos cosas **en el mapeo de datos** (`src/autoprice_copilot/data/kagglex_cohort4.py`), documenta todo con números en `docs/DATOS.md`, reentrena el modelo de precios y repite la evaluación para reportar qué cambió.

## Cómo funciona, paso a paso

### 1. Investigar antes de corregir

La especificación pedía investigar primero: qué marcas están afectadas y cuántas filas toca cada caso. Con scripts desechables (no quedan en el repo; están pegados en `docs/flujo/fase-10/04-implementacion.md`) medí:

- Para cada marca, qué tan seguido el modelo empieza con la misma palabra. Solo tres marcas lo hacen **siempre**: "Land" (el modelo siempre empieza con "Rover"), "Alfa" ("Romeo") y "Aston" ("Martin"). Otras que casi siempre empiezan igual tienen un nombre real ahí: Tesla "Model 3", Rivian "R1S".
- Cuántas veces el mismo texto de modelo exacto aparece bajo varias marcas: 473 textos. "Camaro 2SS" tiene 414 filas de Chevrolet y 1 de RAM, 1 de Porsche y 1 de Toyota. Ese patrón (muchas filas en la marca real, una o dos sueltas en marcas al azar) es típico de datos **sintéticos**, y `docs/DATOS.md` ya decía que este dataset probablemente lo es.

### 2. Reunir las marcas partidas (una reparación, no un ajuste)

Una tabla explícita con las tres marcas, y una función que las reúne:

```python
TWO_WORD_MAKES = {"Land": "Land Rover", "Alfa": "Alfa Romeo", "Aston": "Aston Martin"}
```

```python
if make in TWO_WORD_MAKES:
    full_make = TWO_WORD_MAKES[make]
    if first_word != full_make.split()[1]:
        raise ValueError(f"make {make!r} is not followed by the rest of {full_make!r}")
    return full_make, rest
```

"Land" + "Rover Range Rover Sport HSE" se convierte en "Land Rover" + "Range Rover Sport HSE". Se compara la **primera palabra completa** (`model.split(maxsplit=1)`), no un prefijo, para que "Martini Edition" no se confunda con "Martin ...".

¿Por qué esto no viola la regla de "nunca ajustar un valor para que pase"? Porque no estoy inventando nada: la información ya está en la fila, solo está mal repartida entre dos columnas por un error de formato conocido de la fuente. Juntar "Land" y "Rover" no agrega ni quita datos.

### 3. Las filas que no se pueden reparar se saltan

Hay 26 filas donde reparar requeriría adivinar:

- 6 con marca partida pero sin su segunda palabra: "Land" + "Tahoe LT" (la Tahoe es de Chevrolet).
- 20 al revés: un modelo de Land Rover bajo otra marca, como "Ford" + "Rover LR2 Base".

No sé si lo que está mal es la marca o el modelo, ni si el precio corresponde a uno o al otro. Así que la función lanza un `ValueError` y la fila sigue el camino que ya existía desde la fase 1: se salta, se cuenta (`rows_skipped`) y se registra en el log con su id y el motivo:

```text
WARNING ...: Skipping row id=28334: model 'Rover LR2 Base' belongs to 'Land Rover', not 'Ford'
```

Si `brand` o `model` no son texto (por ejemplo, vienen vacíos como `None`), la función los devuelve tal cual y el esquema (`CarListing`) los rechaza como siempre. Sin esa protección, `None.split()` habría tronado el proceso con un `AttributeError`.

### 4. Descartar las filas de otra marca: la regla en una frase

> Si exactamente el mismo texto de modelo, versión incluida, aparece al menos 5 veces en otra marca, y al menos 5 veces más que en la marca de esta fila, la fila se descarta.

```python
HOME_MAKE_MIN_ROWS = 5
HOME_MAKE_MIN_RATIO = 5
```

```python
return (
    home_make != listing.make
    and home_rows >= HOME_MAKE_MIN_ROWS
    and home_rows >= HOME_MAKE_MIN_RATIO * make_counts[listing.make]
)
```

"Santa Fe SE" tiene 17 filas de Hyundai y 1 de Mazda: 17 ≥ 5 y 17 ≥ 5 × 1, así que la fila de Mazda se descarta. Con esta regla salen **619 filas**. Sumadas a las 26 saltadas, son 645 filas (1.2 % del total).

La función `discard_wrong_make_listings` se aplica después de reunir las marcas, cuenta sobre los dos splits juntos y está partida en funciones chicas: contar, elegir la marca "dueña" del texto, decidir y filtrar cada split. Cada fila descartada se registra en el log a nivel `DEBUG` y el total de cada split a nivel `INFO`, para que una descarga normal no imprima 619 líneas pero nada quede oculto.

### 5. Pruebas primero

Las pruebas nuevas se subieron **antes** que la corrección, y se comprobó que fallaban con el código viejo (20 de las nuevas fallaron). Usan filas en memoria y una fixture nueva, `tests/fixtures/kagglex_cohort4_quality_sample.csv`, con 21 filas **reales** del dataset (con sus ids). Algunos casos:

- "Land" + "Rover Range Rover 5.0L Supercharged" se reúne; "Aston" + "Martini Edition" se salta.
- 5 Hyundai "Santa Fe SE" + 1 Mazda "Santa Fe SE": se descarta la de Mazda.
- 10 Jeep "Grand Cherokee Limited" no descartan una Dodge "Grand Caravan SE" (solo se compara el texto completo).
- Un empate 5 contra 5 no descarta nada.
- La descarga completa de la fixture da exactamente los conteos esperados por split.
- En la prueba de la herramienta, una fila cruda "Land" + "Rover Range Rover Sport HSE" ya se encuentra al pedir "Land Rover" / "Range Rover Sport".

La fixture vieja de 30 filas no se tocó: muchas otras pruebas se construyen sobre ella. Una prueba nueva demuestra que pasa por la limpieza sin perder ninguna fila.

### 6. Reentrenar y medir con honestidad

| | Filas (train / validation) | MAE (USD) | R² | Cobertura del rango |
|---|---|---|---|---|
| Fase 1 | 43,418 / 10,855 | 14,863 | 0.120 | 79.6 % |
| Fase 10 | 42,920 / 10,708 | 14,916 | 0.119 | 79.7 % |

Las métricas **casi no se mueven**, y está bien que así sea: quité el 1.2 % de las filas, casi todas combinaciones raras. Pero el conjunto de validación también cambió, así que esa tabla no compara exactamente los mismos autos. Para eso hice un control: evalué el modelo viejo y el nuevo sobre las 10,252 filas de validación que quedaron idénticas. Resultado: MAE 14,656 contra 14,671. Es prácticamente lo mismo. El objetivo de la fase es tener datos correctos, no un número mejor, y el reporte lo dice así.

### 7. Repetir la evaluación

La fase cambió dos cosas que el LLM puede "ver": los anuncios que devuelve `search_similar_listings` y los precios que devuelve `estimate_price`, que ahora salen de un modelo reentrenado. Por eso se repitió la evaluación (corrida 4) en las mismas condiciones que la corrida 3. Antes de correrla comprobé que los esquemas de las herramientas y el prompt del sistema eran **idénticos byte por byte** a los de la corrida 3. Así, cualquier diferencia no se puede achacar a eso.

**Primero, la evidencia que no depende del LLM: la réplica.** Tomé cada llamada a herramienta grabada en la evaluación, con sus argumentos exactos, y la volví a correr con los datos viejos y con los nuevos, sin ningún LLM de por medio. Con los datos viejos se reproducen las 63 salidas grabadas, así que la réplica es fiel. Resultado:

- **0 de 24 búsquedas de anuncios cambian.** Ningún caso de la evaluación pregunta por un Land Rover ni por una combinación rara de marca y modelo.
- **Todas las estimaciones de precio cambian**, porque el modelo es otro. La mitad cambia 5.8 % o menos, y la que más cambia es la del Huracán 2022: +23 %.

**¿Ese 23 % es culpa de la limpieza?** Para saberlo hice un control: reentrené con los datos **viejos** quitando 498 filas al azar (las mismas que quita la limpieza de `train`), con tres semillas distintas. Las mismas preguntas se movieron de 2.8 % a 7.4 % de mediana, y en el peor caso hasta 20 %. Es decir, casi todo el cambio es la variación normal de reentrenar un modelo de árboles. El Huracán y la CX-5 se movieron un poco más que en cualquier control. La única fila de Lamborghini que se quitó era una "Lamborghini 570S Spider" (un modelo de McLaren) de 1.95 millones de USD. Quitar solo esa fila explica alrededor de 5 puntos del 23 %. Los autos raros y caros, con pocas filas, son los más sensibles, y esa limitación del baseline ya estaba documentada.

**Después, la corrida en vivo** (NVIDIA NIM y Gemini, en su capa gratuita, 120 turnos):

| | Gemini (corrida 3 → 4) | NVIDIA NIM (corrida 3 → 4) |
|---|---|---|
| Herramienta correcta | 98.3 % → 96.7 % | 85.0 % → 83.3 % |
| "No sé" correcto (con revisión manual) | 96.7 % → 96.7 % | 95.0 % → 91.7 % |
| Calidad (con revisión manual) | 97.5 % → 96.7 % | 90.0 % → 87.5 % |

Todo se movió a lo más uno o dos turnos, y ningún cambio viene de la limpieza: los casos que cambiaron no usan anuncios ni dependen del número del precio. Hubo un hallazgo nuevo de NVIDIA en `no-se-fin-vocho`. En 2 de las 3 repeticiones no llamó ninguna herramienta, pero escribió "he buscado en los documentos" y dio fechas sacadas de su propio conocimiento: una de ellas, "2013", es falsa. Lo reporté tal cual. La regla de decisión da el mismo resultado que antes: **Gemini se queda por defecto y NVIDIA NIM de respaldo**.

Por último, una prueba en vivo fuera de la evaluación: "¿Cuánto cuestan los Land Rover Range Rover Sport 2018 que se anuncian?". Gemini llamó a `search_similar_listings` con la marca "Land Rover" y obtuvo **417 anuncios, con mediana de 37,500 USD**. La misma llamada con los datos de la fase 9 daba **0**.

## Por qué se eligió así

- **Arreglar en `data/` y no en la herramienta.** Se podía hacer que `search_similar_listings` buscara "Land Rover" repartido entre marca y modelo. Pero el modelo de precios seguiría aprendiendo la marca "Land", y cualquier otro consumidor de los datos (MCP, API, y Radar en el futuro) tendría el mismo error. El error está en los datos, así que se corrige donde los datos entran a la app. `docs/PROYECTO.md` lo dice así: "cambiar la fuente de datos = escribir un mapeo nuevo, nada más".
- **Una tabla de tres marcas y no un detector automático.** Un detector ("toda marca cuyo modelo siempre empiece igual") también "reuniría" Rivian + "R1S" y rompería Tesla "Model 3". Tres líneas respaldadas por la investigación no pueden sorprender a nadie.
- **El texto completo y no la primera palabra.** "Santa Fe SE" identifica un auto; "Grand" no. Con la regla de la primera palabra, la Dodge Grand Caravan se habría descartado porque "Grand" es de la Jeep Grand Cherokee. Lo mismo el Lincoln LS (por el Lexus LS), el Lincoln Continental (por el Bentley Continental) y la Chevrolet 1500 Cheyenne (por la RAM 1500): 69 filas más, casi todas autos reales.
- **Proporción y no porcentaje.** Con "la marca dueña tiene al menos 90 % de las filas", "Mazda + Santa Fe SE" se salvaba. La razón es que otra fila equivocada (Toyota) bajaba la parte de Hyundai a 89 %. La proporción compara cada marca con la dueña por separado, así que una segunda fila mala no protege a la primera.
- **Precisión antes que exhaustividad.** Prefiero dejar una fila mala que descartar un auto real, porque cada fila descartada tiene que poder defenderse por sí sola. Por eso la regla no atrapa todo. Por ejemplo, 79 pares marca/modelo aparecen una sola vez en todo el dataset y no hay con qué compararlos. Eso queda escrito en `docs/DATOS.md` como limitación.
- **Contar en los dos splits juntos.** La regla nunca lee el precio, así que no hay fuga del objetivo (*target leakage*). Sí usa los textos de marca y modelo de `validation` para contar. Para una regla de limpieza de la fuente, fijada antes de entrenar, eso es aceptable. Además, la app sirve los dos splits juntos (`load_all_listings`), y una sola cuenta mantiene una fila dentro o fuera sin importar en qué split cayó. Contando solo `train` saldrían 612 filas en lugar de 619: 15 solo se descartan contando ambos y 8 solo contando `train`.
- **Por qué 5 y 5.** Es el par más chico que descarta los cuatro ejemplos del issue, y el resultado no cambia alrededor de él (con N=3 o N=5 salen las mismas 619). Son constantes del módulo y no de `config.py`, porque describen el ruido de esta fuente, igual que `MISSING_FUEL_MARKERS`. No son una opción de despliegue.

## Arquitectura y principios en esta fase

| Principio | Dónde se aplicó | Por qué |
|---|---|---|
| **Separación de responsabilidades / SOLID: S** | Todo el cambio de código está en `src/autoprice_copilot/data/kagglex_cohort4.py` | Las columnas crudas solo viven en `data/`. La herramienta, el modelo de precios y los puntos de entrada no cambiaron y reciben datos correctos a la vez |
| **"Cambiar la fuente = un mapeo nuevo"** | Las dos reglas están en el módulo de mapeo de esta fuente | Son específicas del ruido de kagglex. Si mañana llegan datos de Radar, su mapeo decide sus propias reglas |
| **KISS / YAGNI** | Tabla de 3 marcas, 2 constantes con nombre, sin módulo genérico `data/quality.py`, sin un segundo "guardia" para las filas descartadas | Es lo más simple que resuelve el issue. Si otra fuente necesita algo parecido, se generaliza entonces |
| **Reutilizar el camino existente** | Las filas irreparables lanzan `ValueError` y `map_rows` las salta, cuenta y registra como ya hacía | No se inventó un mecanismo nuevo de errores; además siguen bajo el límite del 5 % |
| **Código limpio** | Funciones chicas (`_count_makes_per_model`, `_home_make`, `_belongs_to_another_make`, `_discard_from_split`), constantes con comentario del *por qué*, `logging` y no `print` | Cada función hace una cosa y cabe en una pantalla |
| **Configuración sobre código (lectura deliberada)** | Los umbrales 5 y 5 quedan como constantes del módulo, no en `config.py` | Describen la fuente, no el despliegue; cambiarlos implica volver a documentar `docs/DATOS.md` |
| **Dependencias** | Ningún import nuevo entre capas; `import-linter` sigue en 34 contratos | `data/` sigue importando solo `schema` |

## Preguntas de entrevista

**1. ¿Por qué corregiste los datos en el mapeo y no en la herramienta de búsqueda, si el síntoma era que "Land Rover" daba 0 resultados?**

Porque el síntoma estaba en la búsqueda, pero el error estaba en los datos. Si solo parcho la herramienta, el modelo de precios sigue entrenando con una marca "Land" que no existe, y cada nuevo consumidor de los datos tendría que repetir el parche. En una arquitectura de puertos y adaptadores, el adaptador de la fuente es justo el lugar donde se traduce lo crudo al esquema del proyecto. Ahí se corrige una vez y todos reciben datos correctos.

**2. Dices que nunca ajustas un valor para que una fila pase, pero cambias "Land" por "Land Rover". ¿No es contradictorio?**

No. Reunir "Land" + "Rover ..." es reparar un error de formato conocido y sin ambigüedad: la información completa ya está en la fila, solo está repartida en dos columnas. Ajustar sería, por ejemplo, cambiar "Mazda + Santa Fe SE" a Hyundai, o adivinar la marca de "Ford + Rover LR2 Base". Ahí no sé qué parte está mal, así que esas filas se saltan o se descartan, se cuentan y se registran. Nunca se "arreglan" adivinando.

**3. ¿Cómo decidiste qué filas son "de otra marca" sin una lista de modelos por marca?**

Con una regla que cualquiera puede repetir: si exactamente el mismo texto de modelo, con versión, aparece al menos 5 veces en otra marca y al menos 5 veces más que en la marca de la fila, se descarta. Comparé alternativas con los datos reales. La regla por primera palabra descartaba autos reales como la Dodge Grand Caravan. La regla por porcentaje dejaba pasar uno de los ejemplos del issue. También medí la sensibilidad a los umbrales y revisé a mano los casos dudosos (por ejemplo, una Dodge Sprinter de 2001, cuando Dodge la vendió en EE. UU. desde 2003).

**4. Limpiaste los datos y el MAE casi no cambió. ¿Valió la pena?**

Sí. El objetivo era que los datos fueran correctos, no mejorar una métrica. Gracias a la fase, un usuario que pregunta por un Land Rover ya encuentra anuncios: 42 búsquedas pasaron de 0 resultados a tener resultados. Y el modelo ya no aprende una marca falsa. Que las métricas no se movieran también es información útil, porque confirma que las filas malas eran pocas y raras. Para no engañarme, comparé los dos modelos sobre las mismas 10,252 filas que no cambiaron: el MAE fue 14,656 contra 14,671.

**5. Si el modelo es casi igual, ¿por qué la estimación del Huracán cambió 23 %?**

Porque un modelo reentrenado da números distintos para el mismo auto aunque sus métricas globales no cambien. Un ensamble de árboles es sensible a qué filas exactas tiene, sobre todo en autos raros y caros con pocas filas. Para separar efectos hice un control: reentrené con los datos viejos quitando 498 filas al azar (las mismas que quita la limpieza). Con tres semillas, las mismas preguntas se movieron entre 2.5 % y 13.3 % en el Huracán, y hasta 20 % en otro caso. La limpieza lo movió un poco más (23 %), y quitar solo la fila equivocada de Lamborghini (una "570S Spider" de 1.95 millones de USD) explica alrededor de 5 % de eso. Lo reporté como hallazgo en vez de esconderlo: las estimaciones de autos raros son inestables, y eso es una limitación del baseline, no un error de la limpieza.
