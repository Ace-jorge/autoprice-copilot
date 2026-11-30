---
description: Reviews the plan of the current phase or maintenance issue and writes 02-revision-antigravity.md
---

1. Identify the work item. If the user wrote one (for example "/revisa-plan 2" or "/revisa-plan issue-21"), use that one: a number N is folder `docs/flujo/fase-N/`, `issue-N` is folder `docs/flujo/issue-N/`. If not, use the most recently modified folder in `docs/flujo/` that has `01-plan.md` but not `02-revision-antigravity.md`.
2. Read `docs/PROYECTO.md`, `CLAUDE.md` and `01-plan.md` of that folder. For an issue, also read `00-triage.md` and the issue itself.
3. Review the plan with these questions:
   - Does it meet the constraints of `docs/PROYECTO.md`? (zero cost, HF data with a license, `CarFeatures`/`CarListing`/`PriceModel`, citations and "I don't know", tests without internet)
   - Are the technical decisions justified and as simple as possible (KISS, YAGNI)?
   - Does it respect the dependency rules and the ports-and-adapters style? Are concrete dependencies injected from `wiring.py`?
   - Does the test plan cover the main path and at least one error case?
   - Does it go outside its scope?
   - **Issue:** is the cause backed by evidence, does the regression test really prove the fix, and does the fix still meet the triage rules of "Maintenance track" in `docs/PROYECTO.md`?
4. Write `02-revision-antigravity.md` (in English) in that folder, in the format of the reviewer rule.
5. Do not modify any other file. When you finish, tell the user: "Revisión lista. Siguiente: `/coord-plan <item>` con el coordinador".
