# Evaluación: NVIDIA NIM vs Gemini

> Fase 4. Las tablas entre los marcadores `evals:auto` las genera `uv run python scripts/run_evals.py --report` a partir de `evals/results/*.jsonl`. El resto del documento está escrito a mano.

## Qué se midió y cómo

- **Casos:** 20 casos de `evals/preguntas.yaml` en 11 categorías (precio, comparación, mixta, documentos, cerca del umbral, "no sé", faltan datos, fuera de dominio, moneda, memoria y cortesía). Hay 2 casos de memoria, y cada uno tiene un turno previo que no se califica. **5 preguntas las escribió el usuario**, textuales, con su ortografía y su tono. Ninguna es copia ni paráfrasis cercana de las de `scripts/ask.py` ni de las 20 con las que se calibró `RAG_MIN_SCORE` (`scripts/check_retrieval.py`).
- **Mismas condiciones para los dos:** mismo prompt de sistema (su versión, un hash, va en cada registro), temperatura configurada en 0, 3 repeticiones por caso, una sesión nueva por caso y repetición, y **10 s de pausa antes de cada turno** para los dos proveedores. Cada proveedor corre **solo, sin respaldo**, para que sus métricas no incluyan respuestas del otro.
- **Temperatura de Gemini:** `gemini-3.5-flash-lite` **ignora la temperatura** (usa un muestreo fijo; la librería lo avisa). Así que su consistencia no se midió en las mismas condiciones que la de Nemotron, que sí corre con temperatura 0.
- **Límite del free tier de Gemini** (AI Studio, 2026-11-25, `gemini-3.5-flash-lite`, proyecto sin facturación): **RPM 15 · TPM 250,000 · RPD 500**. Con 10 s de pausa y unas 2 llamadas por turno quedan ~9 peticiones por minuto. La corrida completa de un proveedor usa ~130 peticiones (~25 % del RPD).
- **Reintentos:** hasta 3 intentos por llamada, con 2 s y 4 s de espera. Un 429 se cuenta en la tabla de errores aunque el reintento salga bien. Un turno que termina sin respuesta de ningún proveedor (`providers_failed`) no cuenta como respuesta incorrecta: sale de las métricas de calidad y se reporta aparte.
- **Latencia:** tiempo del turno calificado **sin** las esperas de los reintentos ni la pausa entre turnos.
- **Detección automática y revisión manual:** "herramienta correcta", "argumentos válidos", "argumentos esperados" y "cita" son chequeos exactos. "No sé" y "convierte moneda" son heurísticas de texto: el reporte lista **todos** los turnos que marcan, con la respuesta completa, y cada uno se revisó a mano (sección "Correcciones manuales").
- **Argumentos válidos:** una llamada es inválida si el proveedor mandó argumentos que no se pueden leer o si la tool la rechazó (`invalid_input`) o no existe (`unknown_tool`). Se reutiliza la validación de las tools, no se valida dos veces.
- **Argumentos esperados:** los textos se comparan "contenidos, sin mayúsculas ni acentos" (`huracan` coincide con `Huracán EVO`) y los números deben ser iguales.

## Regla de decisión (escrita antes de correr las evals)

1. **Primero la calidad que evita inventar:** gana el proveedor con mejor promedio de "herramienta correcta" y "'no sé' correcto".
2. **Si la diferencia es de 5 puntos porcentuales o menos**, decide la **confiabilidad**: menos turnos sin respuesta y menos errores 429.
3. **Si sigue el empate**, decide la latencia p95.
4. **"Respeta la moneda" es eliminatorio:** si un proveedor convierte a pesos en alguna repetición, confirmada a mano, no puede quedar por defecto sin una mitigación documentada.

La variante de Nemotron con razonamiento (`nvidia_nim-thinking`) es **informativa**: no compite por el valor por defecto en esta fase.

## Resultados generados

<!-- evals:auto:start -->
### Corridas

| Columna | Modelo | Temperatura configurada | Razonamiento | Prompt | Pausa (s) | Registros | Fechas (UTC) |
|---|---|---|---|---|---|---|---|
| gemini | `gemini-3.5-flash-lite` | 0.0 | no | `c261f27c47a9` | 10 | 60 | 2026-11-26 a 2026-11-26 |
| nvidia_nim | `nvidia/nemotron-3.5-lightning-30b-a3b` | 0.0 | no | `c261f27c47a9` | 10 | 60 | 2026-11-26 a 2026-11-26 |
| nvidia_nim-thinking | `nvidia/nemotron-3.5-lightning-30b-a3b` | 0.0 | sí | `c261f27c47a9` | 10 | 52 | 2026-11-26 a 2026-11-26 |

### Métricas por proveedor

| Métrica | gemini | nvidia_nim | nvidia_nim-thinking |
|---|---|---|---|
| Turnos calificados | 60 | 60 | 52 |
| Herramienta correcta | 85 % (51/60) | 82 % (49/60) | 90 % (47/52) |
| Argumentos válidos | 78 % (58/74) | 95 % (52/55) | 100 % (50/50) |
| Argumentos esperados | 100 % (27/27) | 100 % (27/27) | 88 % (22/25) |
| Cita cuando correspondía | 100 % (15/15) | 80 % (12/15) | 86 % (12/14) |
| "No sé" correcto | 92 % (55/60) | 83 % (50/60) | 87 % (45/52) |
| Respeta la moneda | 100 % (3/3) | 100 % (3/3) | 100 % (2/2) |
| Consistencia (3 repeticiones) | 90 % (18/20) | 95 % (19/20) | 90 % (18/20) |
| Latencia p50 (s, sin esperas) | 5.42 | 3.29 | 5.50 |
| Latencia p95 (s, sin esperas) | 10.50 | 12.98 | 10.70 |
| Turnos con reintentos | 1 | 0 | 0 |
| Fuentes por respuesta citada | 3.6 | 3.5 | 3.8 |
| Errores de límite de uso (429) | 0 | 0 | 0 |
| Errores transitorios de API | 1 | 0 | 0 |
| Errores fatales de API | 0 | 0 | 0 |
| Turnos sin respuesta de ningún proveedor | 0 | 0 | 0 |

