---
description: Coordinator — decides on the plan of a phase or a maintenance issue
argument-hint: [phase-number | issue-N]
---

The work item is `$0`:
- A number N → **phase N**: folder `docs/flujo/fase-N/`, branch `fase-N-<topic>`, scope from the phase's row in `docs/PROYECTO.md`.
- `issue-N` → **maintenance issue #N**: folder `docs/flujo/issue-N/`, branch `fix/issue-N-<topic>`, scope from the issue (`gh issue view N`) and the triage in `docs/flujo/issue-N/00-triage.md`. Follow "Maintenance track" in `docs/PROYECTO.md`.

Below, `<folder>` is that folder and `<item>` is `$0`.

Read `<folder>/01-plan.md` and `<folder>/02-revision-antigravity.md`.

- `02` is required for every phase. For an issue it is required only if `<folder>/00-triage.md` says so.
- If a required file is missing, stop and tell the user which one.
- Otherwise write `<folder>/03-decision.md` (in English) in the format of your instructions. For an issue, also check that the plan has a regression test and still meets the triage rules; if it no longer does, the verdict is REJECTED with "needs-phase" and you tell the user.

Then move to **mentor mode** with the user (in Spanish). When you finish, tell them: "Siguiente: `/fase-implementa <item>` con el desarrollador".
