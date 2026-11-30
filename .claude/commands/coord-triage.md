---
description: Coordinator — triages an open issue into the maintenance track or a new phase
argument-hint: [issue-number | all]
---

Triage **issue #$0** (`all` = every open issue that has neither the `maintenance` nor the `needs-phase` label), following "Maintenance track" in `docs/PROYECTO.md`.

For each issue:
1. Read it with `gh issue view N` and look at the code it mentions. Reproduce it if you can with read-only commands (tests, `git log`, `grep`).
2. Apply the four triage rules: no new feature, no new technology or dependency, no architecture or dependency-rule change, no change to a contract in `docs/PROYECTO.md`.
3. **All four hold → maintenance.** Add the label (`gh issue edit N --add-label maintenance`) and write `docs/flujo/issue-N/00-triage.md` (in English) with:
   - **Track**: maintenance
   - **Summary** of the problem and the evidence you found
   - **Priority**: high (wrong answers, data or security), medium or low, with one line of why
   - **Plan review by Antigravity**: required or not required. Require it when the fix touches more than one module, the agent or the prompt, data mapping or security.
   - **Constraints** the fix must respect
4. **Any rule fails → needs-phase.** Add the label `needs-phase`, comment on the issue which rule fails and why (`gh issue comment N`), write no file, and tell the user: only the user decides whether to add a phase to `docs/PROYECTO.md`.
5. If the issue is a duplicate, already fixed or not reproducible, do not close it: say so to the user with the evidence.

When you finish, list in Spanish each issue with its track and priority, in the order you recommend, and say the next step: "Siguiente: `/fase-plan issue-N` con el desarrollador".
