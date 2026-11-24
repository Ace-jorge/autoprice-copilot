---
description: Desarrollador — implementa una fase según la decisión del coordinador
argument-hint: [numero-de-fase]
---

Implementa la **fase $0**.

1. Lee `docs/flujo/fase-$0/03-decision.md`.
   - Si no existe, o el veredicto es RECHAZADO, **detente** y avísale al usuario.
   - Si existe, aplica el plan **con los cambios que pide el coordinador**, y nada más.
2. Crea la rama `fase-$0-<tema>` a partir de `main` y trabaja con commits pequeños.
3. Corre `uv run pytest` y `uv run ruff check .`. Ambos deben pasar.
4. Escribe `docs/flujo/fase-$0/04-implementacion.md` con:
   - Qué hiciste
   - Qué cambió respecto al plan y por qué
   - Cómo correrlo (comandos exactos para Windows/PowerShell)
   - Resultado de las pruebas
5. Escribe `docs/explicaciones/fase-$0.md` en español sencillo:
   - Qué problema resuelve
   - Cómo funciona paso a paso (con fragmentos cortos del código real)
   - Por qué se eligió así
   - **5 preguntas de entrevista con su respuesta**
6. Haz commit de todo (incluidos los docs) y detente. Di: "Fase $0 implementada. Siguiente: `/revisa-codigo` en Antigravity".

No hagas merge a `main` todavía.
