# Cómo leer el estimado de AutoPrice Copilot

AutoPrice Copilot puede estimar el precio de un auto y compararlo con anuncios parecidos. Este documento explica qué significa ese estimado y cuáles son sus límites.

## Precio estimado y rango

El estimado viene con un precio central y un rango (mínimo y máximo). El rango es tan importante como el precio central: indica dónde suele caer el precio de autos con características parecidas. Un precio pedido dentro del rango es razonable; uno muy por arriba o por abajo merece una explicación.

## De dónde salen los datos

Por ahora, el modelo de precio se entrenó con anuncios de autos usados de Estados Unidos, con precios en dólares. Se usan como referencia para el mercado mexicano, mientras se conecta un modelo con datos de México. Por eso:

- El estimado está en dólares y **no se convierte a pesos**. Una conversión con el tipo de cambio no reflejaría el mercado mexicano.
- Los precios en México pueden ser distintos por impuestos, oferta y demanda.

## Comparación con anuncios

La comparación con anuncios parecidos muestra autos reales de la misma marca y modelo, en años cercanos, con su precio y la mediana de todos los que coinciden. La mediana es el precio del auto que queda a la mitad cuando se ordenan por precio, y no se distorsiona tanto por un anuncio muy caro o muy barato.

## Lo que el estimado no sabe

El modelo no conoce el estado físico del auto, su historial de choques, los adeudos ni el equipamiento exacto de la versión. Usa el estimado como punto de partida y ajústalo con la revisión del auto y sus documentos.

---

Documento de elaboración propia con fines de demostración. Verifica los detalles con el fabricante o la autoridad correspondiente.
