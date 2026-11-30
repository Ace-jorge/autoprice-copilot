---
description: Coordinator — reviews a pull request opened by a dependency bot (Dependabot, Renovate or similar)
argument-hint: [pr-number]
---

Review **pull request #$0**, following "Maintenance track → Dependency bot PRs" in `docs/PROYECTO.md`.

1. Read it with `gh pr view $0` (author, body, release notes the bot included), `gh pr diff $0` and `gh pr checks $0`. If the author is not a bot, stop: human PRs go through the normal flow.
2. Classify the update: **security** (it fixes an advisory), **patch**, **minor** or **major** version jump, or **new dependency**.
3. Check that the diff changes only what the PR says (the dependency files and the lock file) and that the new version still respects `docs/PROYECTO.md` (zero cost, licenses, the libraries allowed in each module).
4. Decide:
   - **APPROVED**: security fixes and patch updates with green CI; minor updates with green CI whose release notes have nothing that affects this project.
   - **ESCALATED**: every major update, any update that needs code changes, and anything with red CI that is not a flaky test. Open an issue (`gh issue create --label maintenance` or `--label needs-phase`, following the triage rules) that links the PR, and say which issue you opened.
   - **REJECTED**: an update that adds a new dependency, or that the project should not take (explain why).
5. Post your verdict as a PR comment that starts with "Coordinator verdict: APPROVED", "Coordinator verdict: ESCALATED to #N" or "Coordinator verdict: REJECTED", followed by the classification, the CI status and two or three lines of reasons (`gh pr comment $0 --body-file <temporary file>`; delete the file afterwards).

Then tell the user in Spanish what you decided and why, and the next step: "Siguiente: `/fase-corrige deps-$0` con el desarrollador".
