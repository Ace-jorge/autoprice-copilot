# Phase 12 — Coordinator verdict (code)

## Round 1

### Verdict

**APPROVED WITH CHANGES**

One wording fix in both READMEs (instruction 1), then merge. No code change.

### PR, CI and local checks

- **PR:** #35 "Phase 12: prepare the public Streamlit demo for Streamlit Community Cloud", branch `fase-12-streamlit-cloud`, head `2af7bb1`. The body has `Fixes #33`, no local paths and no secrets.
- **CI:** green. Both runs pass on Python 3.11 and 3.12 (`gh pr checks 35`).
- **Run by the coordinator on `fase-12-streamlit-cloud`:**
  - `uv run pytest`: **584 passed** (89.7 s)
  - `uv run ruff check .`: All checks passed!
  - `uv run ruff format --check .`: 97 files already formatted
  - `uv run lint-imports`: **34 kept, 0 broken**

### What I checked

- **Scope:** matches the phase 12 row. The diff touches no file the plan kept out (`pyproject.toml`, `uv.lock`, `Dockerfile`, `scripts/`, `wiring.py`): no new dependency and no `requirements.txt`.
- **Instructions of `03-decision.md`:** all 13 applied.
  - Every root-level scalar secret is copied, `bool` first, overwriting, as the first statement of `main()` after `set_page_config`.
  - `load_agent()` has no UI calls. `DemoDataBuildError` is raised from `CalledProcessError`/`OSError` and caught only in `main()`, which shows the script name, not its stderr, then calls `st.stop()`. Nothing catches `Exception`.
  - The concurrency guarantee is quoted from `cache_utils.py` with line numbers, so no lock was added.
  - Test secrets are restricted to `SETTINGS_ENV_VARS`, and the fixture removes them in teardown.
  - The `.gitignore` test reads the file.
  - The READMEs carry the no-billing caveat and no live-demo link.
- **Architecture:** `app/` adds only stdlib imports (`logging`, `os`, `subprocess`, `sys`, `pathlib`). The data check uses paths from `Settings` only.
- **Secrets:** `.streamlit/secrets.toml` is in both `.gitignore` and `.dockerignore`, and the `Dockerfile` copies `.streamlit/`, so the `.dockerignore` entry matters. The README template has placeholders only. Child processes get the keys through the inherited environment, never as arguments, and the error message does not echo stderr.
- **`.env.example`:** I checked that `DEMO_QUESTION_LIMIT=` (empty) parses to `None` thanks to `env_ignore_empty=True`. Copying `.env.example` to `.env` does not break startup.
- **Tests without internet:** `subprocess.run` and `wiring.build_agent` are replaced with fakes, and the paths point to `tmp_path`. The fake also asserts `check=True` and `cwd` at the repository root.
- **Evidence of a real run:** the cold build took 129 s with the real scripts and live LLMs, and the limit was enforced after 2 questions. The secrets file was shown as git-ignored and then deleted. Peak memory was 1.47 GB, which is honest about the 690 MB to 2.7 GB range of the host.
- **Out-of-scope findings:** none reported, and I found none. No new issue is needed.

### Reviewer's comments

| Comment | Accepted or rejected | Reason |
|---|---|---|
| O1: test that TOML sections are skipped | Rejected | The `isinstance` guards exclude dicts by construction, and `start_app()` restricts secret names to `SETTINGS_ENV_VARS`, so a section test would need extra plumbing to cover a branch that cannot fail. YAGNI. |
| O2: test the `OSError` branch of `build_data()` | Rejected | `OSError` and `CalledProcessError` share the same handler in one `except` tuple. The `CalledProcessError` test already covers it. |

### Instructions for the developer

1. In the "tested live / with mock" table of both READMEs, change the wording that refers to "this PR". After the merge a README has no PR, and the sentence becomes confusing.
   - `README.md`: "Prepared and tested with mocks; not deployed by this PR." → "Prepared and tested with mocks; **not deployed yet**."
   - `README.es.md`: "Preparado y probado con mocks; este PR no lo publica." → "Preparado y probado con mocks; **todavía no está publicado**."

   The rest of each row stays the same.
2. Commit `05-revision-codigo-antigravity.md` and this `06-veredicto.md` without modifying them, together with the change of instruction 1, and push to PR #35.
3. Merge only after CI is green again on the new commit (`gh pr checks 35`), with `gh pr merge 35 --merge --delete-branch`.
4. After the merge, the owner deploys the app on Streamlit Community Cloud. If the host does not install `autoprice_copilot` (risk 1) or runs out of memory (risk 2), open a new issue for it; do not patch it outside the flow. The live-demo link goes in a later small PR.

### Out of scope

- The real deployment and the live-demo link.
- A `sys.path` workaround or packaging changes for the host.
- Deploying the API or the MCP server; paid hosting; AWS, GCP or Azure.
- A global or persistent question counter, rate limiting by IP, authentication.
- Issues #7, #16, #26 and #28.
