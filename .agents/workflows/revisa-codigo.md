---
description: Revisa el código de la fase actual y escribe 05-revision-codigo-antigravity.md
---

1. Identifica la fase. Si el usuario escribió un número (por ejemplo "/revisa-codigo 2"), usa ese. Si no, usa la fase de número más alto que tenga `04-implementacion.md`.
2. Lee `docs/PROYECTO.md` y `docs/flujo/fase-N/04-implementacion.md`. Si existe `06-veredicto.md`, léelo también: es una ronda de correcciones.
3. Revisa el diff del PR de la fase contra `main` (`git diff main...<rama>`). Fíjate en:
   - Que las pruebas cubran el camino principal y al menos un caso de error
   - Que el LLM y las descargas estén mockeados en las pruebas
   - Manejo de errores cuando el LLM llama mal una herramienta o devuelve algo inesperado
   - Que no haya secretos, rutas absolutas ni código muerto (tampoco en la descripción del PR)
   - Que la app use solo `CarFeatures`/`CarListing` y `PriceModel`, y que `PriceModel` reciba `CarFeatures` (sin precio)
   - Que el RAG cite fuentes y responda "no sé" cuando no encuentra nada relevante
   - Que el código se pueda explicar: nada de abstracciones innecesarias
   - Reglas de dependencia: imports permitidos por capa y librerías externas confinadas a su adaptador (si existe, corre `uv run lint-imports`)
   - Principios: DRY sin abstracciones prematuras, SOLID (sobre todo S y D) y clean code (type hints, nombres, funciones cortas, errores explícitos, `logging`, sin números mágicos)
4. Escribe `docs/flujo/fase-N/05-revision-codigo-antigravity.md` con el formato de la regla del revisor. Si es una ronda de correcciones, agrega una sección nueva "Ronda X" en lugar de borrar la anterior.
5. No modifiques ningún otro archivo. Al terminar, dile al usuario: "Revisión de código lista. Siguiente: `/coord-codigo N` con el coordinador".
