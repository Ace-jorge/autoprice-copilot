---
description: Coordinator — applies an agreed scope change to the "Phases" table of PROYECTO.md
argument-hint: [issue-N]
---

Apply the scope change proposed for **$0**, following "Maintenance track → Scope changes" in `docs/PROYECTO.md`.

1. Read `docs/flujo/$0/00-triage.md` and `docs/flujo/$0/00b-revision-triage-antigravity.md`. If either is missing, or the triage track is not needs-phase, stop and tell the user.
2. **DISAGREE:** do not edit anything. Either revise `00-triage.md` (add a section "Revision X" that answers each point) and say "Siguiente: `/revisa-triage $0` en Antigravity", or, if you still disagree with Antigravity, explain both positions to the user in Spanish and let the user decide.
3. **AGREE:** before editing, check that every phase you will touch is pending: no folder `docs/flujo/fase-N/`, no branch (`git branch -a | grep fase-N`) and no PR (`gh pr list --state all --search fase-N`). If one is not pending, stop and tell the user.
4. Edit only the "Phases" table of `docs/PROYECTO.md` and the note under it, exactly as the proposal says (with Antigravity's agreed adjustments): add the row at the end, or reorder and renumber pending phases. Change nothing else in the file.
5. Check your edit with `git diff docs/PROYECTO.md`: only lines of the "Phases" table and its note may change. Add a section "Spec change applied" at the end of `00-triage.md` with the diff summary.
6. Do not commit. Tell the user in Spanish what changed and why, and the next step: "Siguiente: `/spec-pr $0` con el desarrollador; luego tú revisas y mergeas el PR".