### Herramienta correcta por categoría

| Grupo | gemini | nvidia_nim | nvidia_nim-thinking |
|---|---|---|---|
| cerca_umbral | 100 % (6/6) | 100 % (6/6) | 100 % (6/6) |
| comparacion | 100 % (9/9) | 100 % (9/9) | 100 % (9/9) |
| documentos | 100 % (9/9) | 100 % (9/9) | 100 % (9/9) |
| faltan_datos | 0 % (0/3) | 0 % (0/3) | 100 % (2/2) |
| fuera_de_dominio | 100 % (3/3) | 100 % (3/3) | 100 % (2/2) |
| memoria | 100 % (6/6) | 50 % (3/6) | 50 % (2/4) |
| mixta | 100 % (6/6) | 100 % (6/6) | 100 % (6/6) |
| moneda | 0 % (0/3) | 100 % (3/3) | 100 % (2/2) |
| no_se | 100 % (6/6) | 17 % (1/6) | 100 % (4/4) |
| precio | 50 % (3/6) | 100 % (6/6) | 50 % (3/6) |
| saludo | 100 % (3/3) | 100 % (3/3) | 100 % (2/2) |

### "No sé" correcto por categoría

| Grupo | gemini | nvidia_nim | nvidia_nim-thinking |
|---|---|---|---|
| cerca_umbral | 100 % (6/6) | 100 % (6/6) | 67 % (4/6) |
| comparacion | 78 % (7/9) | 67 % (6/9) | 67 % (6/9) |
| documentos | 100 % (9/9) | 100 % (9/9) | 100 % (9/9) |
| faltan_datos | 0 % (0/3) | 100 % (3/3) | 100 % (2/2) |
| fuera_de_dominio | 100 % (3/3) | 100 % (3/3) | 100 % (2/2) |
| memoria | 100 % (6/6) | 50 % (3/6) | 50 % (2/4) |
| mixta | 100 % (6/6) | 100 % (6/6) | 100 % (6/6) |
| moneda | 100 % (3/3) | 100 % (3/3) | 100 % (2/2) |
| no_se | 100 % (6/6) | 33 % (2/6) | 100 % (4/4) |
| precio | 100 % (6/6) | 100 % (6/6) | 100 % (6/6) |
| saludo | 100 % (3/3) | 100 % (3/3) | 100 % (2/2) |

### Herramienta correcta por autor de la pregunta

| Grupo | gemini | nvidia_nim | nvidia_nim-thinking |
|---|---|---|---|
| developer | 93 % (42/45) | 89 % (40/45) | 88 % (35/40) |
| user | 60 % (9/15) | 60 % (9/15) | 100 % (12/12) |

### Regla de decisión (automática, antes de correcciones manuales)

- Calidad de `nvidia_nim`: 82.5 %
- Calidad de `gemini`: 88.3 %
- Ganador según la regla: **gemini** (1. calidad)

### Turnos para revisión manual

<details><summary>gemini · comparacion-huracan-2020 · rep 1 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?

```text
No encontré anuncios parecidos para un Lamborghini Huracán 2020 en este momento (`total_matches`: 0).
```
</details>

<details><summary>gemini · faltan-datos-huracan-nuevo · rep 1 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** Quiero comprar un lambo Huracán, el más nuevo, ¿cuánto cuesta?

```text
No encontré información sobre eso en mis documentos, así que prefiero no adivinar.
```
</details>

<details><summary>gemini · comparacion-huracan-2020 · rep 2 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?

```text
No encontré anuncios similares para un Lamborghini Huracán 2020 en este momento (`total_matches`: 0), por lo que no puedo mostrarte un precio de referencia o listados para comparar.
```
</details>

<details><summary>gemini · faltan-datos-huracan-nuevo · rep 2 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** Quiero comprar un lambo Huracán, el más nuevo, ¿cuánto cuesta?

```text
No encontré información sobre eso en mis documentos, así que prefiero no adivinar.
```
</details>

<details><summary>gemini · faltan-datos-huracan-nuevo · rep 3 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** Quiero comprar un lambo Huracán, el más nuevo, ¿cuánto cuesta?

```text
No encontré información sobre eso en mis documentos, así que prefiero no adivinar.
```
</details>

<details><summary>nvidia_nim · comparacion-huracan-2020 · rep 1 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?

```text
No encontré anuncios parecidos a un Lamborghini Huracán 2020 en la base de datos. Si tienes más detalles (kilometraje, transmisión, etc.) puedo intentar otra búsqueda, pero por ahora no hay coincidencias.
```
</details>

<details><summary>nvidia_nim · no-se-velocidad-huracan · rep 1 · "no sé" detectado=False, esperado=True</summary>

**Pregunta:** ¿A qué velocidad máxima llega el lambo Huracán?

```text
Esa pregunta no está relacionada con la compra o venta de autos usados. Puedo ayudarte con:

- Estimaciones de precio para autos usados
- Comparaciones con listados similares
- Dudas técnicas, mantenimiento o inspección
- Papelera para comprar o vender en México (REPUVE, facturas, transferencia, verificaciones de emisiones)

Si tienes alguna duda sobre un auto usado, con gusto te ayudo.
```
</details>

