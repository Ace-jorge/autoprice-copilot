---
description: Reviews a coordinator's triage that says an issue needs a new phase, and writes 00b-revision-triage-antigravity.md
---

1. Identify the work item: the one the user wrote (for example "/revisa-triage issue-21"), or the most recently modified `docs/flujo/issue-N/` folder whose `00-triage.md` says needs-phase and has no `00b-revision-triage-antigravity.md`.
2. Read `docs/PROYECTO.md` (above all "Maintenance track" and "Phases"), `CLAUDE.md`, the issue itself and `00-triage.md`.
3. Review with these questions:
   - Does the issue really break a triage rule, or could it be fixed in the maintenance track? Over-escalating is also a finding.
   - Is the proposed phase change the smallest one that solves the issue? Does it add features, technologies or cost the project does not need?
   - Does it respect the constraints of `docs/PROYECTO.md` (zero cost, data licenses, architecture)?
   - Does it only add a phase at the end or reorder pending phases, never touching phases that started or finished?
   - Is the new row clear enough for the developer to plan it without guessing?
4. Write `00b-revision-triage-antigravity.md` (in English) in that folder. Start with the verdict, **AGREE** or **DISAGREE**, then the points in the format of the reviewer rule. With AGREE, list any small adjustment to the row the coordinator must apply.
5. Do not modify any other file. When you finish, tell the user: "Revisión del triage lista (<veredicto>). Siguiente: `/coord-fase issue-N` con el coordinador".
