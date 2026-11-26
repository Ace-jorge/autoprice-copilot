---
description: Developer — writes the plan for a phase and stops
argument-hint: [phase-number]
---

Write the plan for **phase $0** according to `docs/PROYECTO.md`.

1. Read `CLAUDE.md`, `docs/PROYECTO.md` and, if they exist, `docs/flujo/` and `docs/explicaciones/` from the previous phases.
2. Check the open issues with `gh issue list --state open`. Include in the plan, citing their number (`#N`), the ones that belong to this phase's topic and, if you are going to fix them, say in which file; leave the rest open. If `gh` is not available, continue without them and say so in the plan.
3. Create `docs/flujo/fase-$0/01-plan.md` (in English) with these sections:
   - **Objective**: what the phase delivers and which job-opening technologies it covers
   - **Files**: which are created or modified, with one line on what each is for
   - **Technical decisions**: each one with the discarded alternatives and why
   - **Test plan**: what is tested and how external things are mocked
   - **Risks and open questions**
   - **Out of scope**
4. **Do not write code.** Stop and say: "Plan de fase $0 listo. Siguiente: `/revisa-plan` en Antigravity".

If it is phase 0, also confirm that `docs/PROYECTO.md` exists. If it does not, stop and tell the user.
