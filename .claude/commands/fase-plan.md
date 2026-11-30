---
description: Developer — writes the plan for a phase or a maintenance issue and stops
argument-hint: [phase-number | issue-N]
---

The work item is `$0`:
- A number N → **phase N**: folder `docs/flujo/fase-N/`, branch `fase-N-<topic>`, scope from the phase's row in `docs/PROYECTO.md`.
- `issue-N` → **maintenance issue #N**: folder `docs/flujo/issue-N/`, branch `fix/issue-N-<topic>`, scope from the issue (`gh issue view N`) and the triage in `docs/flujo/issue-N/00-triage.md`. Follow "Maintenance track" in `docs/PROYECTO.md`.

Below, `<folder>` is that folder and `<item>` is `$0`.

1. Read `CLAUDE.md`, `docs/PROYECTO.md` and, if they exist, `docs/flujo/` and `docs/explicaciones/` from previous work items.
2. **Phase:** check the open issues with `gh issue list --state open`. Include in the plan, citing their number (`#N`), the ones that belong to this phase's topic and that the triage marked `maintenance`, and say in which file you will fix them; leave the rest open. If `gh` is not available, continue without them and say so in the plan.
   **Issue:** read `<folder>/00-triage.md`. If it does not exist, or its track is not `maintenance`, **stop** and tell the user: "Falta el triage. Siguiente: `/coord-triage N` con el coordinador".
3. Create `<folder>/01-plan.md` (in English):
   - **Phase** — sections: **Objective** (what it delivers and which job-opening technologies it covers), **Files** (created or modified, one line each), **Technical decisions** (each with the discarded alternatives and why), **Test plan** (what is tested and how external things are mocked), **Risks and open questions**, **Out of scope**.
   - **Issue** — short, sections: **Cause** (with the evidence: a failing command, test or log), **Fix** (files and what changes), **Regression test** (the test that fails before the fix and passes after), **Risks**, **Out of scope**. If the fix would break a triage rule (new feature, new dependency, architecture or contract change), stop and say so instead of planning it.
4. **Do not write code.** Stop and say what comes next:
   - Phase, or an issue whose triage requires a plan review: "Plan de <item> listo. Siguiente: `/revisa-plan <item>` en Antigravity".
   - Issue whose triage says the plan review is not required: "Plan de <item> listo. Siguiente: `/coord-plan <item>` con el coordinador".

If it is phase 0, also confirm that `docs/PROYECTO.md` exists. If it does not, stop and tell the user.
