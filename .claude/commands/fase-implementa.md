---
description: Desarrollador — implementa una fase según la decisión del coordinador y abre su PR
argument-hint: [numero-de-fase]
---

Implementa la **fase $0**.

1. Lee `docs/flujo/fase-$0/03-decision.md`.
   - Si no existe, o el veredicto es RECHAZADO, **detente** y avísale al usuario.
   - Si existe, aplica el plan **con los cambios que pide el coordinador**, y nada más.
2. Actualiza `main` (`git checkout main` y `git pull`), crea la rama `fase-$0-<tema>` a partir de ahí y trabaja con commits pequeños (Conventional Commits).
3. Corre `uv run pytest`, `uv run ruff check .` y `uv run lint-imports` (si ya existen los contratos). Todos deben pasar.
4. Escribe `docs/flujo/fase-$0/04-implementacion.md` con:
   - Qué hiciste
   - Qué cambió respecto al plan y por qué
   - Cómo correrlo (comandos exactos para Windows/PowerShell; usa `<ruta-al-repo>`, nunca rutas locales)
   - Resultado de las pruebas
5. Escribe `docs/explicaciones/fase-$0.md` en español sencillo:
   - Qué problema resuelve
   - Cómo funciona paso a paso (con fragmentos cortos del código real)
   - Por qué se eligió así
   - Arquitectura y principios en esta fase
   - **5 preguntas de entrevista con su respuesta**
6. Haz commit de todo (incluidos los docs) y sube la rama: `git push -u origin fase-$0-<tema>`.
7. **Abre el PR** hacia `main` con `gh pr create --base main --title "Fase $0: <tema>" --body-file <archivo temporal>`. El cuerpo del PR, en español, lleva:
   - **Resumen**: 3 a 5 viñetas de lo que entrega la fase
   - **Tecnologías de la vacante que cubre**
   - **Cómo probarlo**: los comandos
   - **Documentación del flujo**: rutas a `01-plan.md`, `03-decision.md`, `04-implementacion.md` y `docs/explicaciones/fase-$0.md`
   - **Pruebas**: el resultado de pytest, ruff y lint-imports

   No incluyas rutas locales ni nada de `.env`. Borra el archivo temporal del cuerpo después de crear el PR.
8. Espera a que el CI del PR termine (`gh pr checks --watch`). Si falla, corrígelo en la misma rama antes de seguir.
9. Detente y di: "Fase $0 implementada. PR #<número> abierto con CI <verde/rojo>. Siguiente: `/revisa-codigo` en Antigravity".

No hagas merge todavía.
