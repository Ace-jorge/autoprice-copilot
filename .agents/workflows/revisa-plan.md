---
description: Revisa el plan de la fase actual y escribe 02-revision-antigravity.md
---

1. Identifica la fase. Si el usuario escribió un número (por ejemplo "/revisa-plan 2"), usa ese. Si no, usa la carpeta `docs/flujo/fase-N/` de número más alto que tenga `01-plan.md` pero no `02-revision-antigravity.md`.
2. Lee `docs/PROYECTO.md`, `CLAUDE.md` y `docs/flujo/fase-N/01-plan.md`.
3. Revisa el plan con estas preguntas:
   - ¿Cumple las restricciones de `docs/PROYECTO.md`? (costo cero, datos de HF con licencia, `CarListing`/`PriceModel`, citas y "no sé", pruebas sin internet)
   - ¿Las decisiones técnicas están justificadas y son lo más simples posible?
   - ¿El plan de pruebas cubre el camino principal y al menos un caso de error?
   - ¿Se sale del alcance de la fase?
4. Escribe `docs/flujo/fase-N/02-revision-antigravity.md` con el formato de la regla del revisor.
5. No modifiques ningún otro archivo. Al terminar, dile al usuario: "Revisión lista. Siguiente: `/coord-plan N` con el coordinador".
