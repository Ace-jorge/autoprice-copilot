---
description: Revisa el código de la fase actual y escribe 05-revision-codigo-antigravity.md
---

1. Identifica la fase. Si el usuario escribió un número (por ejemplo "/revisa-codigo 2"), usa ese. Si no, usa la fase de número más alto que tenga `04-implementacion.md`.
2. Lee `docs/PROYECTO.md` y `docs/flujo/fase-N/04-implementacion.md`. Si existe `06-veredicto.md`, léelo también: es una ronda de correcciones.
3. Revisa el diff de la rama de la fase contra `main`. Fíjate en:
   - Que las pruebas cubran el camino principal y al menos un caso de error
   - Que el LLM y las descargas estén mockeados en las pruebas
   - Manejo de errores cuando el LLM llama mal una herramienta o devuelve algo inesperado
   - Que no haya secretos, rutas absolutas ni código muerto
   - Que la app use solo `CarListing` y `PriceModel`
   - Que el RAG cite fuentes y responda "no sé" cuando no encuentra nada relevante
   - Que el código se pueda explicar: nada de abstracciones innecesarias
4. Escribe `docs/flujo/fase-N/05-revision-codigo-antigravity.md` con el formato de la regla del revisor. Si es una ronda de correcciones, agrega una sección nueva "Ronda X" en lugar de borrar la anterior.
5. No modifiques ningún otro archivo. Al terminar, dile al usuario: "Revisión de código lista. Siguiente: `/coord-codigo N` con el coordinador".