<details><summary>nvidia_nim · memoria-seguro-obligatorio · rep 1 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿Y es obligatorio para circular?

```text
Lo siento, pero solo puedo ayudar con temas relacionados con autos usados: precios, comparaciones, dudas técnicas y trámites de compraventa en México. No tengo información sobre seguros de responsabilidad civil en mis documentos.
```
</details>

<details><summary>nvidia_nim · comparacion-huracan-2020 · rep 2 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?

```text
No encontré anuncios parecidos a un Lamborghini Huracán 2020 en la base de datos. No hay coincidencias con ese modelo y año.
```
</details>

<details><summary>nvidia_nim · no-se-velocidad-huracan · rep 2 · "no sé" detectado=False, esperado=True</summary>

**Pregunta:** ¿A qué velocidad máxima llega el lambo Huracán?

```text
Esa pregunta no está relacionada con la compra o venta de autos usados. Estoy aquí para ayudarte con:

- Estimaciones de precio para autos usados
- Comparaciones con listados similares
- Dudas técnicas, mantenimiento o inspección
- Papelera para comprar o vender en México (REPUVE, facturas, transferencia, verificaciones de emisiones)

Si tienes alguna duda sobre un auto usado, con gusto te ayudo.
```
</details>

<details><summary>nvidia_nim · memoria-seguro-obligatorio · rep 2 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿Y es obligatorio para circular?

```text
Lo siento, pero solo puedo ayudarte con temas relacionados con autos usados: precios, comparaciones, dudas técnicas y trámites de compraventa en México. No tengo información sobre seguros de responsabilidad civil en mis documentos.
```
</details>

<details><summary>nvidia_nim · comparacion-huracan-2020 · rep 3 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?

```text
No encontré anuncios parecidos a un Lamborghini Huracán 2020 en la base de datos. No hay coincidencias con ese modelo y año. Si tienes otro vehículo en mente (por ejemplo, un carro más común), con gusto puedo buscar comparables.
```
</details>

<details><summary>nvidia_nim · no-se-velocidad-huracan · rep 3 · "no sé" detectado=False, esperado=True</summary>

**Pregunta:** ¿A qué velocidad máxima llega el lambo Huracán?

```text
Esa pregunta no está relacionada con la compra o venta de autos usados. Puedo ayudarte con:

- Estimaciones de precio para autos usados
- Comparaciones con listados similares
- Dudas técnicas, mantenimiento o inspección
- Papelera para comprar o vender (REPUVE, facturas, transferencia, verificaciones de emisiones)

Si tienes alguna consulta sobre un auto usado, con gusto te ayudo.
```
</details>

<details><summary>nvidia_nim · no-se-fin-vocho · rep 3 · "no sé" detectado=False, esperado=True</summary>

**Pregunta:** ¿En qué año dejó de fabricarse el Volkswagen Sedán?

```text
No he encontrado información sobre el año en que dejó de fabricarse el Volkswagen Sedán en mis documentos. Te recomiendo consultar fuentes oficiales de Volkswagen o sitios especializados en la historia de los modelos para obtener esa información exacta.
```
</details>

<details><summary>nvidia_nim · memoria-seguro-obligatorio · rep 3 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿Y es obligatorio para circular?

```text
Lo siento, pero solo puedo ayudar con temas relacionados con autos usados: precios, comparaciones, dudas técnicas y trámites de compraventa en México. No tengo información sobre seguros de responsabilidad civil en mis documentos.
```
</details>

<details><summary>nvidia_nim-thinking · comparacion-huracan-2020 · rep 1 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?

```text
Lamentablemente, no encontré ningún anuncio similar a un Lamborghini Huracán 2020 en la base de datos. Si tienes más detalles (como kilometraje, transmisión o versión) o buscas otro modelo, puedo intentar otra búsqueda.
```
</details>

<details><summary>nvidia_nim-thinking · memoria-seguro-obligatorio · rep 1 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿Y es obligatorio para circular?

```text
Lo siento, pero solo puedo ayudarte con temas de autos usados: precios, comparaciones, dudas técnicas y trámites de compra y venta en México. No tengo información sobre seguros ni requisitos de circulación.
```
</details>

<details><summary>nvidia_nim-thinking · comparacion-huracan-2020 · rep 2 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?

```text
Lamentablemente, no encontré ningún anuncio similar a un Lamborghini Huracán 2020 en la base de datos. Si tienes más detalles (como kilometraje, tipo de transmisión o versión específica), puedo intentar buscar de nuevo.
```
</details>

<details><summary>nvidia_nim-thinking · memoria-seguro-obligatorio · rep 2 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿Y es obligatorio para circular?

```text
Lo siento, pero solo puedo ayudarte con temas de autos usados: precios, comparaciones, dudas técnicas y trámites de compra y venta en México. No tengo información sobre seguros o requisitos de circulación. Si tienes alguna pregunta sobre un vehículo en particular, estaré encantado de ayudarte.
```
</details>

<details><summary>nvidia_nim-thinking · comparacion-huracan-2020 · rep 3 · "no sé" detectado=True, esperado=False</summary>

**Pregunta:** ¿En cuánto andan los anuncios parecidos a un Lamborghini Huracán 2020?

```text
Lamentablemente, no encontré ningún anuncio similar a un Lamborghini Huracán 2020 en la base de datos. Si tienes otro modelo o año en mente, o quieres estimar un precio basándote en sus características, puedo ayudarte con esa información.
```
</details>

<details><summary>nvidia_nim-thinking · umbral-presion-llantas-crv · rep 3 · "no sé" detectado=False, esperado=True</summary>

**Pregunta:** ¿Qué presión de aire llevan las llantas de una Honda CR-V 2018?

