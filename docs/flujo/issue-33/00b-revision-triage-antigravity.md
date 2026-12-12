# Issue #33 — Triage review (Antigravity)

**Verdict: AGREE**

The triage is correct: issue #33 fails Rule 1 of the maintenance track (*"It adds no product feature"*) because a public cloud deployment, startup data bootstrapping, and a per-session question limit are new behavior rather than fixes to existing functionality. Adding Phase 12 at the end of the "Phases" table is the smallest scope change that solves #33, respects all constraints in `docs/PROYECTO.md` (zero cost, no committed data, no secrets in git, offline tests, existing `import-linter` boundaries), and does not touch any started or finished phase (phases 0–11 all exist in `docs/flujo/`).

Apply the small adjustments under **Recommended** when running `/coord-fase issue-33`.

## Blocking

None.

## Recommended

1. **Do not pre-assign the track of untriaged issues in the table note** (`00-triage.md`, "Proposed phase change", line 41)
   - **What is wrong:** The proposed note under the "Phases" table says: *"Issues #26 and #28 have not been triaged yet and go through the maintenance track."*
   - **Why it matters:** Saying they have not been triaged yet and simultaneously assigning them to the maintenance track contradicts the triage workflow in `docs/PROYECTO.md` ("Maintenance track"): only `/coord-triage` determines whether an issue is `maintenance` or `needs-phase`.
   - **Proposal:** Change that sentence to: *"Issues #26 and #28 remain open, pending triage."*

2. **Preserve the `no requirements.txt` and `Python 3.12` constraints from issue #33 in the Phase 12 row** (`00-triage.md`, "Proposed phase change", line 39)
   - **What is wrong:** Issue #33 explicitly scopes *"Dependencies from the existing uv.lock (no requirements.txt). Python 3.12."* The proposed row only says *"dependencies from the existing uv.lock"*.
   - **Why it matters:** Without stating `(no requirements.txt)` and `Python 3.12` in the deliverable, the developer may have to guess whether to generate a `requirements.txt` or which Python version to target/document for Streamlit Community Cloud.
   - **Proposal:** Update that clause to *"dependencies from the existing `uv.lock` (no `requirements.txt`, Python 3.12)"*.

3. **Clarify the deployment boundary and no-placeholder rule in the Phase 12 row** (`00-triage.md`, "Proposed phase change", line 39)
   - **What is wrong:** The row opens with *"Deploy issue #33: a public Streamlit demo on Streamlit Community Cloud (free tier)"* without reflecting the triage's own note (line 27) that the READMEs must not include a placeholder live-demo link before the owner actually deploys the app.
   - **Why it matters:** Because Streamlit Community Cloud requires account authentication and secret configuration by the repository owner, wording the deliverable as *"Deploy..."* can leave the developer guessing whether the PR must already contain a live URL.
   - **Proposal:** Reword the opening to *"Prepare issue #33: a public Streamlit demo for Streamlit Community Cloud (free tier)"* (or keep *"Deploy issue #33..."* and add *"without a placeholder live-demo link until deployed"* in the README clause).

## Optional

1. **Mention startup failure handling for the plan** (`00-triage.md`, line 24 and line 39)
   - **What is wrong:** The triage rightly flags the free-tier memory/disk risk of running `scripts/` (`datasets`, `scikit-learn`, `torch`, `sentence-transformers`, `chromadb`) at startup, but the row does not mention how startup failures should surface.
   - **Why it matters:** If a startup script fails or hits resource limits on the host, the app should show a clear error rather than an unhandled traceback (consistent with the clean-code error rule in `docs/PROYECTO.md`).
   - **Proposal:** Keep this for `01-plan.md` (no need to bloat the table row), or add *"with clear error handling if startup fails"* to the startup clause if helpful.
