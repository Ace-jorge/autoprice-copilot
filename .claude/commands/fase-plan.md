---
description: Desarrollador — escribe el plan de una fase y se detiene
argument-hint: [numero-de-fase]
---

Escribe el plan de la **fase $0** según `docs/PROYECTO.md`.

1. Lee `CLAUDE.md`, `docs/PROYECTO.md` y, si existen, `docs/flujo/` y `docs/explicaciones/` de las fases anteriores.
2. Crea `docs/flujo/fase-$0/01-plan.md` con estas secciones:
   - **Objetivo**: qué entrega la fase y qué tecnologías de la vacante cubre
   - **Archivos**: cuáles se crean o modifican, con una línea de para qué sirve cada uno
   - **Decisiones técnicas**: cada una con las alternativas descartadas y por qué
   - **Plan de pruebas**: qué se prueba y cómo se mockea lo externo
   - **Riesgos y dudas**
   - **Fuera de alcance**
3. **No escribas código.** Detente y di: "Plan de fase $0 listo. Siguiente: `/revisa-plan` en Antigravity".

Si es la fase 0, además confirma que `docs/PROYECTO.md` existe. Si no existe, detente y avísale al usuario.