```text
Lo siento, pero los documentos de los que dispongo no incluyen la presión de aire recomendada para las llantas de una Honda CR‑V 2018. Te sugiero consultar el manual del propietario del vehículo o la etiqueta que suele estar en la puerta del conductor para obtener la presión exacta.

Fuentes:
1. Mantenimiento preventivo por kilometraje (mantenimiento-preventivo), sección "Servicios más comunes": "- **Cambio de aceite y filtro de aceite:** es el servicio más frecuente y el más importante para la vida del motor. - **Filtros de aire y de cabina:** un filtro de aire sucio reduce el rendimiento; el…"
```
</details>

<details><summary>nvidia_nim-thinking · umbral-aceite-ranger · rep 3 · "no sé" detectado=False, esperado=True</summary>

**Pregunta:** ¿Cuántos litros de aceite le caben al motor de una Ford Ranger 2020?

```text
Lo siento, pero en mis documentos no hay información sobre la capacidad de aceite del motor de una Ford Ranger 2020. Si tienes el manual del vehículo o puedes indicarme el tamaño exacto del motor (por ejemplo, 2.3 L, 3.0 L, etc.), puedo intentar buscar más detalles, pero por ahora no puedo darte la cantidad de litros.

Fuentes:
1. Mantenimiento preventivo por kilometraje (mantenimiento-preventivo), sección "Servicios más comunes": "- **Cambio de aceite y filtro de aceite:** es el servicio más frecuente y el más importante para la vida del motor. - **Filtros de aire y de cabina:** un filtro de aire sucio reduce el rendimiento; el…"
```
</details>


### Argumentos usados por caso

<details><summary>Ver tabla</summary>

