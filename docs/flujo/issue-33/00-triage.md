# Issue #33 — Triage

**Issue:** [#33](https://github.com/Ace-jorge/autoprice-copilot/issues/33) "Deploy the Streamlit demo publicly on Streamlit Community Cloud" (label `enhancement`).

## Track

**needs-phase.** Rule 1 fails: *"It adds no product feature."*

The other three rules were checked:

| Rule | Holds? | Evidence |
|---|---|---|
| 1. No product feature | **No** | A public demo link, a per-session question limit with its own UI message, and building the data at startup are new behavior the product does not have today. None of them fixes or updates something that already exists. |
| 2. No new technology or dependency | Yes, with a note | The draft adds no package (`pyproject.toml` and `uv.lock` are untouched). Streamlit Community Cloud is a new **hosting target**, not a library. It is free, so constraint 1 (zero cost) holds. Either way, rule 1 already sends the issue to a phase. |
| 3. No architecture or dependency-rule change | Yes | The draft runs the existing `scripts/` through `subprocess` and only checks paths from `Settings`, so `app/` still imports nothing from `data/`, `pricing/` or `rag/`. |
| 4. No contract change in `docs/PROYECTO.md` | Yes | The schema, `PriceModel`, `Retriever`, the public API and the constraints do not change. Two new optional settings in `config.py` are configuration, not a contract. |

## Summary and evidence

- The goal of the issue is a free public demo link for the portfolio. Its scope: copy root-level `st.secrets` into environment variables before `Settings()`; build the missing listings, price model and Chroma index at startup by running the existing scripts; a per-session question limit with Spanish messages; dependencies from `uv.lock` on Python 3.12; tests; deploy steps in both READMEs. Out of scope: deploying FastAPI or MCP, paid hosting, AWS/GCP/Azure.
- A draft already exists: commit `b98ffbb` on branch `feat/streamlit-cloud-deploy` (PR #32, **closed** without merging; the owner wrote "Superseded: this change will go through the formal flow as phase 12"). It touches `app/streamlit_app.py`, `config.py` (`demo_question_limit`, `demo_build_missing_data`), `.env.example`, `tests/fakes.py`, `tests/test_streamlit_app.py` and both READMEs. The draft is not on `main`. It is only a reference for the phase, not an approved implementation.
- Things the phase plan must cover (seen while triaging, not blocking for the triage itself):
  - `.gitignore` does not ignore `.streamlit/secrets.toml`. A deploy guide that tells the user to create that file locally risks committing keys (constraint 3).
  - Building at startup downloads the Hugging Face dataset and the embedding model, and loads `torch` + `sentence-transformers` on a free host with limited memory and disk. The plan must say how this fits, or what happens if it does not.
  - A per-session limit can be reset by reloading the page. That is acceptable for a minimal demo, as long as the README says so honestly and the provider fallback stays in place. A global or persistent counter would add state and complexity (YAGNI).
  - Tests must not run the real scripts or reach the internet: mock `subprocess.run` (constraint 4).
  - The READMEs must not show a "live demo" link until the app is really deployed. No placeholder that looks like a working link.

## Why it cannot be fixed in the maintenance track

The maintenance track is for fixing and updating what already exists. This issue delivers something new: a public deployment, with new behavior in the app (a question limit and building data at startup). Rule 1 exists so that new features go through a phase row that the user approves by merging it. The owner already said the same on PR #32.

## Proposed phase change

Add one row at the end of the "Phases" table. No pending phase is reordered (phases 8 to 11 have all started or finished).

| Phase | Deliverable | Technologies covered |
| --- | --- | --- |
| 12 | Deploy issue #33: a public Streamlit demo on Streamlit Community Cloud (free tier). Copy root-level app secrets into environment variables before `Settings()`, without changing local runs; build missing listings, price model and document index at startup by running the existing scripts (`app/` keeps the `import-linter` contracts); a per-session question limit with a Spanish message, to protect the free LLM quota; dependencies from the existing `uv.lock`; `.streamlit/secrets.toml` ignored by git. Tests without internet (scripts mocked) and deploy steps in both READMEs, stating honestly what the limit does and does not protect. Deploying the API or the MCP server, paid hosting and cloud providers are out of scope. The PR uses `Fixes #33` | Delivery, Deployment |

The note under the table changes to: "Phases 8 to 11 are maintenance: they fix open issues in the order the user chose (#13, #6, #21, #20). Phase 12 deploys the Streamlit demo (#33) and is the last one. Issues #7 and #16 stay open as documented known issues, with no phase planned; do not start them unless the user adds a phase. Issues #26 and #28 have not been triaged yet and go through the maintenance track."

(Open issues checked with `gh issue list` on 2026-12-11: #7, #16, #26, #28 and #33.)

## Next step

`/revisa-triage issue-33` in Antigravity.

## Spec change applied

Antigravity's verdict (`00b-revision-triage-antigravity.md`): **AGREE**, no blocking comments.

| Antigravity comment | Accepted or rejected | Reason |
|---|---|---|
| R1: do not assign a track to untriaged issues #26 and #28 in the note | Accepted | Only `/coord-triage` decides the track. The note now says "remain open, pending triage". |
| R2: keep "no `requirements.txt`, Python 3.12" from the issue in the row | Accepted | It is part of the issue's scope and avoids guesswork in the plan. |
| R3: "Prepare" instead of "Deploy", and no live-demo link until the owner deploys | Accepted | Only the owner can log in to Streamlit Community Cloud and set its secrets, so the PR cannot contain a real URL. A placeholder link would be dishonest. |
| O1: startup failure handling | Left for `01-plan.md` | It is a design detail of the plan, not scope. The plan must show a clear error if a startup script fails or the host runs out of resources. |

Phase 12 was checked as pending before the edit: no `docs/flujo/fase-12/` folder, no `fase-12` branch and no `fase-12` PR.

`git diff --stat docs/PROYECTO.md`: 1 file, 2 insertions, 1 deletion. Only the "Phases" table and its note changed:

- Line 268 (new): row for phase 12, as proposed above with R2 and R3 applied.
- Line 270 (changed): the note now names phase 12 (#33) as the last phase, keeps #7 and #16 as known issues with no phase, and says #26 and #28 remain open, pending triage.

Nothing else in `docs/PROYECTO.md` changed. Not committed: the developer opens the PR with `/spec-pr issue-33`, and the user approves the scope change by merging it.
