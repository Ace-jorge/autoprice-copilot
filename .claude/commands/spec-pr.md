---
description: Developer — opens the PR for a scope change the coordinator applied to PROYECTO.md
argument-hint: [issue-N]
---

Open the PR for the scope change of **$0**. You do not edit `docs/PROYECTO.md`: you only commit what the coordinator changed.

1. Read `docs/flujo/$0/00-triage.md` (it must have a section "Spec change applied") and `docs/flujo/$0/00b-revision-triage-antigravity.md` (it must say AGREE). If not, stop and tell the user.
2. Check `git diff docs/PROYECTO.md`: only lines of the "Phases" table and the note under it may change. If anything else changed, stop and tell the user.
3. Update `main` without losing those changes (`git stash`, `git checkout main`, `git pull`, `git stash pop`), create the branch `spec/$0-<topic>` and commit `docs/PROYECTO.md` and the files of `docs/flujo/$0/` (Conventional Commits, in English, for example `docs(spec): add phase N for #M`).
4. Push and open the PR to `main` with the title "docs(spec): <change> (from #N)". The body, in English, says what changes in the "Phases" table, why the issue needs a phase, and links `00-triage.md` and `00b-revision-triage-antigravity.md`. It does not use `Fixes #N`: the issue stays open until the new phase fixes it.
5. Wait for CI (`gh pr checks --watch`).
6. **Never merge this PR.** Stop and say: "PR #<número> abierto con el cambio de alcance. Siguiente: revísalo y mergéalo tú; después `/fase-plan` con la fase nueva".