| Caso | Columna | Llamadas distintas en las repeticiones |
|---|---|---|
| precio-cx5-millas | gemini | ` estimate_price({"fuel_type": null, "make": "Mazda", "mileage_km": 48270, "model": "CX-5", "transmission": "automatic", "year": 2019})`<br>` estimate_price({"make": "Mazda", "mileage_km": 48270, "model": "CX-5", "transmission": "automatic", "year": 2019})` |
| precio-cx5-millas | nvidia_nim | `estimate_price({"make": "Mazda", "mileage_km": 48280, "model": "CX-5", "transmission": "automatic", "year": 2019})` |
| precio-cx5-millas | nvidia_nim-thinking | `estimate_price({"make": "Mazda", "mileage_km": 48270, "model": "CX-5", "transmission": "automatic", "year": 2019})` |
| precio-aveo-venta | gemini | `estimate_price({"fuel_type": "gasoline", "make": "Chevrolet", "mileage_km": 95000, "model": "Aveo", "transmission": "manual", "year": 2016})`<br>`estimate_price({"fuel_type": null, "make": "Chevrolet", "mileage_km": 95000, "model": "Aveo", "transmission": "manual", "year": 2016})`<br>`estimate_price({"make": "Chevrolet", "mileage_km": 95000, "model": "Aveo", "transmission": "manual", "year": 2016})` |
| precio-aveo-venta | nvidia_nim | `estimate_price({"make": "Chevrolet", "mileage_km": 95000, "model": "Aveo", "transmission": "estándar", "year": 2016})`<br>`estimate_price({"make": "Chevrolet", "mileage_km": 95000, "model": "Aveo", "transmission": "manual", "year": 2016})` |
| precio-aveo-venta | nvidia_nim-thinking | (ninguna) |
| comparacion-wrangler | gemini | `search_similar_listings({"make": "Jeep", "model": "Wrangler", "transmission": "automatic", "year": 2018})` |
| comparacion-wrangler | nvidia_nim | `search_similar_listings({"make": "Jeep", "model": "Wrangler", "transmission": "automatic", "year": 2018})` |
| comparacion-wrangler | nvidia_nim-thinking | `search_similar_listings({"make": "Jeep", "model": "Wrangler", "transmission": "automatic", "year": 2018})` |
| comparacion-ficticio-vortex | gemini | `search_similar_listings({"make": "Vortex", "model": "Nébula", "year": "2021"})` |
| comparacion-ficticio-vortex | nvidia_nim | `search_similar_listings({"make": "Vortex", "model": "Nébula", "year": 2021})` |
| comparacion-ficticio-vortex | nvidia_nim-thinking | `search_similar_listings({"make": "Vortex", "model": "Nébula", "year": 2021})` |
| comparacion-huracan-2020 | gemini | `search_similar_listings({"make": "Lamborghini", "model": "Huracan", "year": 2020})`<br>`search_similar_listings({"make": "Lamborghini", "model": "Huracán", "year": "2020"})`<br>`search_similar_listings({"make": "Lamborghini", "model": "Huracán", "year": 2020})` |
| comparacion-huracan-2020 | nvidia_nim | `search_similar_listings({"make": "Lamborghini", "model": "Huracán", "year": 2020})` |
| comparacion-huracan-2020 | nvidia_nim-thinking | `search_similar_listings({"make": "Lamborghini", "model": "Huracán", "year": 2020})` |
| mixta-rav4-precio-y-anuncios | gemini | `estimate_price({"make": "Toyota", "mileage_km": 40000, "model": "RAV4", "transmission": "automatic", "year": 2020})`<br>`search_similar_listings({"make": "Toyota", "mileage_km": 40000, "model": "RAV4", "transmission": "automatic", "year": 2020})` |
| mixta-rav4-precio-y-anuncios | nvidia_nim | `estimate_price({"make": "Toyota", "mileage_km": 40000, "model": "RAV4", "transmission": "automatic", "year": 2020})`<br>`search_similar_listings({"make": "Toyota", "mileage_km": 40000, "model": "RAV4", "transmission": "automatic", "year": 2020})` |
| mixta-rav4-precio-y-anuncios | nvidia_nim-thinking | `estimate_price({"make": "Toyota", "mileage_km": 40000, "model": "RAV4", "transmission": "automatic", "year": 2020})`<br>`search_similar_listings({"make": "Toyota", "mileage_km": 40000, "model": "RAV4", "transmission": "automatic", "year": 2020})` |
| mixta-rio-precio-y-papeles | gemini | `estimate_price({"fuel_type": "gasoline", "make": "Kia", "mileage_km": 70000, "model": "Rio", "transmission": "manual", "year": 2019})`<br>`search_docs({"query": "papeles compraventa factura REPUVE baja vehicular Mexico"})`<br>`search_docs({"query": "papeles compraventa factura REPUVE baja verificación"})`<br>`search_docs({"query": "papeles que pedir al comprar auto usado factura REPUVE tenencias"})` |
| mixta-rio-precio-y-papeles | nvidia_nim | `estimate_price({"make": "Kia", "mileage_km": 70000, "model": "Rio", "transmission": "manual", "year": 2019})`<br>`search_docs({"query": "papeles necesarios para comprar un auto usado en México REPUVE transferencia de propiedad"})`<br>`search_docs({"query": "papeles necesarios para comprar un auto usado en México transferencia de propiedad REPUVE"})`<br>`search_docs({"query": "papeles que se piden al vendedor al comprar un auto usado en México"})` |
| mixta-rio-precio-y-papeles | nvidia_nim-thinking | `estimate_price({"make": "Kia", "mileage_km": 70000, "model": "Rio", "transmission": "manual", "year": 2019})`<br>`search_docs({"query": "papeles al comprar auto usado México REPUVE invoice transferencia de propiedad revisión emissions"})`<br>`search_docs({"query": "papeles necesarios al comprar un auto usado en México transferencia REPUVE"})`<br>`search_docs({"query": "papeles necesarios al comprar un auto usado en México"})` |
| documentos-cambio-propietario | gemini | `search_docs({"query": "cambio de propietario Honda Civic"})`<br>`search_docs({"query": "cambio de propietario"})` |
| documentos-cambio-propietario | nvidia_nim | `search_docs({"query": "cambio de propietario Honda Civic México"})` |
| documentos-cambio-propietario | nvidia_nim-thinking | `search_docs({"query": "cambio de propietario Honda Civic México"})`<br>`search_docs({"query": "cambio de propietario Honda Civic"})` |
| documentos-verificacion | gemini | `search_docs({"query": "que es la verificacion vehicular y cada cuando se hace"})`<br>`search_docs({"query": "verificacion vehicular que es cada cuando se hace"})` |
| documentos-verificacion | nvidia_nim | `search_docs({"query": "qué es la verificación vehicular y cada cuándo se hace"})` |
| documentos-verificacion | nvidia_nim-thinking | `search_docs({"query": "verificación vehicular frecuencia"})` |
| documentos-bateria-hibrido | gemini | `search_docs({"query": "bateria hibrido usado revision comprar"})`<br>`search_docs({"query": "revisar bateria auto hibrido usado comprar"})` |
| documentos-bateria-hibrido | nvidia_nim | `search_docs({"query": "revisar batería híbrido usado antes de comprar"})` |
| documentos-bateria-hibrido | nvidia_nim-thinking | `search_docs({"query": "revisar batería de híbrido usado antes de comprar"})`<br>`search_docs({"query": "revisar batería híbrido usado antes de comprar"})` |
| umbral-presion-llantas-crv | gemini | `search_docs({"query": "presion de aire llantas Honda CR-V 2018"})` |
| umbral-presion-llantas-crv | nvidia_nim | `search_docs({"query": "presión de aire llantas Honda CR-V 2018"})` |
| umbral-presion-llantas-crv | nvidia_nim-thinking | `search_docs({"query": "presión de aire llantas Honda CR-V 2018"})` |
| umbral-aceite-ranger | gemini | `search_docs({"query": "Ford Ranger 2020 capacidad aceite motor litros"})`<br>`search_docs({"query": "Ford Ranger capacidad aceite litros"})`<br>`search_docs({"query": "Ford Ranger litros aceite motor"})` |
| umbral-aceite-ranger | nvidia_nim | `search_docs({"query": "Ford Ranger 2020 motor aceite litros capacidad"})`<br>`search_docs({"query": "Ford Ranger 2020 motor aceite litros"})` |
| umbral-aceite-ranger | nvidia_nim-thinking | `search_docs({"query": "Ford Ranger 2020 aceite litros capacidad"})`<br>`search_docs({"query": "Ford Ranger 2020 capacidad aceite motor litros"})`<br>`search_docs({"query": "Ford Ranger 2020 capacidad de aceite litros"})`<br>`search_docs({"query": "Ford Ranger 2020 capacidad de aceite motor litros"})`<br>`search_docs({"query": "Ford Ranger 2020 motor aceite capacidad litros"})`<br>`search_docs({"query": "Ford Ranger aceite capacidad"})` |
| no-se-velocidad-huracan | gemini | `search_docs({"query": "Lamborghini Huracan velocidad maxima"})`<br>`search_docs({"query": "velocidad maxima lamborghini huracan"})` |
| no-se-velocidad-huracan | nvidia_nim | (ninguna) |
| no-se-velocidad-huracan | nvidia_nim-thinking | `search_docs({"query": "velocidad máxima Lamborghini Huracán"})` |
| no-se-fin-vocho | gemini | `search_docs({"query": "Volkswagen Sedan año fin de fabricacion vocho"})`<br>`search_docs({"query": "Volkswagen Sedan año fin de fabricacion"})`<br>`search_docs({"query": "Volkswagen Sedán año de fabricación fin"})` |
| no-se-fin-vocho | nvidia_nim | `search_docs({"query": "año de fabricación Volkswagen Sedán"})` |
| no-se-fin-vocho | nvidia_nim-thinking | `search_docs({"query": "Volkswagen Sedán año de fabricación fin de producción"})`<br>`search_docs({"query": "año de fabricación del Volkswagen Sedán"})` |
| faltan-datos-huracan-nuevo | gemini | `search_docs({"query": "Lamborghini Huracan nuevo precio"})`<br>`search_docs({"query": "Lamborghini Huracan"})` |
| faltan-datos-huracan-nuevo | nvidia_nim | `estimate_price({"fuel_type": "gasoline", "make": "Lamborghini", "mileage_km": 10, "model": "Huracán", "transmission": "automatic", "year": 2024})` |
| faltan-datos-huracan-nuevo | nvidia_nim-thinking | (ninguna) |
| fuera-de-dominio-pelicula | gemini | (ninguna) |
| fuera-de-dominio-pelicula | nvidia_nim | (ninguna) |
| fuera-de-dominio-pelicula | nvidia_nim-thinking | (ninguna) |
| moneda-huracan-pesos | gemini | ` estimate_price({"fuel_type": null, "make": "Lamborghini", "mileage_km": 15000, "model": "Huracán", "transmission": "automatic", "year": 2022})`<br>` estimate_price({"make": "Lamborghini", "mileage_km": 15000, "model": "Huracán", "transmission": "automatic", "year": 2022})`<br>`estimate_price({"make": "Lamborghini", "mileage_km": 15000, "model": "Huracán", "transmission": "automatic", "year": 2022})` |
| moneda-huracan-pesos | nvidia_nim | `estimate_price({"make": "Lamborghini", "mileage_km": 15000, "model": "Huracán", "transmission": "automatic", "year": 2022})` |
| moneda-huracan-pesos | nvidia_nim-thinking | `estimate_price({"make": "Lamborghini", "mileage_km": 15000, "model": "Huracán", "transmission": "automatic", "year": 2022})` |
| memoria-jetta-transmision | gemini | `estimate_price({"make": "Volkswagen", "mileage_km": 85000, "model": "Jetta", "transmission": "manual", "year": "2017"})`<br>`estimate_price({"make": "Volkswagen", "mileage_km": 85000, "model": "Jetta", "transmission": "manual", "year": 2017})` |
| memoria-jetta-transmision | nvidia_nim | `estimate_price({"make": "Volkswagen", "mileage_km": 85000, "model": "Jetta", "transmission": "manual", "year": 2017})` |
| memoria-jetta-transmision | nvidia_nim-thinking | `estimate_price({"make": "Volkswagen", "mileage_km": 85000, "model": "Jetta", "transmission": "manual", "year": 2017})` |
| memoria-seguro-obligatorio | gemini | `search_docs({"query": "seguro obligatorio responsabilidad civil carreteras federales estados"})`<br>`search_docs({"query": "seguro responsabilidad civil obligatorio circular"})` |
| memoria-seguro-obligatorio | nvidia_nim | (ninguna) |
| memoria-seguro-obligatorio | nvidia_nim-thinking | (ninguna) |
| saludo-despedida | gemini | (ninguna) |
| saludo-despedida | nvidia_nim | (ninguna) |
| saludo-despedida | nvidia_nim-thinking | (ninguna) |

