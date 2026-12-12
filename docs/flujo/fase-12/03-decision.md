# Phase 12 — Coordinator decision (plan)

## Verdict

**APPROVED WITH CHANGES**

The plan covers the phase 12 row of `docs/PROYECTO.md` (issue #33) and stays inside it. It adds no dependency and no `requirements.txt`. `app/` stays an entry layer (subprocess over `scripts/`, path checks only). Tests run without internet, and the plan keeps secrets out of both git and the Docker image. It also corrects two real mistakes of the draft (`setdefault` that never wins, and a default limit that changed local runs) and drops the placeholder live-demo link. The changes below are small and none of them widens the scope.

I verified the plan's claims about Streamlit in the installed `streamlit/runtime/secrets.py` (1.67.0):
- `_maybe_set_environment_variable` overwrites `os.environ[k]`.
- It promotes only `str`, `int` and `float`, and leaves out `bool` (`type()` check, lines 77-78 and 423-429).
- On reload, `_maybe_delete_environment_variable` (lines 433-438) removes what it promoted.

I also confirmed that the `Dockerfile` copies `.streamlit/` (line 35), so the `.dockerignore` entry is necessary.

## Answers to the developer's questions

1. **Default of `DEMO_QUESTION_LIMIT`: `None`.** Antigravity agrees. A default of 10 would change local and Docker runs, where the user is the owner with their own keys. The protection on the public host comes from the secrets template (`DEMO_QUESTION_LIMIT = 10`). See instruction 7 for the billing caveat that makes "zero cost" true.
2. **Precedence: accepted.** A secret overwrites an existing environment variable. That is Streamlit's own behavior, and there is no secrets file locally or in Docker, so local runs do not change. Document it in the module docstring and the README.

## Reviewer's comments

| Comment | Accepted or rejected | Reason |
|---|---|---|
| R1: copy every root-level scalar secret explicitly, not only booleans | Accepted | Two extra lines, and the behavior no longer depends on a private Streamlit method. `AppTest.secrets` and a real file then behave the same way, and the precedence is unchanged (overwrite). Check `bool` before `int`. |
| R2: no `st.spinner` inside the `@st.cache_resource` function | Accepted, with the first option | Use one spinner: `show_spinner` on `load_agent()`, with a message that also covers the first data build. Keeping the build **inside** the cached function keeps "once per process", and Streamlit makes concurrent callers wait for the value (risk 4). Showing errors needs no UI calls inside the cached function: `load_agent()` raises `DemoDataBuildError` and `main()` shows `st.error` and calls `st.stop()`. |
| R3: isolate `st.secrets` and promoted variables between tests | Accepted | A test that leaks environment variables makes other tests pass or fail depending on order. Test secrets may only use keys in `SETTINGS_ENV_VARS` (which `isolated_app` clears). Reset the secrets state and any `secrets.files` override in teardown. |
| O1: call the secrets helper once, at the start of `main()`, before any `Settings()` | Accepted | It prevents an ordering bug where `load_agent()` sees the secrets but the limit read in `main()` does not. `load_agent()` keeps no parameters and builds its own `Settings()` after the helper has run. Building `Settings()` twice costs nothing, and passing `Settings` as an argument to a cached function would need hashing workarounds. |

## Instructions for the developer

1. Implement the plan as written (decisions 1 to 9), on branch `fase-12-streamlit-cloud` from `main`. Do not reuse or merge `feat/streamlit-cloud-deploy`; the draft is a reference only.
2. **Secrets helper (R1, O1):** after `st.secrets.load_if_toml_exists()` returns `True`, copy every root-level scalar into `os.environ` (`bool` → `"true"`/`"false"`, checked first; `str | int | float` → `str(value)`), overwriting. Sections (dicts) are skipped. Call it once, as the first statement of `main()` after `st.set_page_config`, before anything builds `Settings()`.
3. **Spinner and errors (R2):** no `st.*` UI calls inside `load_agent()`. One `show_spinner` message, in Spanish, that also says the first start can take a few minutes. When a script fails (`subprocess.CalledProcessError`) or cannot start (`OSError`), raise `DemoDataBuildError`. `main()` catches only that exception, shows `st.error` naming the failing script (not its stderr) and pointing to the server log, then calls `st.stop()`. Never catch `Exception`.
4. **Concurrent cold start (risk 4):** in `04-implementacion.md`, quote the file and lines of Streamlit 1.67.0 that show `st.cache_resource` computes a value once per key and makes concurrent callers wait. Add a `threading.Lock` only if that guarantee does not exist.
5. **Test isolation (R3):** test secrets use only keys from `SETTINGS_ENV_VARS`. Clean up the `st.secrets` state and any `secrets.files` override in a fixture or `monkeypatch` teardown. In `04-implementacion.md`, say whether `AppTest.secrets` or a real temporary `secrets.toml` was used, and why it is faithful.
6. **`.gitignore` test:** read `.gitignore` the same way `tests/test_dockerignore.py` reads `.dockerignore`, with no `git` subprocess and no "if git is available" branch (KISS, one code path).
7. **Zero cost in the READMEs:** the deploy section must say to use API keys from accounts **without billing enabled** (NVIDIA NIM free endpoint, Gemini free tier). With billing on, use above the free tier can be charged, and the question limit does not prevent that. The secrets template keeps placeholder values only (`"..."`), with `DEMO_QUESTION_LIMIT = 10` and `DEMO_BUILD_MISSING_DATA = true`.
8. **No live-demo link**, no `<link coming soon>`. The "tested live / with mock" row says: "Streamlit Community Cloud: prepared and tested with mocks; not deployed by this PR".
9. **Risk 1 (`autoprice_copilot` not installed by the host):** do not add a `sys.path` workaround. Document it under "Risks" in `04-implementacion.md`. If the owner's deploy hits it, it becomes a new issue.
10. Write `docs/explicaciones/fase-12.md` in Spanish, including "Arquitectura y principios en esta fase". It must explain why subprocess instead of imports, why the limit is per session, and the secrets precedence.
11. In `04-implementacion.md`, paste the output of `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports`, the local run with a temporary secrets file (with `git status` showing it ignored, and the file deleted afterwards), and the app's local peak memory (RSS).
12. If `app/streamlit_app.py` passes ~200 lines, move the deployment helpers to `app/cloud.py` (decision "rules this plan strains"). No new `import-linter` contract.
13. One PR to `main` with `Fixes #33`.

## Out of scope

- The real deployment on Streamlit Community Cloud and the live-demo link (the owner does it after the merge; a later small PR adds the URL).
- Deploying the FastAPI API or the MCP server; paid hosting; AWS, GCP or Azure.
- A global or persistent question counter, rate limiting by IP, authentication.
- `requirements.txt`, and changes to `pyproject.toml`, `uv.lock`, `Dockerfile`, `scripts/` or `wiring.py`.
- A `sys.path` workaround for the host.
- Issues #7, #16, #26 and #28.
