---
description: Reviews the current phase's plan and writes 02-revision-antigravity.md
---

1. Identify the phase. If the user wrote a number (for example "/revisa-plan 2"), use that one. If not, use the `docs/flujo/fase-N/` folder with the highest number that has `01-plan.md` but not `02-revision-antigravity.md`.
2. Read `docs/PROYECTO.md`, `CLAUDE.md` and `docs/flujo/fase-N/01-plan.md`.
3. Review the plan with these questions:
   - Does it meet the constraints of `docs/PROYECTO.md`? (zero cost, HF data with a license, `CarFeatures`/`CarListing`/`PriceModel`, citations and "I don't know", tests without internet)
   - Are the technical decisions justified and as simple as possible (KISS, YAGNI)?
   - Does it respect the dependency rules and the ports-and-adapters style? Are concrete dependencies injected from `wiring.py`?
   - Does the test plan cover the main path and at least one error case?
   - Does it go outside the scope of the phase?
4. Write `docs/flujo/fase-N/02-revision-antigravity.md` (in English) in the format of the reviewer rule.
5. Do not modify any other file. When you finish, tell the user: "Revisión lista. Siguiente: `/coord-plan N` con el coordinador".