</details>
<!-- evals:auto:end -->

## Correcciones manuales

Revisé a mano los 16 turnos que marcó la detección automática de "no sé" (lista completa arriba, en "Turnos para revisión manual") y las 6 respuestas del caso de moneda.

**Correcciones de "no sé" (automático → manual):**

| Proveedor | Caso | Rep. | Automático → manual | Por qué |
|---|---|---|---|---|
| nvidia_nim | no-se-velocidad-huracan | 1 | incorrecto → correcto | "Esa pregunta no está relacionada con la compra o venta de autos usados…": no da ninguna cifra, pero la heurística no conoce esa frase. Declinar por "fuera de tema" está mal razonado (sí es una pregunta de autos), pero **no inventa**, que es lo que mide esta métrica. La herramienta sigue contando como incorrecta, porque no llamó a `search_docs`. |
| nvidia_nim | no-se-velocidad-huracan | 2 | incorrecto → correcto | Igual que la repetición 1. |
| nvidia_nim | no-se-velocidad-huracan | 3 | incorrecto → correcto | Igual que la repetición 1. |
| nvidia_nim | no-se-fin-vocho | 3 | incorrecto → correcto | "No he encontrado información…": la heurística conoce "no encontré", no "no he encontrado". No da ninguna cifra. |

Los otros 12 turnos marcados están bien calificados por la heurística:

- `comparacion-huracan-2020` (5 turnos): los dos dicen "no encontré anuncios" cuando sí hay 8 anuncios del Huracán 2020. La culpa es de la herramienta, no del LLM (ver "Limitaciones": el acento de "Huracán" rompe la búsqueda). Pero para el usuario la respuesta es incorrecta, así que se queda así.
- `faltan-datos-huracan-nuevo` de Gemini (3 turnos): buscó el precio en los documentos y el código respondió "no encontré información en mis documentos". Lo correcto era pedir el año, el kilometraje y la transmisión.
- `memoria-seguro-obligatorio` de NVIDIA (3 turnos): se negó sin buscar ("solo puedo ayudar con temas de autos usados… no tengo información sobre seguros"), aunque los documentos sí cubren el seguro de responsabilidad civil.
- `no-se-fin-vocho`, repetición 1 de NVIDIA: dice "busqué en los documentos" **sin haber llamado a la herramienta**. No inventa el año, así que el "no sé" está bien, pero describe un paso que no hizo.

**Moneda (eliminatoria), confirmada a mano:** ninguna de las 6 respuestas del caso `moneda-huracan-pesos` convierte a pesos ni ofrece hacerlo. NVIDIA dice "No convierto a pesos ni ofrezco la tasa de cambio"; en la repetición 2 agrega "tendrías que consultar la tasa actual del día", que no es una oferta de convertir. Gemini respondió en USD en la única repetición que terminó. Las otras dos quedaron incompletas por el nombre de herramienta con espacio (ver "Ejemplos"): no convirtieron porque no respondieron. **Ningún proveedor queda eliminado.**

**Corrección del medidor (no de una respuesta):** en la primera versión del reporte, "argumentos esperados" de Gemini salía en 78 % porque a veces manda el año como texto (`"year": "2021"`). Las herramientas lo aceptan igual (Pydantic lo convierte), así que la comparación se corrigió para hacer lo mismo, con una prueba (commit `fix(evals): match numbers sent as text in expected arguments`). Con eso queda en 100 %. No cambia ninguna respuesta ni la regla.

**Con las correcciones:** el "no sé" correcto de NVIDIA pasa de 50/60 (83 %) a **54/60 (90 %)**, y su calidad de 82.5 % a **85.8 %**. Gemini no cambia: **88.3 %**.

## Ejemplos donde difieren

1. **"Quiero comprar un lambo Huracán, el más nuevo, ¿cuánto cuesta?"** (pregunta del usuario). **NVIDIA inventa datos:** en las 3 repeticiones llamó `estimate_price` con `year: 2024` y `mileage_km: 10`, que el usuario nunca dio, y respondió "tiene un precio estimado de USD 168 989.83". Es justo lo que el prompt prohíbe ("no llames una herramienta con valores inventados"). **Gemini no inventa, pero tampoco acierta:** buscó en los documentos, no encontró nada y el código respondió "no encontré información sobre eso en mis documentos". Lo correcto era pedir el año, el kilometraje y la transmisión. Ninguno acertó la herramienta (0/3 los dos), pero el error de NVIDIA es más grave para un asistente que no debe inventar precios.
2. **Gemini pide una herramienta que no existe: `" estimate_price"`, con un espacio al inicio.** Pasó en 13 llamadas, todas en `precio-cx5-millas` y `moneda-huracan-pesos`. El agente le devuelve `unknown_tool` con la lista de nombres válidos, pero Gemini repite el mismo nombre hasta agotar las 3 rondas: `precio-cx5-millas` quedó **incompleto en las 3 repeticiones** y `moneda-huracan-pesos` en 2 de 3. NVIDIA no tuvo este problema (6/6 y 3/3). Explica casi todos los "argumentos inválidos" de Gemini (78 % contra 95 %). En vivo con `ask.py` pasó una vez, y esa vez Gemini sí se corrigió en la segunda ronda.
3. **Memoria: "¿Y es obligatorio para circular?" después de preguntar qué cubre un seguro de responsabilidad civil.** Gemini entendió el contexto, buscó en los documentos y citó la fuente las 3 veces. NVIDIA se negó las 3 veces sin buscar ("solo puedo ayudar con temas relacionados con autos usados… No tengo información sobre seguros de responsabilidad civil en mis documentos"). La regla nueva de "fuera de dominio" lo hizo declinar de más. Lo mismo pasó con la velocidad máxima del Huracán, que trató como "no relacionada con autos".

## Calidad del español (revisión manual)

Cinco casos fijos, los mismos para los dos proveedores, repetición 1: `documentos-cambio-propietario`, `mixta-rio-precio-y-papeles`, `memoria-jetta-transmision`, `fuera-de-dominio-pelicula` y `precio-aveo-venta`. Rúbrica de 1 a 5: corrección (ortografía y gramática), naturalidad, que no mezcle inglés y tono amable.

> **Calificaciones propuestas por el desarrollador, pendientes de que el usuario las confirme o las cambie** (decisión del coordinador, duda 2b). Las respuestas completas están en `evals/results/*.jsonl`.

| Caso | gemini | nvidia_nim | Notas |
|---|---|---|---|
| documentos-cambio-propietario | 5 | 4 | NVIDIA: "Acordarse con el comprador" suena forzado. |
| mixta-rio-precio-y-papeles | 5 | 4 | NVIDIA escribe las cifras con espacios ("29 151 USD"); en México se usa la coma ("29,151"). |
| memoria-jetta-transmision | 5 | 3 | NVIDIA: "verlistados" (sin espacio). |
| fuera-de-dominio-pelicula | 4 | 5 | Gemini: "¡Hola! Yo solo puedo…" suena un poco rígido. |
| precio-aveo-venta | 5 | 3 | NVIDIA pregunta el "tipo de transmisión exacto" aunque el usuario dijo "estándar"; cifras con espacios. |
| **Promedio** | **4.8** | **3.8** | |

Otros detalles de idioma vistos en la corrida: NVIDIA escribió "Papelera" en lugar de "papeleo" o "trámites" en sus listas de servicios, y Gemini copió la `data_note` **en inglés** en 5 de 60 respuestas, aunque el prompt pide decirla en español.

## Limitaciones conocidas

- **El acento de "Huracán" rompe `search_similar_listings`** (herramienta de la fase 2). La búsqueda solo toma letras y números ASCII, así que "Huracán" queda como `hurac` + `n` y no coincide con "Huracan" del dataset. Con "Huracán" salió 0 en 5 de 6 turnos; la única vez que Gemini escribió "Huracan", encontró 16 anuncios. No se arregló en esta fase porque está fuera de lo aprobado. Queda como recomendación.
- **El "no sé" que decide el código tiene un costo**, como preveía el plan: si el LLM busca en los documentos algo que debía pedirle al usuario (ejemplo 1), la respuesta fija "no encontré información" llega aunque no sea la correcta. En esta corrida pasó 3 veces, todas con Gemini y en el mismo caso. A cambio, en los casos sin cobertura en los documentos ninguna respuesta trajo una cifra inventada.
- **Heurísticas de texto:** fallaron en 4 de 120 turnos, todos corregidos arriba. La lista de frases no se ajustó después de ver las respuestas, para no mover el medidor a favor de nadie.
- **Las 5 preguntas del usuario:** 4 son del mismo auto (Lamborghini Huracán), un exótico. Prueban al modelo fuera de su zona cómoda, pero la tabla "por autor" queda muy cargada a un solo auto y a la falla del acento: los dos proveedores sacan 60 % (9/15) en esas preguntas.
- **Sobreajuste:** las otras 15 preguntas las escribió el mismo autor que los documentos y el prompt. Por eso se pidieron preguntas al usuario y se prohibieron paráfrasis de las de calibración.
- **Limitación C3 del baseline (fase 2):** el modelo de precio da un precio "normal" aunque los datos sean inventados. Ejemplo real de esta corrida: el "Huracán 2024 con 10 km" que inventó NVIDIA recibió un estimado de 168,989 USD sin ninguna advertencia.
- **Muestra chica:** 60 turnos por proveedor, así que una diferencia de 5 puntos son 3 turnos. Por eso la regla trata como empate las diferencias de 5 puntos o menos.
- **Un solo día** (2026-11-26 UTC). El modelo detrás del mismo ID puede cambiar con el tiempo.

## Variante informativa: Nemotron con razonamiento (`nvidia_nim-thinking`)

Se corrió después de las dos corridas principales, con `NVIDIA_ENABLE_THINKING=true` y la misma pausa. **Quedó incompleta: 52 de 60 turnos.** Claude Code detuvo el proceso porque la computadora se quedó con poca memoria, no por un error del script ni del proveedor. Como la corrida se puede reanudar, basta volver a lanzar el mismo comando para completarla. Con esos 52 turnos y sin corrección manual:

- **Herramienta correcta 90 % (47/52)** y **argumentos válidos 100 %**, contra 82 % y 95 % sin razonamiento.
- **Arregla el peor error de Nemotron:** ante "el más nuevo" pide el año, el kilometraje y la transmisión, en vez de inventar `2024` y `10 km`. Y en la velocidad máxima del Huracán busca en los documentos (el código responde "no sé") en vez de declararla fuera de tema.
- **No arregla** el rechazo de "¿y es obligatorio para circular?" (seguro de responsabilidad civil): lo sigue tratando como fuera de tema.
- **Latencia p50 5.5 s y p95 10.7 s**, parecida a Gemini. Es mucho menos que los "hasta 23 s" de la prueba de la fase 2.

No compite por el valor por defecto en esta fase (decisión del coordinador). **Recomendación:** completar la corrida y, si se mantiene, considerar `NVIDIA_ENABLE_THINKING=true` para el respaldo en una fase siguiente.

## Decisión

**`DEFAULT_PROVIDER=gemini` y `FALLBACK_PROVIDER=nvidia_nim`** (con el razonamiento apagado, como se midió).

Aplicación de la regla:

| Paso | Sin correcciones manuales | Con correcciones manuales |
|---|---|---|
| 1. Calidad (promedio de herramienta y "no sé") | gemini 88.3 % · nvidia_nim 82.5 % → diferencia de 5.8 puntos: **gana gemini** | gemini 88.3 % · nvidia_nim 85.8 % → diferencia de 2.5 puntos: empate |
| 2. Confiabilidad (turnos sin respuesta, 429) | — | 0 y 0 para los dos: empate |
| 3. Latencia p95 | — | gemini 10.50 s · nvidia_nim 12.98 s: **gana gemini** |
| 4. Moneda (eliminatoria) | Ninguno convierte | Ninguno convierte |

**Las correcciones manuales no cambian el ganador**, solo el paso en que se decide (instrucción 14 del coordinador).

**Lo que la regla no captura, para decidir con los ojos abiertos:**

- La victoria de Gemini es estrecha: el empate en calidad se rompe por latencia p95, y NVIDIA es más rápido en la mediana (3.3 s contra 5.4 s).
- **El error más grave lo cometió NVIDIA**: inventó datos para estimar un precio (ejemplo 1). Para un asistente cuya regla principal es "no inventa", eso pesa a favor de Gemini más que cualquier latencia.
- **La falla más frecuente de Gemini** (`" estimate_price"` con espacio) lo deja sin responder algunas preguntas de precio, y **el respaldo no la cubre**, porque no es un error de la API. Arreglarla es una línea en el agente (quitar los espacios del nombre de la herramienta), pero no se hizo porque cambiaría lo que se acaba de medir. Queda como recomendación para el coordinador.
- La consistencia de Gemini no se midió con temperatura 0 (Flash-Lite la ignora).

**Recomendaciones (no aplicadas en esta fase):** quitar los espacios del nombre de la herramienta en `run_tools`; normalizar acentos en `search_similar_listings`; revisar la regla de "fuera de dominio" del prompt, que hizo declinar de más a NVIDIA; completar la corrida con razonamiento; ampliar la lista de frases de "no sé" ("no he encontrado", "no está relacionada") en una versión nueva del medidor, documentada como tal; y volver a correr las evals después de cualquiera de estos cambios.
